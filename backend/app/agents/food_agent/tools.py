"""Tool pool for food_agent: every tool a skill may unlock.

Nothing in TOOL_POOL is attached to the agent directly. It's passed to
SkillToolset(additional_tools=...), and a tool becomes visible to the model only
after it loads a skill whose SKILL.md names the tool in `adk_additional_tools`.

How names match (ADK's SkillToolset):
- a plain function       -> its __name__
- a BaseTool             -> its .name
- a toolset (e.g. MCP)   -> each of its tools' names (incl. any tool_name_prefix)
A name in SKILL.md with no match is skipped SILENTLY, so
tests/unit/agents/test_skills.py checks every name against this pool.

Google Search is not here: it's always on (agent.py), because most skills use it.
"""

TOOL_POOL: list = []
