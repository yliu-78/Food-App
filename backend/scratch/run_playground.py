"""Run the playground agent once and print every event in the loop.

Two ways to run it:

1. As a script, from the repo root:
       uv run --project backend python backend/scratch/run_playground.py
       uv run --project backend python backend/scratch/run_playground.py "What can I make with what I have?"

2. In the VS Code interactive window: run the cells (# %%) top to bottom, then
   change the prompt in the last cell and re-run just that cell. Edits to
   agent.py or SKILL.md are picked up on every run (the agent is rebuilt).

This is what backend/app/agents/run.py will do, minus the printing: create a
session, call Runner.run_async, and read events until the final response.
"""

# %% Setup: imports and the import path
import asyncio
import importlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

# True when running inside Jupyter / the VS Code interactive window.
IN_NOTEBOOK = "ipykernel" in sys.modules


def find_repo_root() -> Path:
    """The folder that contains backend/. Works with or without __file__.

    A script knows its own path (__file__). Code run in the interactive window
    doesn't, so fall back to the current folder and walk up from there.
    """
    if "__file__" in globals():
        return Path(__file__).resolve().parents[2]  # [0] scratch, [1] backend, [2] repo
    for folder in [Path.cwd(), *Path.cwd().parents]:
        if (folder / "backend" / "scratch" / "adk_agents").is_dir():
            return folder
    raise RuntimeError(f"Can't find backend/scratch above {Path.cwd()}")


# `python some/script.py` puts the SCRIPT's folder on the import path, not the
# repo root, so `import backend` would fail. Add the repo root ourselves.
REPO_ROOT = str(find_repo_root())
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

AGENT_MODULE = "backend.scratch.adk_agents.playground_agent.agent"
DEFAULT_PROMPT = (
    "What can I cook tonight with what's in my pantry? "
    "My recipe book says 1 cup of grated parmesan, what's that in grams?"
)


# %% Helpers
def short(value, limit: int = 160) -> str:
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= limit else text[:limit] + "…"


def load_agent_module():
    """Import agent.py, or re-import it if it's already loaded.

    Python caches imports: a second `import` in the same kernel returns the old
    module, so edits to agent.py / SKILL.md / MCP_MODE would be ignored. Reloading
    re-runs agent.py, which builds a fresh root_agent (and a fresh MCP connection,
    since the previous run's runner.close() shut the old one down).
    """
    if AGENT_MODULE in sys.modules:
        return importlib.reload(sys.modules[AGENT_MODULE])
    return importlib.import_module(AGENT_MODULE)


async def main(prompt: str = DEFAULT_PROMPT) -> None:
    agent = load_agent_module()
    sessions = InMemorySessionService()
    runner = Runner(app_name="playground", agent=agent.root_agent, session_service=sessions)
    session = await sessions.create_session(app_name="playground", user_id="me")
    print(f"MCP_MODE={agent.MCP_MODE}  GATE_MCP={int(agent.GATE_MCP)}\nUSER: {prompt}\n")

    step = 0
    try:
        async for event in runner.run_async(
            user_id="me",
            session_id=session.id,
            new_message=types.Content(role="user", parts=[types.Part(text=prompt)]),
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
        out_session = await sessions.get_session(app_name="playground", user_id="me", session_id=session.id)
        await runner.close()  # also shuts down the MCP child process / connection

    # Which skills ended up active? (stored in session state; see skill_toolset.py)
    final = await sessions.get_session(app_name="playground", user_id="me", session_id=session.id)
    print(f"\nfinal state: {short(final.state, 400)}")
    return runner, out_session, session 


def run(coro):
    """Run a coroutine to completion, from a script OR the interactive window.

    asyncio.run() starts an event loop, runs the coroutine, and closes the loop.
    In a script there's no loop yet, so that just works. Jupyter, though, already
    runs its own loop in this thread (that's how top-level `await` works in a
    cell), and asyncio.run() refuses to start a second loop in the same thread.
    So in a notebook, run it in a short-lived worker thread with its own loop,
    and wait for the result. (Typing `await main()` in a cell also works.)
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:  # no loop running: a plain script
        return asyncio.run(coro)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


# %% Run it (change the prompt and re-run this cell)
if __name__ == "__main__":
    # In a notebook, sys.argv holds the kernel's own arguments ("-f ..."), not a prompt.
    prompt = sys.argv[1] if len(sys.argv) > 1 and not IN_NOTEBOOK else DEFAULT_PROMPT
    out = run(main(prompt))
