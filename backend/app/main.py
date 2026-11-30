"""The FastAPI app. Run locally with `uv run fastapi dev app/main.py`, then open
http://127.0.0.1:8000/docs to browse and try every endpoint.

Also home of `Main`, which owns the ADK Runner and runs the agent. One instance is
created at startup (see `lifespan`) and kept on `app.state.main`. A router reaches
it with `request.app.state.main`, NOT `from backend.app.main import ...`: this file
imports the routers, so a router importing this file would be a circular import.
Scripts and evals can create their own `Main()` without starting the server.
"""

import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv

# Local dev: copy backend/.env into os.environ. google-genai reads its settings
# (GOOGLE_GENAI_USE_VERTEXAI, GOOGLE_CLOUD_PROJECT, GOOGLE_CLOUD_LOCATION) from
# os.environ; without them it falls back to the public Gemini API and asks for an
# API key. The path is anchored to this file, not the current folder, so it works
# from any terminal or the interactive window. It never overrides variables that are
# already set, so on Cloud Run (which sets them itself, with no .env) it does nothing.
# load_dotenv(Path(__file__).resolve().parents[1] / ".env")
load_dotenv("backend\.env")

import google.adk  # noqa: E402  (after load_dotenv on purpose)
from fastapi import FastAPI
from google.adk.runners import Runner
from google.adk.sessions import BaseSessionService, InMemorySessionService, Session
from google.genai import types

from backend.app.agents.food_agent.agent import AgentReply
from backend.app.agents.food_agent.agent import root_agent as food_agent
from backend.app.models.trace import AgentTrace
from backend.app.routers import chats, feedback, me, profile, recipes, vocab

logger = logging.getLogger("food_app.agent")

APP_NAME = "food_app"


class Main:
    """Owns the Runner and runs one agent request at a time per call.

    ADK sessions last ONE request (HANDOFF §6): each call creates a session, runs
    the agent, turns the session into an AgentTrace, then deletes the session.
    Firestore (chats/messages) is the source of truth for conversation history.
    """

    def __init__(self, sessions: BaseSessionService | None = None):
        # One shared in-memory store; each request deletes its own session, so it
        # doesn't grow. Pass another service in tests if needed.
        self.sessions = sessions or InMemorySessionService()
        self.food_agent = food_agent
        # A Runner is reusable across requests: build it once.
        self.food_agent_runner = Runner(
            app_name=APP_NAME, agent=self.food_agent, session_service=self.sessions
        )

    async def run_agent(
        self, uid: str, text: str, profile: str, request_id: str | None = None
    ) -> tuple[AgentReply | None, AgentTrace]:
        """Run food_agent on one user message. Returns the parsed reply (None if the
        agent produced none) and the trace. Raises whatever the agent raised; the
        trace is still recorded in that case."""
        request_id = request_id or uuid.uuid4().hex
        await self.sessions.create_session(
            app_name=APP_NAME,
            user_id=uid,
            session_id=request_id,
            state={"user_profile": profile},  # read by agent.instruction() on every model call
        )
        message = types.Content(role="user", parts=[types.Part(text=text)])

        started, error = time.monotonic(), None
        try:
            async for _event in self.food_agent_runner.run_async(
                user_id=uid, session_id=request_id, new_message=message
            ):
                pass  # Slice 1: map events to SSE status chips here
        except Exception as e:
            error = repr(e)
            raise
        finally:
            # Runs on success AND failure: failed runs are the traces you most want.
            latency_ms = int((time.monotonic() - started) * 1000)
            session = await self.sessions.get_session(
                app_name=APP_NAME, user_id=uid, session_id=request_id
            )
            await self.sessions.delete_session(
                app_name=APP_NAME, user_id=uid, session_id=request_id
            )
            trace = self.build_trace(session, uid, request_id, latency_ms, error)
            self.record_trace(trace)

        reply = session.state.get("reply")  # written by output_key="reply"
        return (AgentReply.model_validate(reply) if reply else None), trace

    def build_trace(
        self,
        session: Session | None,
        uid: str,
        request_id: str,
        latency_ms: int,
        error: str | None,
    ) -> AgentTrace:
        trace = AgentTrace(
            request_id=request_id,
            uid=uid,
            created_at=datetime.now(UTC),
            model=str(self.food_agent.model),
            adk_version=google.adk.__version__,
            latency_ms=latency_ms,
            error=error,
        )
        if session is None:  # e.g. create_session itself failed
            return trace

        for event in session.events:
            for call in event.get_function_calls():
                trace.tool_calls.append(call.name)
                if call.name == "load_skill" and call.args:
                    trace.skills_loaded.append(call.args.get("skill_name", "?"))
            grounding = event.grounding_metadata
            if grounding and grounding.web_search_queries:
                trace.search_queries.extend(grounding.web_search_queries)
            # One usage_metadata per model response. Fine to sum while streaming
            # is off (the default); with streaming, partial events would double count.
            usage = event.usage_metadata
            if usage:
                trace.input_tokens += usage.prompt_token_count or 0
                trace.output_tokens += usage.candidates_token_count or 0
                trace.thinking_tokens += usage.thoughts_token_count or 0

        trace.final_state = dict(session.state)
        trace.events = [e.model_dump_json(exclude_none=True) for e in session.events]
        return trace

    def record_trace(self, trace: AgentTrace) -> None:
        """Where a finished trace goes. Summary only to the logs (no user content).
        TODO (part B, db.py): save the full trace to users/{uid}/runs/{request_id}."""
        logger.info("agent_run %s", json.dumps(trace.summary()))

    async def close(self) -> None:
        await self.food_agent_runner.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Code before `yield` runs once when the server starts; after, when it stops.
    app.state.main = Main()
    yield
    await app.state.main.close()


app = FastAPI(title="Food App API", lifespan=lifespan)

# Each router module groups the endpoints for one resource. include_router adds
# them to the app, which is also what puts them in /openapi.json and /docs.
# TODO Step 2: CORS middleware (the frontend runs on another origin) and
# exception handlers that return ErrorResponse (see app/errors.py).
for module in (me, profile, vocab, chats, recipes, feedback):
    app.include_router(module.router)


@app.get("/healthz", tags=["ops"])
def healthz() -> dict[str, str]:
    """Cloud Run health check. The only route that needs no auth."""
    return {"status": "ok"}
