"""MemoryTools (app/agents/memory/tools.py): the agent's remember / forget / update_memory.

No Firestore and no LLM: a FakeRepo with the same async methods as ProfileRepo,
backed by a dict, and a stand-in tool_context carrying only `user_id`.

Requirements
  remember(content, section)
    R1  saves under tool_context.user_id with source="agent"; returns status ok + memory_id
    R2  order_num counts up within a section, independently per section (0, 1, ...)
    R3  trims whitespace; reuses an existing section whose name differs only in case
    R4  the same fact (case/whitespace-insensitive) already stored -> ok, existing id, no new note
    R5  empty content or section -> error, nothing saved
    R6  MAX_MEMORIES notes already stored -> error, nothing saved
  forget(memory_id)
    F1  deletes the caller's note -> ok
    F2  unknown id, or another user's id -> error, nothing deleted
  update_memory(memory_id, content)
    U1  changes content + last_updated; keeps id, section, order_num, created_at
    U2  unknown id or empty content -> error, nothing changed
  all tools
    A1  a repo failure returns an error dict instead of raising (an exception would abort the run)
    A2  as_tools() exposes exactly remember, forget, update_memory; the model's schema
        never includes tool_context
"""
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from google.adk.tools import FunctionTool

from backend.app.agents.memory.tools import MemoryTools
from backend.app.models.memory import MAX_MEMORIES, MemoryEntry


@pytest.fixture
def anyio_backend():
    return "asyncio"  # anyio would otherwise also try trio, which isn't installed


class FakeRepo:
    """In-memory stand-in for ProfileRepo: {uid: {memory_id: MemoryEntry}}."""

    def __init__(self):
        self.store: dict[str, dict[str, MemoryEntry]] = {}

    async def list_memories(self, uid):
        return sorted(self.store.get(uid, {}).values(), key=lambda e: e.created_at)

    async def add_memory(self, uid, entry):
        self.store.setdefault(uid, {})[entry.id] = entry  # overwrite, like Firestore .set()
        return entry

    async def delete_memory(self, uid, memory_id):
        return self.store.get(uid, {}).pop(memory_id, None) is not None


class BrokenRepo(FakeRepo):
    async def list_memories(self, uid):
        raise RuntimeError("firestore down")


def ctx(uid="u1"):
    return SimpleNamespace(user_id=uid)


def notes(repo, uid="u1"):
    return list(repo.store.get(uid, {}).values())


def make_entry(i, section="Tastes", uid_content=None):
    now = datetime.now(UTC)
    return MemoryEntry(id=f"m{i}", order_num=i, section=section, content=uid_content or f"fact {i}",
                       created_at=now, last_updated=now, source="agent")


@pytest.fixture
def repo():
    return FakeRepo()


@pytest.fixture
def tools(repo):
    return MemoryTools(repo)


# --- remember ---

@pytest.mark.anyio
async def test_remember_saves_under_callers_uid(tools, repo):  # R1
    result = await tools.remember("Cooks in grams", "Formatting", ctx("u1"))

    assert result["status"] == "ok"
    [entry] = notes(repo, "u1")
    assert entry.id == result["memory_id"]
    assert (entry.content, entry.section, entry.source) == ("Cooks in grams", "Formatting", "agent")
    assert notes(repo, "u2") == []


@pytest.mark.anyio
async def test_remember_order_num_counts_per_section(tools, repo):  # R2
    await tools.remember("a", "Tastes", ctx())
    await tools.remember("b", "Kitchen", ctx())
    await tools.remember("c", "Tastes", ctx())

    order = {e.content: e.order_num for e in notes(repo)}
    assert order == {"a": 0, "b": 0, "c": 1}


@pytest.mark.anyio
async def test_remember_trims_and_reuses_section_case_insensitively(tools, repo):  # R3
    await tools.remember("Has a wok", "Kitchen & equipment", ctx())
    await tools.remember("  No oven  ", "  kitchen & EQUIPMENT ", ctx())

    by_content = {e.content: e for e in notes(repo)}
    assert set(by_content) == {"Has a wok", "No oven"}
    assert by_content["No oven"].section == "Kitchen & equipment"
    assert by_content["No oven"].order_num == 1


@pytest.mark.anyio
async def test_remember_same_fact_twice_keeps_one_note(tools, repo):  # R4
    first = await tools.remember("Cooks in grams", "Formatting", ctx())
    second = await tools.remember("  cooks in GRAMS ", "Formatting", ctx())

    assert second["status"] == "ok"
    assert second["memory_id"] == first["memory_id"]
    assert len(notes(repo)) == 1


