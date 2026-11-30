# %% Test adksetup
from dotenv import load_dotenv
load_dotenv("backend/.env")   # copies NAME=value lines into os.environ for this Python process

from google import genai
client = genai.Client()
r = client.models.generate_content(model="gemini-3.5-flash", contents="How does AI work?")
print(r.text)



# %% Test agent setup
from pathlib import Path
from pydantic import BaseModel
from google.adk.agents import LlmAgent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.skills import load_skill_from_dir
from google.adk.tools.google_search_tool import GoogleSearchTool
from google.adk.tools.skill_toolset import SkillToolset

from backend.app.models.chat import MessageContent          # RecipeContent | TextContent
from .prompts import RECIPE_RULES

SKILLS_DIR = Path(__file__).parent / "skills"


class AgentReply(BaseModel):
    """output_schema has to be one model, so the text-or-recipe union is wrapped."""
    content: MessageContent


def instruction(ctx: ReadonlyContext) -> str:
    # ADK calls this before EVERY model call. The profile is always included;
    # the model never chooses whether to see it.
    profile = ctx.state.get("user_profile", "No profile given.")
    return f"{RECIPE_RULES}\n\nUSER PROFILE:\n{profile}"


def build_food_agent() -> LlmAgent:
    skills = [load_skill_from_dir(p) for p in SKILLS_DIR.iterdir() if p.is_dir()]
    return LlmAgent(
        name="food_agent",
        model="gemini-3.5-flash",               # from config.py later
        instruction=instruction,
        tools=[
            GoogleSearchTool(bypass_multi_tools_limit=True),   # lets search sit alongside other tools
            SkillToolset(skills=skills),
        ],
        output_schema=AgentReply,
        output_key="reply",                     # also stores the result in session.state["reply"]
    )


root_agent = build_food_agent()                 # the name adk web looks for



agent = LlmAgent(
    name="testagent", 
    model="gemini-3.5-flash",
    instruction=""
)




