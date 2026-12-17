"""Firestore access. The only module that knows collection paths.

Layout (HANDOFF §5):
    users/{uid}/chats/{chat_id}                    Chat (without `id`: the doc id is the id)
    users/{uid}/chats/{chat_id}/messages/{msg_id}  ChatMessage (without `id`)
    users/{uid}/recipes/{recipe_id}                StoredRecipe (without `id`)
    events/{event_id}                              Event (top-level; `uid` is a field)
    user_features/{uid}                            UserFeatures
"""
import uuid
from datetime import UTC, datetime

from google.cloud import firestore
from google.cloud.firestore import FieldFilter

from backend.app.models.profile import UserProfile, ProfileUpdate
from backend.app.models.memory import MemoryEntry, MAX_MEMORIES
from backend.app.models import (Chat, ChatMessage, Event, MessageContent, RecipeUserState,
                                StoredRecipe, UserFeatures)


class ChatRepo:
    def __init__(self, client: firestore.AsyncClient):
        self.db = client

    # --- paths (references only, no network) ---
    def _chats(self, uid: str):
        return self.db.collection("users").document(uid).collection("chats")

    def _messages(self, uid: str, chat_id: str):
        return self._chats(uid).document(chat_id).collection("messages")

    def _recipes(self, uid: str):
        return self.db.collection("users").document(uid).collection("recipes")

    # --- chats ---
    async def create_chat(self, uid: str) -> Chat:
        now = datetime.now(UTC)
        chat = Chat(id=uuid.uuid4().hex, title="New session", created_at=now, updated_at=now)
        await self._chats(uid).document(chat.id).set(chat.model_dump(exclude={"id"}))
        return chat

    async def get_chat(self, uid: str, chat_id: str) -> Chat | None:
        snap = await self._chats(uid).document(chat_id).get()
        return Chat(id=snap.id, **snap.to_dict()) if snap.exists else None

    async def touch_chat(self, uid: str, chat_id: str, *, title: str | None = None,
                         new_recipe: bool = False) -> None:
        """Bump updated_at (sidebar order), optionally set the title and count a recipe."""
        changes: dict = {"updated_at": datetime.now(UTC)}
        if title is not None:
            changes["title"] = title
        if new_recipe:
            changes["recipe_count"] = firestore.Increment(1)  # done on the server, safe if two requests race
        await self._chats(uid).document(chat_id).update(changes)

    # --- messages ---
    async def add_message(self, uid: str, chat_id: str, role: str,
                          content: MessageContent) -> ChatMessage:
        msg = ChatMessage(id=uuid.uuid4().hex, role=role, content=content,
                          created_at=datetime.now(UTC))
        await self._messages(uid, chat_id).document(msg.id).set(msg.model_dump(exclude={"id"}))
        return msg

    async def list_messages(self, uid: str, chat_id: str) -> list[ChatMessage]:
        query = self._messages(uid, chat_id).order_by("created_at")
        return [ChatMessage(id=d.id, **d.to_dict()) async for d in query.stream()]

    # --- recipes ---
    async def save_recipe(self, uid: str, recipe: StoredRecipe) -> None:
        await self._recipes(uid).document(recipe.id).set(recipe.model_dump(exclude={"id"}))

    async def get_recipe(self, uid: str, recipe_id: str) -> StoredRecipe | None:
        """One recipe, or None if users/{uid}/recipes/{recipe_id} doesn't exist (Slice 3, step 2).

        Same shape as get_chat: `.get()` the document; if `snap.exists`, rebuild it
        with `StoredRecipe(id=snap.id, **snap.to_dict())` (the id isn't stored in the
        fields, it IS the document id). Because the path contains the uid, another
        user's recipe id also gives None, and the route turns that into a 404.
        """
        snap = await self._recipes(uid).document(recipe_id).get()
        return StoredRecipe(id=snap.id, **snap.to_dict()) if snap.exists else None

    async def set_user_state(self, uid: str, recipe_id: str, state: RecipeUserState) -> None:
        """Overwrite only the recipe's `user_state` field (Slice 3, step 2).

        Use `.update({"user_state": state.model_dump()})` on the recipe document:
        `update` changes the named fields and leaves the rest (the recipe, generation
        metadata) alone; `set` would replace the whole document. `update` raises
        NotFound if the document is missing; callers check it exists first.
        """
        await self._recipes(uid).document(recipe_id).update({"user_state": state.model_dump()})