@pytest.mark.anyio
@pytest.mark.parametrize("content, section", [("", "Tastes"), ("   ", "Tastes"), ("Likes heat", " ")])
async def test_remember_rejects_empty_input(tools, repo, content, section):  # R5
    result = await tools.remember(content, section, ctx())

    assert result["status"] == "error"
    assert notes(repo) == []


@pytest.mark.anyio
async def test_remember_refuses_when_full(tools, repo):  # R6
    for i in range(MAX_MEMORIES):
        await repo.add_memory("u1", make_entry(i))

    result = await tools.remember("one too many", "Tastes", ctx())

    assert result["status"] == "error"
    assert len(notes(repo)) == MAX_MEMORIES


# --- forget ---

@pytest.mark.anyio
async def test_forget_deletes_callers_note(tools, repo):  # F1
    saved = await tools.remember("Cooks in grams", "Formatting", ctx())

    result = await tools.forget(saved["memory_id"], ctx())

    assert result["status"] == "ok"
    assert notes(repo) == []


@pytest.mark.anyio
async def test_forget_unknown_or_other_users_id_is_an_error(tools, repo):  # F2
    other = await tools.remember("Not yours", "Tastes", ctx("u2"))

    assert (await tools.forget("no-such-id", ctx("u1")))["status"] == "error"
    assert (await tools.forget(other["memory_id"], ctx("u1")))["status"] == "error"
    assert len(notes(repo, "u2")) == 1


# --- update_memory ---

@pytest.mark.anyio
async def test_update_changes_content_and_keeps_the_rest(tools, repo):  # U1
    await tools.remember("first", "Tastes", ctx())
    saved = await tools.remember("Likes mild food", "Tastes", ctx())
    before = repo.store["u1"][saved["memory_id"]]

    result = await tools.update_memory(saved["memory_id"], "  Likes medium heat ", ctx())

    assert result["status"] == "ok"
    after = repo.store["u1"][saved["memory_id"]]
    assert after.content == "Likes medium heat"
    assert (after.id, after.section, after.order_num, after.created_at) == (
        before.id, before.section, before.order_num, before.created_at)
    assert after.last_updated >= before.last_updated
    assert len(notes(repo)) == 2


@pytest.mark.anyio
async def test_update_unknown_id_or_empty_content_is_an_error(tools, repo):  # U2
    saved = await tools.remember("Likes mild food", "Tastes", ctx())
    other = await tools.remember("Not yours", "Tastes", ctx("u2"))

    assert (await tools.update_memory("no-such-id", "x", ctx()))["status"] == "error"
    assert (await tools.update_memory(other["memory_id"], "x", ctx("u1")))["status"] == "error"
    assert (await tools.update_memory(saved["memory_id"], "  ", ctx()))["status"] == "error"
    assert repo.store["u1"][saved["memory_id"]].content == "Likes mild food"
    assert repo.store["u2"][other["memory_id"]].content == "Not yours"


# --- all tools ---

@pytest.mark.anyio
async def test_repo_failure_returns_error_instead_of_raising():  # A1
    tools = MemoryTools(BrokenRepo())

    assert (await tools.remember("x", "Tastes", ctx()))["status"] == "error"
    assert (await tools.update_memory("m1", "x", ctx()))["status"] == "error"


@pytest.mark.anyio
async def test_forget_repo_failure_returns_error():  # A1
    class BrokenDelete(FakeRepo):
        async def delete_memory(self, uid, memory_id):
            raise RuntimeError("firestore down")

    assert (await MemoryTools(BrokenDelete()).forget("m1", ctx()))["status"] == "error"


def test_as_tools_and_model_facing_schema(tools):  # A2
    funcs = tools.as_tools()
    assert [f.__name__ for f in funcs] == ["remember", "forget", "update_memory"]

    expected = {"remember": {"content", "section"},
                "forget": {"memory_id"},
                "update_memory": {"memory_id", "content"}}
    for f in funcs:
        decl = FunctionTool(f)._get_declaration()
        # ADK 2.x puts the schema in parameters_json_schema (not .parameters)
        assert set(decl.parameters_json_schema["properties"]) == expected[f.__name__]
        assert decl.description  # the docstring is the model's instructions
