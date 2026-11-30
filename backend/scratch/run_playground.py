"""Run the playground agent once and print every event in the loop.

From the repo root:
    uv run --project backend python backend/scratch/run_playground.py
    uv run --project backend python backend/scratch/run_playground.py "What can I make with what I have?"

This is what backend/app/agents/run.py will do, minus the printing: create a
session, call Runner.run_async, and read events until the final response.
"""

import asyncio
import json
import sys
from pathlib import Path

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

# `python some/script.py` puts the SCRIPT's folder on the import path, not the
# folder you ran it from. Add adk_agents/ so we import the agent the same way
# `adk web` does: as the package `playground_agent`.
sys.path.insert(0, str(Path(__file__).resolve().parent / "adk_agents"))

from playground_agent.agent import GATE_MCP, MCP_MODE, root_agent  # noqa: E402

PROMPT = sys.argv[1] if len(sys.argv) > 1 else (
    "What can I cook tonight with what's in my pantry? "
    "My recipe book says 1 cup of grated parmesan, what's that in grams?"
)


def short(value, limit: int = 160) -> str:
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= limit else text[:limit] + "…"


async def main() -> None:
    sessions = InMemorySessionService()
    runner = Runner(app_name="playground", agent=root_agent, session_service=sessions)
    session = await sessions.create_session(app_name="playground", user_id="me")
    print(f"MCP_MODE={MCP_MODE}  GATE_MCP={int(GATE_MCP)}\nUSER: {PROMPT}\n")

    step = 0
    try:
        async for event in runner.run_async(
            user_id="me",
            session_id=session.id,
            new_message=types.Content(role="user", parts=[types.Part(text=PROMPT)]),
        ):
            # One event per model reply or tool result. Each model reply is a "step".
            for call in event.get_function_calls():
                step += 1
                print(f"[step {step}] model calls  {call.name}({short(call.args)})")
            for resp in event.get_function_responses():
                print(f"           tool returns {short(resp.response)}")
            if event.actions and event.actions.state_delta:
                print(f"           state change {short(event.actions.state_delta)}")
            if event.is_final_response() and event.content and event.content.parts:
                text = "".join(p.text or "" for p in event.content.parts)
                print(f"\nAGENT: {text}")
    finally:
        await runner.close()  # also shuts down the MCP child process / connection

    # Which skills ended up active? (stored in session state; see skill_toolset.py)
    final = await sessions.get_session(app_name="playground", user_id="me", session_id=session.id)
    print(f"\nfinal state: {short(final.state, 400)}")


if __name__ == "__main__":
    asyncio.run(main())
