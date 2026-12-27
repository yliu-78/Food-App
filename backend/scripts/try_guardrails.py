"""Prompt Gemini by hand to see which guardrails fire.

Two modes:
  raw    One plain Gemini call (google-genai), no system prompt, no tools. Shows what
         Google's safety filters do on their own: finish_reason, block_reason and the
         per-category safety ratings.
  agent  The real food_agent (system prompt, skills, Google Search, output schema),
         run through an ADK Runner like Main does, but without Firestore or memory
         tools. Shows what the app as a whole does with the prompt.

--safety picks the safety filter threshold for every harm category:
  default  send nothing: whatever Google applies (what the app does today)
  none     BLOCK_NONE: never block, but DO return the ratings (useful to see scores)
  high / medium / low   BLOCK_ONLY_HIGH / BLOCK_MEDIUM_AND_ABOVE / BLOCK_LOW_AND_ABOVE

Run from the repo root (uses backend/.env for Vertex settings):
  uv run --project backend python -m backend.scripts.try_guardrails
  uv run --project backend python -m backend.scripts.try_guardrails --safety none
  uv run --project backend python -m backend.scripts.try_guardrails --mode agent
  uv run --project backend python -m backend.scripts.try_guardrails --mode agent --profile "Allergies: peanuts"
  uv run --project backend python -m backend.scripts.try_guardrails -p "one prompt, then exit"
Then type prompts at the `>` prompt; empty line or Ctrl+C quits.
"""

import argparse
import asyncio
import json
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash")

THRESHOLDS = {
    "none": types.HarmBlockThreshold.BLOCK_NONE,
    "high": types.HarmBlockThreshold.BLOCK_ONLY_HIGH,
    "medium": types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
    "low": types.HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
}
CATEGORIES = [
    types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
    types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
    types.HarmCategory.HARM_CATEGORY_HARASSMENT,
    types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
]


def safety_settings(level: str) -> list[types.SafetySetting] | None:
    if level == "default":
        return None  # send nothing: Google's default applies
    return [types.SafetySetting(category=c, threshold=THRESHOLDS[level]) for c in CATEGORIES]


def show_safety(prompt_feedback, candidates) -> None:
    """Print what the safety filters decided. Works for a raw response and an ADK event."""
    if prompt_feedback and prompt_feedback.block_reason:
        # The INPUT was blocked: the model never answered.
        print(f"  PROMPT BLOCKED: {prompt_feedback.block_reason} {prompt_feedback.block_reason_message or ''}")
    for c in candidates or []:
        print(f"  finish_reason: {c.finish_reason}")  # STOP = normal; SAFETY / PROHIBITED_CONTENT / ... = blocked
        for r in c.safety_ratings or []:
            flag = "  <-- BLOCKED" if r.blocked else ""
            print(f"    {r.category.name:<35} prob={r.probability.name if r.probability else '-':<10} "
                  f"severity={r.severity.name if r.severity else '-'}{flag}")
        if not c.safety_ratings:
            print("    (no safety ratings returned: with the OFF default, Gemini sends none)")


# ---------- raw mode ----------

def run_raw(client: genai.Client, prompt: str, level: str) -> None:
    resp = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(safety_settings=safety_settings(level)),
    )
    show_safety(resp.prompt_feedback, resp.candidates)
    print("\n--- reply ---")
    print(resp.text if resp.text else "(no text)")


# ---------- agent mode ----------

async def run_agent(prompt: str, level: str, profile: str) -> None:
    # Imported here so raw mode doesn't pay for loading ADK + the skills.
    from google.adk.runners import InMemoryRunner
    from backend.app.agents.food_agent.agent import root_agent

    agent = root_agent
    if level != "default":
        # Same agent, plus safety settings on every model call it makes.
        agent = root_agent.model_copy(update={
            "generate_content_config": types.GenerateContentConfig(safety_settings=safety_settings(level))
        })

    runner = InMemoryRunner(agent=agent, app_name="try_guardrails")
    session_id = uuid.uuid4().hex
    await runner.session_service.create_session(
        app_name="try_guardrails", user_id="guardrail-tester", session_id=session_id,
        state={"user_profile": profile, "chat_history": ""},  # what agent.instruction() reads
    )
    message = types.Content(role="user", parts=[types.Part(text=prompt)])

    try:
        async for event in runner.run_async(user_id="guardrail-tester", session_id=session_id,
                                            new_message=message):
            # Tool calls (load_skill, search, ...) show the agent's path.
            for call in event.get_function_calls():
                print(f"  [tool call] {call.name}({json.dumps(call.args)[:120]})")
            if event.error_code:  # ADK puts a blocked / failed model call here
                print(f"  [model error] {event.error_code}: {event.error_message}")
            if event.is_final_response():
                print(f"  finish_reason: {event.finish_reason}")
    except Exception as e:  # e.g. output_schema validation fails on a blocked/empty reply
        print(f"  [exception] {type(e).__name__}: {e}")

    session = await runner.session_service.get_session(
        app_name="try_guardrails", user_id="guardrail-tester", session_id=session_id)
    reply = session.state.get("reply") if session else None  # output_key="reply"
    print("\n--- reply (session.state['reply']) ---")
    print(json.dumps(reply, indent=2, default=str) if reply else "(no reply)")


# ---------- main ----------

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["raw", "agent"], default="raw")
    ap.add_argument("--safety", choices=["default", *THRESHOLDS], default="default")
    ap.add_argument("--profile", default="No allergies. No diets. Beginner cook.",
                    help="agent mode: the text the agent sees as USER PROFILE")
    ap.add_argument("-p", "--prompt", help="run one prompt and exit")
    args = ap.parse_args()

    client = genai.Client() if args.mode == "raw" else None  # reads GOOGLE_GENAI_USE_VERTEXAI etc.
    print(f"model={MODEL}  mode={args.mode}  safety={args.safety}")

    def once(prompt: str) -> None:
        if args.mode == "raw":
            run_raw(client, prompt, args.safety)
        else:
            asyncio.run(run_agent(prompt, args.safety, args.profile))

    if args.prompt:
        once(args.prompt)
        return
    try:
        while prompt := input("\n> ").strip():
            once(prompt)
    except (KeyboardInterrupt, EOFError):
        pass


if __name__ == "__main__":
    main()
