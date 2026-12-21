"""Shared FastAPI dependencies. A route asks for one by type: `main: MainDep`.

How it works
------------
`Depends(fn)` is only a marker that stores `fn`. `Annotated[T, Depends(fn)]` attaches
that marker to a type: `T` is for the editor/type checker, the marker is what FastAPI
reads. At startup FastAPI inspects each route's signature; for every parameter whose
annotation carries a `Depends`, it calls `fn` on each request and passes the result
in. It recurses into `fn`'s own parameters (so `existing_chat` gets `uid` and `repo`
resolved first) and caches each dependency once per request. Like pytest fixtures.

Where `request` and `app.state` come from
-----------------------------------------
`Request` is a type FastAPI provides itself, no `Depends` needed. Per request:
uvicorn turns the HTTP bytes into an ASGI scope dict, Starlette adds `scope["app"]`
(the one `FastAPI()` object from main.py), and FastAPI wraps the scope as `Request`.

    request.headers / url / query_params / body  -> from the client, per request
    request.app.state.*                          -> from our server, same every request

`lifespan` in main.py creates one `Main` and one `ChatRepo` at startup and stores them
on `app.state`, so `get_main` / `get_repo` just follow `request.app` back to them.
Nothing checks they were set: if lifespan didn't run (e.g. a test built the app
without it), `request.app.state.repo` raises AttributeError -> 500. In tests, use
`with TestClient(app)` (runs lifespan) or `app.dependency_overrides[get_repo] = ...`.

Why not import the objects directly: main.py imports the routers, so routers can't
import main.py (circular; hence `Main` is only imported under TYPE_CHECKING and
written as the string "Main"). Overrides also make swapping in fakes trivial.
"""
from typing import TYPE_CHECKING, Annotated
from datetime import datetime, UTC

from fastapi import Depends, HTTPException, Request

from backend.app.auth import CurrentUser
from backend.app.databases.firebase import ChatRepo, EventRepo, ProfileRepo, UsageRepo
from backend.app.models import Chat, UsageInfo

if TYPE_CHECKING:  # editor-only import; at runtime this would be circular
    from backend.app.main import Main


def get_main(request: Request) -> "Main":
    return request.app.state.main

def get_repo(request: Request) -> ChatRepo:
    return request.app.state.repo

def get_profile(request: Request) -> ProfileRepo:
    return request.app.state.profiles

def get_events(request: Request) -> EventRepo:
    # Slice 3: needs `app.state.events = EventRepo(client)` in main.py's lifespan
    # (guide step 2). Until then a route using EventsDep fails with AttributeError → 500.
    return request.app.state.events

def get_usage(request: Request) -> UsageRepo:
    return request.app.state.usage

MainDep = Annotated["Main", Depends(get_main)]
RepoDep = Annotated[ChatRepo, Depends(get_repo)]
ProfileDep = Annotated[ProfileRepo, Depends(get_profile)]
EventsDep = Annotated[EventRepo, Depends(get_events)]
UsageDep = Annotated[UsageRepo, Depends(get_usage)]


async def existing_chat(chat_id: str, uid: CurrentUser, repo: RepoDep) -> Chat:
    """404 unless users/{uid}/chats/{chat_id} exists. Because the path includes the
    uid, another user's chat id is also a 404 (we don't reveal that it exists)."""
    chat = await repo.get_chat(uid, chat_id)
    if chat is None:
        raise HTTPException(404, "not_found")
    return chat

ExistingChat = Annotated[Chat, Depends(existing_chat)]


async def use_generation(chat: ExistingChat, uid: CurrentUser, usage: UsageDep) -> HTTPException | UsageInfo:
    """Lets a message through only if the user has some left today (Slice 5, step 2c).

    User: after 30 messages, Send shows "You've used today's recipes. More tomorrow."
    Goal: the gate in front of Gemini. A dependency runs BEFORE the stream opens, so
    it can still answer with a real 429; inside the stream the 200 is already sent.
    Called by: FastAPI, on every POST /chats/{id}/messages, once send_message has a
    parameter `usage: UseGeneration`.

    In (all filled in by FastAPI):
         chat   not used in the body. Asking for it makes the 404 check run first, so
                a message to an unknown chat doesn't cost the user one of their 30.
         uid    who is sending, from the sign-in token
         usage  the UsageRepo
    Out: UsageInfo, with this message already counted. send_message uses it to work
         out how many are left.
    Error: at the limit, raise HTTPException(429, "rate_limited") with the header
         "Retry-After": the seconds until the counter resets, as a string.

    What to do: call `usage.use_one(uid)`. If it gives a UsageInfo, return it. If it
    gives None, get `resets_at` from `usage.get(uid)`, work out the whole seconds
    from now until then (at least 1), and raise the 429.
    """
    if (usage_info := await usage.use_one(uid)) is None:
        resets_at = (await usage.get(uid)).resets_at
        seconds = int((resets_at - datetime.now(UTC)).total_seconds())
        raise HTTPException(429, "rate_limited", headers={"Retry-After": str(max(seconds, 1))})
    else:
        return usage_info

UseGeneration = Annotated[UsageInfo, Depends(use_generation)]
