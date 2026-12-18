"""The FastAPI app. Run locally with `uv run fastapi dev app/main.py`, then open
http://127.0.0.1:8000/docs to browse and try every endpoint.

Also home of `Main`, which owns the ADK Runner and runs the agent. One instance is
created at startup (see `lifespan`) and kept on `app.state.main`. A router reaches
it with `request.app.state.main`, NOT `from backend.app.main import ...`: this file
imports the routers, so a router importing this file would be a circular import.
Scripts and evals can create their own `Main()` without starting the server.
"""

import asyncio
import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from google.cloud import firestore


from dotenv import load_dotenv

# Local dev: copy backend/.env into os.environ. google-genai reads its settings
# (GOOGLE_GENAI_USE_VERTEXAI, GOOGLE_CLOUD_PROJECT, GOOGLE_CLOUD_LOCATION) from
# os.environ; without them it falls back to the public Gemini API and asks for an
# API key. The path is anchored to this file, not the current folder, so it works
# from any terminal or the interactive window. It never overrides variables that are
# already set, so on Cloud Run (which sets them itself, with no .env) it does nothing.
try:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
except NameError:  # no __file__ when run as a cell in the interactive window
    load_dotenv("backend/.env")

import google.adk  # noqa: E402  (after load_dotenv on purpose)
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.events import Event
from google.adk.runners import Runner
from google.adk.sessions import BaseSessionService, InMemorySessionService, Session
from google.genai import types

from backend.app.agents.food_agent.agent import AgentReply
from backend.app.agents.food_agent.agent import build_food_agent
from backend.app.agents.food_agent.agent import root_agent as food_agent
from backend.app.agents.memory.tools import MemoryTools
from backend.app.profile_context import build_profile_context
from backend.app.models.trace import AgentTrace
from backend.app.routers import chats, feedback, me, profile, recipes, vocab
from backend.app.databases.firebase import ChatRepo, EventRepo, ProfileRepo
from backend.app.events import new_event
from backend.app.chat_history import latest_recipe_id, render_history

from collections.abc import AsyncIterator
from backend.app.agents.food_agent.agent import RecipeReply
from backend.app.models import (AllergenCheck, ChatMessage, DoneEvent, ErrorEvent, Chat,
    GenerationMetadata, MessageContent, MessageEvent, RecipeContent, SendMessageRequest,
    StatusEvent, StoredRecipe, StreamEvent, TextContent, ThinkingEvent)

logger = logging.getLogger("food_app.agent")

APP_NAME = "food_app"
DEV_PROFILE = "Allergies: peanuts. Diet: vegetarian. Skill: beginner. Household: 2."  # used only when Main has no ProfileRepo
PIPELINE_VERSION = "food_agent_v0"
DAILY_LIMIT = 30  # real counter in Slice 5

def progress_events(event: Event) -> list[StreamEvent]:
    """One ADK event -> what the user should see of it while they wait.

    With streaming on, a model response arrives as many `partial` events (small
    pieces) followed by one complete, non-partial copy of the same thing. So the
    thinking text comes from the partials only (else it shows twice), and tool
    calls from the complete events only.
    """
    if event.partial:
        parts = event.content.parts if event.content else None
        return [ThinkingEvent(text=p.text) for p in parts or [] if p.thought and p.text]
    if any(c.name == "google_search_agent" for c in event.get_function_calls()):
        return [StatusEvent(stage="researching")]  # Search is about to run
    if any(r.name == "google_search_agent" for r in event.get_function_responses()):
        return [StatusEvent(stage="writing")]  # Search is back
    return []


