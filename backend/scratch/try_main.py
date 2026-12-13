"""Send one message through Main.run_agent and print the reply + trace summary.

Terminal (from backend/):
    uv run python scratch/try_main.py "hello, what can you do?"

Why asyncio.run: run_agent is `async def`, and a plain script can't `await` at the
top level. asyncio.run() starts an event loop, runs the coroutine to the end, and
closes the loop. (Notebooks / the VS Code interactive window already have a loop
running, so there you write `reply, trace = await Main().run_agent(...)` directly,
and asyncio.run would fail instead.)
"""

import asyncio
import json
import sys
from pathlib import Path

# `python path/to/script.py` puts the script's folder on sys.path, not the repo
# root, so `backend.app...` imports need the root added (pytest does this via
# pythonpath = [".."] in pyproject.toml).
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.app.main import Main  # noqa: E402
from backend.app.recipe_markdown import recipe_to_markdown  # noqa: E402

PROFILE = "Allergies: peanuts. Diet: vegetarian. Skill: beginner. Household: 2."


async def main(text: str) -> None:
    runner = Main()
    try:
        result = await runner.run_agent(uid="dev-user", text=text, profile=PROFILE)
        reply = result["reply"]
        if reply and reply.content.kind == "recipe":  # read it the way a user would
            print("REPLY (recipe):\n" + recipe_to_markdown(reply.content.recipe, reply.content.message))
        else:
            print("REPLY:", reply.model_dump_json(indent=2) if reply else None)
        print("SESSION:", json.dumps(result["session"].state, indent=2))
        print("TRACE:", json.dumps(result["trace"].summary(), indent=2))
    finally:
        await runner.close()
        return result   

testout = await main("hello, what can you do?")

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "hello, what can you do?"))
