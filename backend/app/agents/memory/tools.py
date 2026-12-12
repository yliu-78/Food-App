"""The agent's memory tools: remember / forget / update_memory (HANDOFF §5 "Memory", §6).

Always-on tools on food_agent (not in the skill TOOL_POOL), because any message can
reveal a preference. Pass `MemoryTools(profile_repo).as_tools()` to build_food_agent.

How ADK sees these methods:
- tool name = method name; tool description = the docstring; parameters = type hints
  + the `Args:` section. The docstring is the model's instructions: write it for the model.
- `self` and `tool_context` are hidden from the model. ADK fills `tool_context` itself;
  its `user_id` is the uid given to Runner.run_async, which came from the verified token.
  So the model can never choose whose notes it touches.
- Return a dict, never raise: the dict goes back to the model as the tool result,
  while an exception would abort the whole agent run.

Tests: tests/unit/agents/test_memory_tools.py (requirements listed at the top).
"""
import logging
import uuid
from datetime import UTC, datetime

from google.adk.tools import ToolContext

from backend.app.databases.firebase import ProfileRepo
from backend.app.models.memory import MAX_MEMORIES, MemoryEntry

log = logging.getLogger(__name__)


def _norm(text: str) -> str:
    """Comparison key: case- and whitespace-insensitive."""
    return " ".join(text.split()).casefold()


def _error(message: str) -> dict:
    return {"status": "error", "message": message}


class MemoryTools:
    def __init__(self, repo: ProfileRepo):
        self.repo = repo

    def as_tools(self) -> list:
        """Bound methods, so `self` is already filled in and ADK sees plain functions."""
        return [self.remember, self.forget, self.update_memory]

    async def remember(self, content: str, section: str, tool_context: ToolContext) -> dict:
        """Save ONE lasting fact about the user for future conversations.

        Use for stable preferences, kitchen and household facts, reactions to past
        recipes, and formatting wishes. Never for allergies, intolerances or diets.
        To change an existing note, use update_memory instead.

        Args:
          content: the fact as one short sentence, e.g. "Cooks in grams, not cups."
          section: an existing section name from MEMORY NOTES if one fits;
            otherwise a new short heading (2-3 words).
        """
        uid = tool_context.user_id
        content, section = content.strip(), section.strip()
        if not content or not section:
            return _error("content and section must not be empty.")
        try:
            existing = await self.repo.list_memories(uid)

            # Same fact already stored: report success, don't duplicate.
            for e in existing:
                if _norm(e.content) == _norm(content):
                    return {"status": "ok", "memory_id": e.id, "message": "Already remembered."}

            if len(existing) >= MAX_MEMORIES:
                return _error("Memory is full. Ask the user which note to forget.")

            # Reuse an existing section's exact spelling ("formatting" -> "Formatting").
            section = next((e.section for e in existing if _norm(e.section) == _norm(section)), section)

            now = datetime.now(UTC)
            entry = MemoryEntry(
                id=uuid.uuid4().hex,
                order_num=sum(1 for e in existing if e.section == section),  # next slot in its section
                section=section, content=content, source="agent",
                created_at=now, last_updated=now,
            )
            await self.repo.add_memory(uid, entry)
        except Exception:
            log.exception("remember failed")
            return _error("Could not save the note right now. Don't tell the user it was saved.")
        return {"status": "ok", "memory_id": entry.id}

    async def forget(self, memory_id: str, tool_context: ToolContext) -> dict:
        """Delete one memory note that is wrong, outdated, or the user asked to forget.

        Args:
          memory_id: the id shown in square brackets in MEMORY NOTES.
        """
        try:
            deleted = await self.repo.delete_memory(tool_context.user_id, memory_id.strip())
        except Exception:
            log.exception("forget failed")
            return _error("Could not delete the note right now.")
        if not deleted:
            return _error(f"No note with id {memory_id!r}. Check the ids in MEMORY NOTES.")
        return {"status": "ok"}

    async def update_memory(self, memory_id: str, content: str, tool_context: ToolContext) -> dict:
        """Reword one existing memory note, e.g. when a preference has changed.

        Keeps the note's section and position; only the text changes.

        Args:
          memory_id: the id shown in square brackets in MEMORY NOTES.
          content: the new fact as one short sentence, replacing the old text.
        """
        uid = tool_context.user_id
        memory_id, content = memory_id.strip(), content.strip()
        if not content:
            return _error("content must not be empty. Use forget to delete a note.")
        try:
            # One read of the caller's own notes: an id from another user is simply not found.
            existing = await self.repo.list_memories(uid)
            old = next((e for e in existing if e.id == memory_id), None)
            if old is None:
                return _error(f"No note with id {memory_id!r}. Check the ids in MEMORY NOTES.")
            new = old.model_copy(update={"content": content, "last_updated": datetime.now(UTC)})
            await self.repo.add_memory(uid, new)  # same id, so .set() overwrites the doc
        except Exception:
            log.exception("update_memory failed")
            return _error("Could not update the note right now.")
        return {"status": "ok", "memory_id": new.id}
