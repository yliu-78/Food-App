"""Playground agent: one skill + one MCP server + one skill-gated Python tool.

Knobs (environment variables, set before starting):
  MCP_MODE = stdio (default) | http | off
      stdio: ADK starts scratch/mcp_servers/pantry_server.py as a child process.
      http:  connects to http://127.0.0.1:8001/mcp. Start the server yourself first.
      off:   no MCP at all.
  GATE_MCP = 0 (default) | 1
      0: the pantry tools are attached to the agent, visible from the first step.
      1: the pantry tools are hidden until the model loads the `pantry-cook`
         skill (passed to SkillToolset's additional_tools, named in SKILL.md).

What to watch for (in `adk web`'s Events tab, or run_playground.py's output):
  - load_skill("pantry-cook") → a state change `_adk_activated_skill_playground_agent`
  - after that, convert_units (and the pantry tools if GATE_MCP=1) appear
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent  # .../backend/scratch/adk_agents/playground_agent
BACKEND_DIR = HERE.parents[2]  # parents: [0] adk_agents, [1] scratch, [2] backend
# Load backend/.env explicitly (GOOGLE_GENAI_USE_VERTEXAI, project, location,
# GEMINI_MODEL) so it works however the agent is started. load_dotenv does NOT
# error if the file is missing, so a wrong path here fails silently later.
load_dotenv(BACKEND_DIR / ".env")

from google.adk.agents import LlmAgent  # noqa: E402  (imports after load_dotenv on purpose)
from google.adk.skills import load_skill_from_dir  # noqa: E402
from google.adk.tools.mcp_tool import McpToolset  # noqa: E402
from google.adk.tools.mcp_tool.mcp_session_manager import (  # noqa: E402
    StdioConnectionParams,
    StreamableHTTPConnectionParams,
)
from google.adk.tools.skill_toolset import SkillDiscoveryMode, SkillToolset  # noqa: E402
from mcp import StdioServerParameters  # noqa: E402

MCP_MODE = os.environ.get("MCP_MODE", "stdio")
GATE_MCP = os.environ.get("GATE_MCP", "0") == "1"
PANTRY_SERVER = BACKEND_DIR / "scratch" / "mcp_servers" / "pantry_server.py"


# --- A plain Python tool. ADK wraps it in a FunctionTool: the name, type hints
# and docstring become the schema the model sees (like LangChain's @tool).
# It's NOT attached to the agent: the pantry-cook skill unlocks it.
def convert_units(quantity: float, from_unit: str, to_unit: str) -> dict:
    """Convert a cooking quantity between g, kg, oz, lb, ml, l, cup, tbsp and tsp.

    Args:
        quantity: The amount to convert.
        from_unit: The unit it's in now.
        to_unit: The unit wanted.
    """
    to_base = {  # grams for weights, millilitres for volumes
        "g": ("w", 1), "kg": ("w", 1000), "oz": ("w", 28.35), "lb": ("w", 453.6),
        "ml": ("v", 1), "l": ("v", 1000), "cup": ("v", 240), "tbsp": ("v", 15), "tsp": ("v", 5),
    }
    a, b = to_base.get(from_unit.lower()), to_base.get(to_unit.lower())
    if not a or not b:
        return {"error": f"Unknown unit. Use one of: {', '.join(to_base)}"}
    if a[0] != b[0]:
        return {"error": "Can't convert between weight and volume without a density."}
    return {"quantity": round(quantity * a[1] / b[1], 2), "unit": to_unit}


# --- The MCP connection. McpToolset is a toolset like SkillToolset: on each
# model step ADK asks it for tools, and it asks the server (tools/list).
def build_mcp_toolset() -> McpToolset | None:
    if MCP_MODE == "off":
        return None
    if MCP_MODE == "http":
        params = StreamableHTTPConnectionParams(url="http://127.0.0.1:8001/mcp")
    else:
        params = StdioConnectionParams(
            server_params=StdioServerParameters(
                command=sys.executable,  # this venv's Python, so `mcp` is importable
                args=[str(PANTRY_SERVER)],
            ),
            timeout=30,  # seconds to wait for the child process to start
        )
    return McpToolset(connection_params=params, errlog=child_stderr())


def child_stderr():
    """Where the stdio MCP server's stderr (its [pantry] log lines) goes.

    The child process writes to an OS-level file handle, so the stream needs a
    real one (.fileno()). Jupyter / the VS Code interactive window replaces
    sys.stderr with an object that has none, and the connection fails with the
    cryptic error "fileno". There, fall back to the kernel process's original
    stderr (sys.__stderr__): the server's log lines then go to the kernel's log
    (VS Code: Output panel > Jupyter) instead of the cell.
    """
    try:
        sys.stderr.fileno()
        return sys.stderr
    except (AttributeError, OSError, ValueError):  # io.UnsupportedOperation is both
        return sys.__stderr__


def build_agent() -> LlmAgent:
    skills = [load_skill_from_dir(p) for p in (HERE / "skills").iterdir() if p.is_dir()]
    mcp = build_mcp_toolset()

    # additional_tools = the pool a skill can unlock by NAME (adk_additional_tools).
    gated = [convert_units] + ([mcp] if mcp and GATE_MCP else [])
    skill_toolset = SkillToolset(
        skills=skills,
        additional_tools=gated,
        discovery_mode=SkillDiscoveryMode.EAGER,  # catalog in the prompt, no list_skills call
    )

    tools: list = [skill_toolset]
    if mcp and not GATE_MCP:
        tools.append(mcp)  # always visible

    return LlmAgent(
        name="playground_agent",
        model=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash"),
        instruction=(
            "You are a helpful home-cooking assistant. Keep answers short. "
            "Use your skills and tools when they fit the request."
        ),
        tools=tools,
    )


root_agent = build_agent()
