from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from google.adk.agents import LlmAgent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.planners import BuiltInPlanner
from google.genai import types
from google.adk.skills import load_skill_from_dir
from google.adk.tools.google_search_tool import GoogleSearchTool
from google.adk.tools.skill_toolset import SkillDiscoveryMode, SkillToolset

from backend.app.models.chat import TextContent
from backend.app.models.recipe import Recipe
from backend.app.agents.food_agent.prompts import SYSTEM_PROMPT
from backend.app.agents.food_agent.tools import TOOL_POOL

try:
    SKILLS_DIR = Path(__file__).parent / "skills"
except:
    SKILLS_DIR = Path("backend/app/agents/food_agent/skills")

# Gemini's own safety filters, sent with every model call the agent makes (guardrails
# step 1). Gemini scores its reply per category; past the threshold it returns no text
# and finish_reason=SAFETY. Dangerous content is one notch looser: recipes talk about
# knives, fire and raw chicken. Module-level so the guard evals can reuse it.
_LOW, _MEDIUM = types.HarmBlockThreshold.BLOCK_LOW_AND_ABOVE, types.HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE
SAFETY_SETTINGS = [
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT, threshold=_LOW),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_HARASSMENT, threshold=_LOW),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH, threshold=_LOW),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT, threshold=_MEDIUM),
]


class RecipeReply(BaseModel):
    """The agent's recipe reply: only what the LLM decides (a `Recipe`). The API's
    RecipeContent holds a StoredRecipe (id, allergen check, timestamps), which the
    system adds after the allergen check, so it can't be the LLM's output."""
    kind: Literal["recipe"] = "recipe"
    recipe: Recipe
    message: str = Field(description="1 to 3 sentences of markdown shown above the card: what you made and why it suits them; on a change, what you changed and why.")


class AgentReply(BaseModel):
    """output_schema has to be one model, so the text-or-recipe union is wrapped.

    A PLAIN union on purpose, not Field(discriminator="kind"): Pydantic turns a
    discriminated union into JSON Schema `oneOf` + `discriminator`, which Gemini's
    schema format rejects; a plain union becomes `anyOf`, which it accepts. Pydantic
    still picks the right class when parsing, because each `kind` is a different Literal.
    """
    # A malformed reply must not be quoted in the validation error: it would end up in
    # the logs. Covers the nested models too.
    model_config = ConfigDict(hide_input_in_errors=True)

    content: RecipeReply | TextContent


def instruction(ctx: ReadonlyContext) -> str:
    # ADK calls this before EVERY model call. The profile is always included;
    # the model never chooses whether to see it.
    # The string from build_profile_context(), put in state by Main.run_agent.
    profile = ctx.state.get("user_profile", "No profile given.")
    history = ctx.state.get("chat_history", "")
    # The earlier messages of this chat (chat_history.render_history), put in state by
    # Main.stream_agent. Empty in a new chat: then no heading at all.
    out = f"{SYSTEM_PROMPT}\n\nUSER PROFILE:\n{profile}"
    if history:
        out += "\n\nCONVERSATION SO FAR (oldest first; the user's new message follows):\n" + history
    return out


def skill_dirs() -> list[Path]:
    """Every folder under skills/ that holds a SKILL.md. Checking for the file (not
    just "is a folder") skips __pycache__, which Python creates here because
    skills/ has an __init__.py. The tests load skills through this same function."""
    return sorted(p for p in SKILLS_DIR.iterdir() if (p / "SKILL.md").is_file())


def build_food_agent(memory_tools: list | None = None) -> LlmAgent:
    """memory_tools: MemoryTools(profile_repo).as_tools(). An argument (not built here)
    because the tools need a Firestore client, which only exists once the server has
    started (Main builds the agent in lifespan). Without it (adk web, tests, scripts)
    the agent simply has no memory tools."""
    skills = [load_skill_from_dir(p) for p in skill_dirs()]
    return LlmAgent(
        name="food_agent",
        model="gemini-3.5-flash",               # from config.py later
        instruction=instruction,
        # Gemini thinks either way; include_thoughts also returns a SUMMARY of that
        # thinking, which Main streams to the user while they wait.
        planner=BuiltInPlanner(thinking_config=types.ThinkingConfig(include_thoughts=True)),
        tools=[
            GoogleSearchTool(bypass_multi_tools_limit=True),   # lets search sit alongside other tools
            SkillToolset(
                skills=skills,
                additional_tools=TOOL_POOL,             # unlocked per skill via adk_additional_tools
                discovery_mode=SkillDiscoveryMode.EAGER,  # skill catalog in the prompt, no list_skills call
            ),
            # Always-on, NOT in TOOL_POOL (HANDOFF §6): pool tools only appear after a
            # skill loads, and "I always cook in grams" can come up in small talk.
            *(memory_tools or []),
        ],
        generate_content_config=types.GenerateContentConfig(safety_settings=SAFETY_SETTINGS),
        output_schema=AgentReply,
        output_key="reply",                     # also stores the result in session.state["reply"]
    )

root_agent = build_food_agent()                 # the name adk web looks for


