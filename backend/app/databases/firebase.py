"""Firestore access. The only module that knows collection paths.

Layout (HANDOFF §5):
    users/{uid}/chats/{chat_id}                    Chat (without `id`: the doc id is the id)
    users/{uid}/chats/{chat_id}/messages/{msg_id}  ChatMessage (without `id`)
    users/{uid}/recipes/{recipe_id}                StoredRecipe (without `id`)
"""
import uuid
from datetime import UTC, datetime

from google.cloud import firestore

from backend.app.models.profile import UserProfile
from backend.app.models.memory import MemoryEntry, MAX_MEMORIES
from backend.app.models import Chat, ChatMessage, MessageContent, StoredRecipe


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

