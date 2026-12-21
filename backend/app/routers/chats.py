"""Chat sessions: the sidebar's session list, the session screen, and sending messages.

The request flow (see docs/api-contract.md):
    "New session"  → POST /chats                       → Chat (empty)
    Send           → POST /chats/{chat_id}/messages    → SSE stream of StreamEvent
    Open a session → GET  /chats/{chat_id}             → ChatDetail (chat + messages)

How to read a route (the other router files follow the same pattern):
    @router.get("/{chat_id}", responses=errors(401, 404))
        method + path (relative to the router's prefix, so GET /chats/{chat_id});
        `responses` documents the error codes on /docs and in the generated
        TypeScript types.
    def get_chat(chat_id: str, uid: CurrentUser)
        `chat_id` is filled from `{chat_id}` in the path; `CurrentUser` runs the
        auth dependency first. A Pydantic model parameter (like `body:
        SendMessageRequest` on send_message) is read from the JSON request body.
    -> ChatDetail
        the response model: FastAPI validates and serialises the return value
        with it, and it's what /docs shows as the response shape.
    Docstring: shown on /docs. Three parts: User (the screen and button, and what
        they see), Frontend (when it calls this and what it does with the
        response), Backend (what's read or written).
"""
from collections.abc import AsyncIterable

from fastapi import APIRouter, Depends, HTTPException
from fastapi.sse import EventSourceResponse

from backend.app.auth import CurrentUser
from backend.app.errors import NOT_IMPLEMENTED, errors, not_implemented
from backend.app.models import Chat, ChatDetail, Page, SendMessageRequest, StreamEvent
from backend.app.deps import ExistingChat, MainDep, RepoDep, UseGeneration

router = APIRouter(prefix="/chats", tags=["chats"])

@router.post("", responses=errors(401))
async def create_chat(uid: CurrentUser, repo: RepoDep) -> Chat:
    """Starts a new, empty chat session.

    User: sidebar → "New session", or the first Send on the Home screen.
    Frontend: calls it, then right away sends the typed text with
    POST /chats/{id}/messages and switches to the session screen (/chats/{id}).
    Backend: creates users/{uid}/chats/{id}; the first message later sets its title.
    """
    return await repo.create_chat(uid)


@router.get("", responses=errors(401))
def list_chats(uid: CurrentUser, cursor: str | None = None) -> Page[Chat]:
    """The user's past sessions, newest first.

    User: the "Sessions" list in the sidebar / mobile menu drawer.
    Frontend: loads it with the app shell; at the end of the list, asks for the
    next page by passing `next_cursor` back as `?cursor=`.
    Backend: reads users/{uid}/chats, ordered by last update.
    """
    raise HTTPException(501, NOT_IMPLEMENTED)


@router.get("/{chat_id}", responses=errors(401, 404))
async def get_chat(chat: ExistingChat, uid: CurrentUser, repo: RepoDep) -> ChatDetail:
    """Opens a past session with its whole conversation.

    User: clicking a session in the sidebar shows its title and every message and
    recipe card, as they were.
    Frontend: on the /chats/{id} page, renders `messages` oldest first; recipe
    messages become recipe cards.
    Backend: reads the chat and its messages. Unknown id or another user's chat → 404.
    """
    # A recipe message holds a COPY of the recipe as it was generated, so its
    # user_state is stale once a button was tapped: refresh it from the recipe doc.
    messages = await repo.list_messages(uid, chat.id)
    for m in messages:
        if m.content.kind == "recipe":
            fresh = await repo.get_recipe(uid, m.content.recipe.id)
            if fresh:
                m.content.recipe.user_state = fresh.user_state
    return ChatDetail(chat=chat, messages=messages)


@router.post(
    "/{chat_id}/messages",
    response_class=EventSourceResponse,
    responses=errors(401, 404, 429),
)
async def send_message(
    chat: ExistingChat, body: SendMessageRequest, uid: CurrentUser, main: MainDep,
    use_generation: UseGeneration
) -> AsyncIterable[StreamEvent]:
    """Sends what the user typed and streams back the reply (a recipe or text).

    User: Send (or a tweak chip). Their bubble appears, then live "thinking" text
    and status chips (Researching → Writing → Saving), then the recipe card or a
    text answer. About 5 s for text, about 40 s for a recipe.
    Frontend: reads the response as a stream of events (SSE) and updates the
    screen on each one: `message` adds a bubble, `thinking`/`status` show
    progress, `done` stops the spinner and updates "Recipes left today", `error`
    shows the problem.
    Backend: saves the user message, loads the profile + memory notes, runs the
    agent, saves the recipe and the reply. 404/429 come back before the stream
    starts; anything failing after that arrives as an `error` event.

    To implement (Slice 5, step 2d), once use_generation in deps.py works:
        1. Add the parameter `usage: UseGeneration`. That alone switches the daily
           limit on: FastAPI now runs use_generation before this function.
        2. Pass `usage_remaining=usage.limit - usage.used` to handle_message, so the
           `done` event carries the real number left.
    (Not added yet, because until use_generation is written every Send would fail.)
    """
    async for event in main.handle_message(
        uid, chat, body, 
        usage_remaining=use_generation.limit - use_generation.used
        ):
        yield event


@router.post("/{chat_id}/clear", responses=errors(401, 404))
async def clear_chat(chat: ExistingChat, uid: CurrentUser, repo: RepoDep) -> Chat:
    """Empties a session but keeps it in the sidebar.

    User: Session → "Clear session" → confirm dialog. Messages and unsaved recipes
    disappear; saved recipes stay on the Saved page.
    Frontend: calls it after the confirm, then shows the session as empty.
    Backend: deletes the chat's messages and unsaved recipes; saved ones get
    chat_id = null. Profile and events are untouched.

    To implement (Slice 4, step 3): `return await repo.clear_chat(uid, chat.id)`.
    `ExistingChat` already sent the 404 for an unknown (or another user's) chat.
    """
    return await repo.clear_chat(uid, chat.id)
