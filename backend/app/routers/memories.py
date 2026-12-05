from collections.abc import AsyncIterable

from fastapi import APIRouter, Depends, HTTPException
from fastapi.sse import EventSourceResponse

from backend.app.auth import CurrentUser
from backend.app.errors import NOT_IMPLEMENTED, errors, not_implemented
from backend.app.models import Chat, ChatDetail, Page, SendMessageRequest, StreamEvent
from backend.app.deps import ExistingChat, MainDep, RepoDep

from backend.app.models.memory import MemoryEntry, MemorySection, MemoryDoc


router = APIRouter(prefix="/memories", tags=["chats"])

@router.post("", responses=errors(401))
def add_memory():

    return