class EventRepo:
    """The event log and the features derived from it (HANDOFF §5, layers 2 and 3).

        events/{event_id}     Event, top-level and append-only (one collection to
                              export to BigQuery later). `uid` is a field, not a path.
        user_features/{uid}   UserFeatures, rebuilt from events by features.rebuild().

    Only add, never update or delete events: "Clear activity history" / "Delete
    profile" (Slice 4) are the one exception and get their own method then.
    """

    def __init__(self, client: firestore.AsyncClient):
        self.db = client

    # --- paths (references only, no network) ---
    def _events(self):
        return self.db.collection("events")

    def _features(self):
        return self.db.collection("user_features")

    # --- events ---
    async def add_event(self, event: Event) -> None:
        """Append one event (Slice 3, step 2).

        `.document(event.event_id).set(event.model_dump())`. Unlike chats, keep
        `event_id` inside the fields too (don't exclude it): an exported events table
        needs it as a column.
        """
        await self._events().document(event.event_id).set(event.model_dump())

    async def list_events(self, uid: str) -> list[Event]:
        """All of one user's events, oldest first (Slice 3, step 2).

        Query: `self._events().where(filter=FieldFilter("uid", "==", uid))`, then
        `async for d in query.stream()` → `Event.model_validate(d.to_dict())`.
        Sort by `ts` in Python (`sorted(..., key=lambda e: e.ts)`), NOT with
        `.order_by("ts")`: a where on one field + order_by on another needs a
        composite index in Firestore, which we'd have to create and deploy. A
        user's events fit in memory easily at pilot scale.
        """
        query = self._events().where(filter=FieldFilter("uid", "==", uid))
        events = [Event.model_validate(d.to_dict()) async for d in query.stream()]
        return sorted(events, key=lambda e: e.ts)

    # --- derived features ---
    async def get_features(self, uid: str) -> UserFeatures | None:
        """user_features/{uid}, or None if it was never built (Slice 3, step 2).

        Same pattern as ProfileRepo.get_profile: `.get()`, then
        `UserFeatures.model_validate(snap.to_dict())` if it exists.
        """
        snap = await self._features().document(uid).get()
        return UserFeatures.model_validate(snap.to_dict()) if snap.exists else None

    async def put_features(self, features: UserFeatures) -> None:
        """Replace user_features/{features.uid} with this one (Slice 3, step 2).

        `.set(features.model_dump())`: a full replace on purpose, because the
        document is always recomputed whole from the events.
        """
        await self._features().document(features.uid).set(features.model_dump())

class ProfileRepo:
    def __init__(self, client: firestore.AsyncClient):
        self.db = client

    def _user(self, uid: str):
        return self.db.collection("users").document(uid)

    def _memories(self, uid: str):
        return self._user(uid).collection("memories")

    # --- profile (users/{uid}) ---
    async def get_profile(self, uid: str) -> UserProfile | None:
        snap = await self._user(uid).get()
        return UserProfile.model_validate(snap.to_dict()) if snap.exists else None

    async def put_profile(self, uid: str, update: ProfileUpdate) -> UserProfile:
        """Write the profile from the onboarding form. A profile existing = onboarding done."""
        now = datetime.now(UTC)
        profile = UserProfile(**update.model_dump(), created_at=now, updated_at=now)
        await self._user(uid).set(profile.model_dump())
        return profile

    # --- memories (users/{uid}/memories/{id}) ---
    async def list_memories(self, uid: str) -> list[MemoryEntry]:
        query = self._memories(uid).order_by("created_at").limit(MAX_MEMORIES)
        return [MemoryEntry(id=d.id, **d.to_dict()) async for d in query.stream()]

    async def add_memory(self, uid: str, memoryentry: MemoryEntry) -> MemoryEntry:
        ...  # same pattern as ChatRepo.create_chat: uuid4().hex id, now, .set(model_dump(exclude={"id"}))
        await self._memories(uid).document(memoryentry.id).set(memoryentry.model_dump(exclude={"id"}))
        return memoryentry

    async def delete_memory(self, uid: str, memory_id: str) -> bool:
        """False if it didn't exist, so `forget` can tell the model."""
        ref = self._memories(uid).document(memory_id)
        if not (await ref.get()).exists:
            return False
        await ref.delete()
        return True

