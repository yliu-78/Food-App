"""Smoke test for ProfileRepo's memory methods against real Firestore.

Run from the repo root (so `backend.app...` imports resolve):
    uv run --project backend python -m backend.scratch.memory_smoke

Writes under users/smoke-test-user/memories/ (not dev-user), then deletes what it wrote.
Comment out the cleanup block to leave the docs there and look at them in the Firestore console.
"""
import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from google.cloud import firestore

# load_dotenv(Path(__file__).resolve().parents[1] / ".env")  # GOOGLE_CLOUD_PROJECT

from backend.app.databases.firebase import ProfileRepo
from backend.app.models.memory import MemoryEntry

UID = "smoke-test-user"


def make_entries() -> list[MemoryEntry]:
    now = datetime.now(UTC)
    # Stagger created_at so list_memories' order_by("created_at") has a visible order.
    return [
        MemoryEntry(
            id=uuid.uuid4().hex, order_num=0, section="dietary",
            content="Vegetarian, but eats fish occasionally.",
            created_at=now - timedelta(minutes=2), last_updated=now - timedelta(minutes=2),
            source="user",
        ),
        MemoryEntry(
            id=uuid.uuid4().hex, order_num=1, section="dietary",
            content="Allergic to peanuts.",
            created_at=now - timedelta(minutes=1), last_updated=now - timedelta(minutes=1),
            source="user",
        ),
        MemoryEntry(
            id=uuid.uuid4().hex, order_num=0, section="equipment",
            content="Has an air fryer and a cast-iron pan; no oven.",
            created_at=now, last_updated=now,
            source="agent",
        ),
    ]


async def main():
    client = firestore.AsyncClient()
    repo = ProfileRepo(client)
    entries = make_entries()

    print("--- add_memory ---")
    for e in entries:
        saved = await repo.add_memory(UID, e)
        print(f"added {saved.id[:8]}  [{saved.section}] {saved.content}")

    print("\n--- list_memories ---")
    listed = await repo.list_memories(UID)
    for m in listed:
        print(f"{m.id[:8]}  {m.created_at:%H:%M:%S}  [{m.section}/{m.source}] {m.content}")
    written = {e.id for e in entries}
    found = written & {m.id for m in listed}
    print(f"found {len(found)}/{len(written)} of the entries just written")
    if not found:
        print("  -> nothing came back: check add_memory actually awaits .set()")
    # Round trip: what came back should equal what went in.
    by_id = {m.id: m for m in listed}
    for e in entries:
        if e.id in by_id and by_id[e.id] != e:
            print(f"  MISMATCH {e.id[:8]}:\n    sent {e}\n    got  {by_id[e.id]}")

    print("\n--- delete_memory ---")
    print("delete existing ->", await repo.delete_memory(UID, entries[0].id))   # expect True
    print("delete again    ->", await repo.delete_memory(UID, entries[0].id))   # expect False
    print("delete bogus id ->", await repo.delete_memory(UID, "does-not-exist"))  # expect False
    print("remaining:", len(await repo.list_memories(UID)))

    # --- cleanup ---
    for e in entries[1:]:
        await repo.delete_memory(UID, e.id)
    client.close()


if __name__ == "__main__":
    asyncio.run(main())
