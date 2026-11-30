"""Static checks on food_agent's skills and tool pool. No model calls.

Why these exist: skill problems fail SILENTLY at runtime. A tool name in
`adk_additional_tools` that isn't in the pool is skipped without an error, and a
skill folder the agent doesn't pick up just never loads. The model then gives a
worse answer instead of raising. These tests turn those into loud failures.

Skills are loaded through `agent.skill_dirs()`, the same function the agent uses,
so the tests check exactly the set of skills the agent sees.
"""

import pytest
from google.adk.skills import load_skill_from_dir
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.base_toolset import BaseToolset
from google.adk.tools.function_tool import FunctionTool

from backend.app.agents.food_agent.agent import skill_dirs
from backend.app.agents.food_agent.tools import TOOL_POOL

SKILL_DIRS = skill_dirs()


def pool_tool_names(pool: list) -> list[str]:
    """The names ADK's SkillToolset matches `adk_additional_tools` against.

    Mirrors SkillToolset.__init__: toolsets first, then BaseTool, then any callable
    (wrapped in a FunctionTool, whose name is the function's __name__).
    """
    names = []
    for item in pool:
        if isinstance(item, BaseToolset):
            # A toolset's tool names come from an async get_tools(). For MCP that
            # starts or connects to a server, which isn't a unit test. Extend this
            # (e.g. with a fixed list of expected names) when the first one is added.
            pytest.fail(f"Toolsets in TOOL_POOL aren't supported by this test yet: {item!r}")
        elif isinstance(item, BaseTool):
            names.append(item.name)
        elif callable(item):
            names.append(FunctionTool(item).name)
        else:
            pytest.fail(f"Unrecognised entry in TOOL_POOL: {item!r}")
    return names


def test_skills_are_found():
    # Guards against a wrong SKILLS_DIR path, which would give an agent with no skills.
    assert SKILL_DIRS, "No skill folders (with a SKILL.md) found under skills/"


def test_pool_tool_names_are_unique():
    # SkillToolset stores the pool in a dict by name, so a duplicate silently
    # replaces the earlier tool.
    names = pool_tool_names(TOOL_POOL)
    duplicates = sorted({n for n in names if names.count(n) > 1})
    assert not duplicates, f"Duplicate tool names in TOOL_POOL: {duplicates}"


@pytest.mark.parametrize("skill_dir", SKILL_DIRS, ids=lambda p: p.name)
def test_skill_loads(skill_dir):
    # load_skill_from_dir validates the frontmatter and that `name:` matches the
    # folder name; it raises ValueError otherwise.
    skill = load_skill_from_dir(skill_dir)
    assert skill.frontmatter.description.strip(), "description is empty (it's what routing uses)"


@pytest.mark.parametrize("skill_dir", SKILL_DIRS, ids=lambda p: p.name)
def test_skill_tools_exist_in_pool(skill_dir):
    skill = load_skill_from_dir(skill_dir)
    wanted = skill.frontmatter.metadata.get("adk_additional_tools") or []
    missing = sorted(set(wanted) - set(pool_tool_names(TOOL_POOL)))
    assert not missing, (
        f"Skill {skill.name!r} unlocks tools that aren't in TOOL_POOL "
        f"(ADK would skip them silently): {missing}"
    )
