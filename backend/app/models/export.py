"""GET /profile/export: everything stored about the user, as one JSON download
(the GDPR right of access). This is the only place `Event` is sent over the API."""

from datetime import datetime

from pydantic import BaseModel

from backend.app.models.chat import ChatDetail
from backend.app.models.event import Event
from backend.app.models.memory import MemoryEntry
from backend.app.models.profile import UserProfile
from backend.app.models.recipe import StoredRecipe
from backend.app.models.trace import AgentTrace

class DataExport(BaseModel):
    exported_at: datetime
    uid: str
    email: str | None
    profile: UserProfile | None
    memories: list[MemoryEntry] = []  # "What the assistant remembers" (HANDOFF §9: personal data)
    chats: list[ChatDetail]  # each chat with its messages
    recipes: list[StoredRecipe]  # saved and unsaved, with generation metadata
    events: list[Event]
    runs: list[AgentTrace] = []