class Main:
    """Owns the Runner and runs one agent request at a time per call.

    ADK sessions last ONE request (HANDOFF §6): each call creates a session, runs
    the agent, turns the session into an AgentTrace, then deletes the session.
    Firestore (chats/messages) is the source of truth for conversation history.
    """

    def __init__(self, repo: ChatRepo | None = None, profiles: ProfileRepo | None = None,
                 sessions: BaseSessionService | None = None, events: EventRepo | None = None):
        # Both repos are optional so tests and scripts can build a Main without
        # Firestore (run_agent and build_trace don't need them; handle_message does).
        self.repo = repo
        self.profiles = profiles
        self.events = events  # event log + learned features (Slice 3); optional like the repos
        # One shared in-memory store; each request deletes its own session, so it
        # doesn't grow. Pass another service in tests if needed.
        self.sessions = sessions or InMemorySessionService()
        # With a ProfileRepo: a fresh agent with the always-on memory tools, bound to
        # that repo. Without one: the plain module-level agent (no memory tools).
        self.food_agent = (build_food_agent(MemoryTools(profiles).as_tools())
                           if profiles else food_agent)
        # A Runner is reusable across requests: build it once.
        self.food_agent_runner = Runner(
            app_name=APP_NAME, agent=self.food_agent, session_service=self.sessions
        )

    async def handle_message(self, uid: str, chat: Chat, body: SendMessageRequest
                             ) -> AsyncIterator[StreamEvent]:
        started = time.monotonic()

        # TODO Slice 4, step 6a: load the chat's EARLIER messages here, before step 1
        # saves the new one (else the new message would also show up in its own history):
        earlier = await self.repo.list_messages(uid, chat.id)
        history = render_history(earlier)          # from backend.app.chat_history

        # 1. Save the user's message first, so it isn't lost if the agent fails.
        user_msg = await self.repo.add_message(uid, chat.id, "user", TextContent(text=body.text))
        yield MessageEvent(message=user_msg)

        # 2. Run the agent. The servings / max-time controls become part of the text for now.
        prompt = body.text
        if body.servings:
            prompt += f"\n(Serves {body.servings}.)"
        if body.max_minutes:
            prompt += f"\n(Max {body.max_minutes} minutes total.)"
        # The try covers saving too: the 200 status has already been sent, so any
        # failure from here on can only reach the user as an ErrorEvent.
        try:
            profile = await self.load_profile_context(uid)
            # TODO Slice 4, step 6b: pass `history=history` to stream_agent.
            async for item in self.stream_agent(uid=uid, text=prompt, profile=profile, 
                                                chat_history=history):
                if isinstance(item, dict):  # the last item: the finished result
                    reply, trace = item["reply"], item["trace"]
                else:  # progress: pass it straight on to the browser
                    yield item
            if reply is None:
                yield ErrorEvent(code="generation_failed", message="No reply was produced.")
                return

            # 3. Turn the agent's reply into what the API stores and shows.
            content = self.to_message_content(reply, chat.id, prompt, trace)
            # A tweak is a new version of the latest recipe. Code decides the link, not the LLM.
            if isinstance(content, RecipeContent) and "recipe-tweaks" in trace.skills_loaded:
                content.recipe.parent_recipe_id = latest_recipe_id(earlier)
            # TODO part D (safety): if it's a RecipeContent, run the allergen check here.

            # 4. Save it, then send it.
            is_recipe = isinstance(content, RecipeContent)
            if is_recipe:
                yield StatusEvent(stage="saving")
                await self.repo.save_recipe(uid, content.recipe)
                # Log an `impression`: the card is about to be shown. Without these,
                # "saw it and didn't care" looks the same as "never saw it".
                if self.events:
                    await self.events.add_event(new_event(
                        uid, "impression", content.recipe, request_id=trace.request_id,
                        position=0, context={"request_text": body.text}))
            assistant_msg = await self.repo.add_message(uid, chat.id, "assistant", content)
            await self.repo.touch_chat(
                uid, chat.id,
                title=body.text[:60] if chat.title == "New session" else None,  # first message names the chat
                new_recipe=is_recipe,
            )
        except Exception:
            logger.exception("handle_message failed")  # an agent failure's trace is already recorded (stream_agent)
            yield ErrorEvent(code="generation_failed", message="Something went wrong. Please try again.")
            return
        yield MessageEvent(message=assistant_msg)
        yield DoneEvent(latency_ms=int((time.monotonic() - started) * 1000),
                        usage_remaining=DAILY_LIMIT)

    async def load_profile_context(self, uid: str) -> str:
        """Profile + memory notes -> the text the agent sees. Built ONCE per request:
        a note saved during this request shows up in the prompt from the next message."""
        if self.profiles is None:
            return DEV_PROFILE
        async def no_features():
            return None

        profile, entries, features = await asyncio.gather(  # independent reads, in parallel
            self.profiles.get_profile(uid), self.profiles.list_memories(uid),
            self.events.get_features(uid) if self.events else no_features())
        return build_profile_context(profile, entries, uid, features)

    def to_message_content(self, reply: AgentReply, chat_id: str, prompt: str,
                           trace: AgentTrace) -> MessageContent:
        """AgentReply (only what the LLM decided) → MessageContent (what the API shows).
        This is where the system adds what the LLM must not make up."""
        c = reply.content
        if isinstance(c, TextContent):
            return c
        stored = StoredRecipe(
            id=uuid.uuid4().hex,
            chat_id=chat_id,
            # Drop whatever the LLM put in sources (it has invented URLs before).
            # TODO A3(a): fill it from the grounding chunks instead.
            recipe=c.recipe.model_copy(update={"sources": []}),
            # PLACEHOLDER until safety/allergens.py exists (part D). Not a real check.
            allergen_check=AllergenCheck(passed=True, checked_allergens=[]),
            generation=GenerationMetadata(
                prompt=prompt, model=trace.model, pipeline_version=PIPELINE_VERSION,
                latency_ms=trace.latency_ms, input_tokens=trace.input_tokens,
                output_tokens=trace.output_tokens, search_queries=trace.search_queries,
            ),
            created_at=datetime.now(UTC),
        )
        return RecipeContent(message=c.message, recipe=stored)

    async def run_agent(
        self, uid: str, text: str, profile: str, request_id: str | None = None
    ) -> dict[str, Any]:
        """Run food_agent on one user message and wait for the whole answer (scripts
        and evals; the API uses stream_agent). Returns a dict:
            "reply":   AgentReply | None  (None if the agent produced none)
            "session": Session            (the finished ADK session, for debugging)
            "trace":   AgentTrace
        Raises whatever the agent raised; the trace is still recorded in that case."""
        async for item in self.stream_agent(uid, text, profile, request_id):
            if isinstance(item, dict):
                return item

    async def stream_agent(
        self, uid: str, text: str, profile: str, request_id: str | None = None, 
        chat_history: str = ""
    ) -> AsyncIterator[StreamEvent | dict[str, Any]]:
        """Run food_agent, yielding ThinkingEvent / StatusEvent while it works and,
        as the LAST item, the result dict described in run_agent."""
        # TODO Slice 4, step 6b: new keyword parameter `history: str = ""` (default, so
        # run_agent, scripts and tests keep working), stored in the state below as
        # "chat_history": history. Optionally pass it through run_agent the same way.
        request_id = request_id or uuid.uuid4().hex
        await self.sessions.create_session(
            app_name=APP_NAME,
            user_id=uid,
            session_id=request_id,
            state={"user_profile": profile, "chat_history": chat_history},  # read by agent.instruction() on every model call
        )
        message = types.Content(role="user", parts=[types.Part(text=text)])

        started, error = time.monotonic(), None
        try:
            async for event in self.food_agent_runner.run_async(
                user_id=uid, session_id=request_id, new_message=message,
                # SSE mode: get the model's output in pieces as it's generated.
                # Only the complete events are saved to the session.
                run_config=RunConfig(streaming_mode=StreamingMode.SSE),
            ):
                for progress in progress_events(event):
                    yield progress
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
        yield {
            "reply": AgentReply.model_validate(reply) if reply else None,
            "session": session,
            "trace": trace
        }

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
            # One usage_metadata per model response, so summing is right: the session
            # only keeps complete events, never the partial ones from streaming.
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
    # Runs once at server start. One Firestore client for the whole server: it keeps
    # a pool of connections open, so creating one per request would be slow.
    # Note that "app" will be available as part of the request object.
    client = firestore.AsyncClient()
    app.state.repo = ChatRepo(client)
    app.state.profiles = ProfileRepo(client)
    app.state.events = EventRepo(client)

    # Cloud Trace: export ADK's spans to Google Cloud. Off locally; on in production
    # via ENABLE_CLOUD_TRACE in infra/cloudrun-env.yaml. Message content in spans is
    # controlled separately by ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS (false in prod).
    if os.environ.get("ENABLE_CLOUD_TRACE", "").lower() == "true":
        from google.adk.telemetry import google_cloud
        from google.adk.telemetry.setup import maybe_set_otel_providers
        maybe_set_otel_providers([google_cloud.get_gcp_exporters(enable_cloud_tracing=True)])

    app.state.main = Main(repo=app.state.repo, profiles=app.state.profiles,
                          events=app.state.events)
    yield
    # Runs once at shutdown.
    await app.state.main.close()
    client.close()


app = FastAPI(title="Food App API", lifespan=lifespan)

# CORS: the browser only lets a page read responses from ANOTHER origin (scheme +
# host + port) if that server says the page's origin is allowed. The frontend runs
# on http://localhost:3000 locally (App Hosting URL in production) and this API on
# :8000 / Cloud Run, so they are different origins. curl and /docs aren't affected
# (curl isn't a browser; /docs is served from this same origin).
# CORS_ORIGINS: comma-separated list; add the App Hosting URL when deploying.
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(","),
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

# Each router module groups the endpoints for one resource. include_router adds
# them to the app, which is also what puts them in /openapi.json and /docs.
# TODO: exception handlers that return ErrorResponse (see app/errors.py).
for module in (me, profile, vocab, chats, recipes, feedback):
    app.include_router(module.router)

@app.get("/health", tags=["ops"])
def healthz() -> dict[str, str]:
    """Cloud Run health check. The only route that needs no auth."""
    return {"status": "ok"}
