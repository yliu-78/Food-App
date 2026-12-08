# Step 2 guide: wiring the agent to the API

A walkthrough for connecting `Main.run_agent()` to the HTTP endpoints, with Firestore as the store. It's written for someone on their second FastAPI project and their first Firebase one. Work through it top to bottom. Every step ends with a way to check that it works before you move on.

When you've finished, sending `POST /chats/{id}/messages` will run the agent, save both messages to Firestore and stream the reply back. That's the backend half of the Step 2 "walking skeleton".

**Status: done (2026-12-05).** Parts A–D and F are built; Part E (tests) is deferred on purpose. Where the code ended up differs a little from this guide: `ChatRepo` is in `app/databases/firebase.py` (not `app/db.py`), and `DEV_AUTH` is read in `auth.py` (there's no `config.py` yet). Next: [step2c-deploy.md](step2c-deploy.md).

---

## Part 0: the mental model

(For a fuller walkthrough of FastAPI startup, `/docs`, how parameters are filled and the whole message flow, see [learning/fastapi-request-flow.md](../learning/fastapi-request-flow.md).)

### FastAPI in six ideas

| Idea | What it is | Streamlit / Python analogy |
|---|---|---|
| **App** (`app = FastAPI()` in `main.py`) | The server object. uvicorn runs it, and it turns HTTP requests into function calls. | The whole Streamlit script, but it only runs when a request arrives. |
| **Route** (`@router.post("/chats")` on a function) | Maps one method + path to one Python function. The function's parameters are filled from the request, and its return value becomes the JSON response. | A button callback, except a URL triggers it instead of a click. |
| **Router** (`APIRouter(prefix="/chats")`) | A group of routes in one file. `app.include_router(...)` attaches it to the app. | A module of related callbacks. |
| **Parameters** | FastAPI decides where each parameter comes from by looking at it: `chat_id: str` matching `{chat_id}` in the path means it comes from the URL; a Pydantic model (`body: SendMessageRequest`) means it's read from the JSON body; `Annotated[..., Depends(f)]` means "call `f` first and pass me its result". | Function arguments, but FastAPI fills them in for you. |
| **Dependencies** (`Depends(f)`) | Functions that run **before** the route. They can return a value (the uid, a db handle) or raise an `HTTPException` to stop the request with a 401/404. | Like a decorator or a pytest fixture: shared setup that every route can ask for. |
| **Lifespan + `app.state`** | Code that runs once at server start and once at shutdown. Expensive shared objects (the ADK Runner, the Firestore client) are created here and stored on `app.state`. | `@st.cache_resource`: build it once, reuse it on every request. |

**Why `async def` matters.** A server handles many requests at once on one event loop. Inside an `async def` route, a blocking call (`time.sleep`, a sync Firestore client, `Runner.run()`) freezes **every** user's request until it returns. So everything here uses async versions and is `await`ed. You've already met this with `run_async`.

**What a request goes through:**
```
HTTP request → FastAPI matches the route → runs its dependencies → calls the route function
             → validates the return value against the `-> Model` annotation → JSON response
```

### Firebase and Firestore in five ideas

1. **Firebase is a set of Google products for app developers** that sits on top of a normal GCP project. Your GCP project *becomes* a Firebase project when you "add Firebase" to it in the console. Same project id, same billing, nothing to migrate.
2. **Firestore is a GCP database. You don't need the Firebase console to use it.** `infra/setup.sh` already created the `(default)` database in `europe-west2`. The backend connects with the same credentials as Vertex AI (ADC: `gcloud auth application-default login` locally, the service account on Cloud Run). **Part B of this guide doesn't need Firebase at all.**
3. **Firestore stores documents inside collections.** A document is basically a dict (strings, numbers, booleans, datetimes, nested dicts, lists). A collection is a folder of documents. A document can contain sub-collections. Every document has a **path**, like a file path:
   ```
   users/dev-user/chats/abc123                  ← a Chat document
   users/dev-user/chats/abc123/messages/m1      ← a ChatMessage document
   ```
   There's no schema and no `CREATE TABLE`: writing to a path that doesn't exist creates it. Your Pydantic models are the schema. `model_dump()` on the way in, `Model.model_validate(dict)` on the way out.
4. **Limits to remember:** 1 MiB per document (why messages are a sub-collection), no lists of lists (why traces store events as JSON strings), and queries only filter and sort on fields (no joins, no full-text search).
5. **Firebase Auth is only needed for sign-in (Part E).** The frontend shows "Sign in with Google" using Firebase's JS SDK, and gets back an **ID token**, a signed string that says "this is user X". It sends that token with every request. The backend checks the signature with `firebase_admin.auth.verify_id_token(token)` and gets the `uid`. Until then, `auth.py` returns `"dev-user"`, so all of Parts A–D work without sign-in.

### Who does what

```
routers/chats.py   HTTP only: paths, status codes, request body, streaming. No Firestore, no ADK.
deps.py (new)      Dependencies: get Main, get the repo, "does this chat exist?" (→ 404)
main.py  Main      Orchestration: save message → run agent → convert reply → save → stream events
db.py (new)        Firestore only: read/write Pydantic models at the right paths
agents/food_agent  The LLM part. Unchanged in this guide.
```
Each layer only calls the one below it. That's why `scratch/try_main.py`, the evals and the API can all reuse `Main`.

---

## Part A: fix two bugs first (10 min)

### A1. `run_agent` returns a dict
*Decided 2026-12-05: the dict stays.* `run_agent` returns `{"reply": AgentReply | None, "session": Session, "trace": AgentTrace}` (signature `-> dict[str, Any]`, keys listed in its docstring). Callers read it by key: `outputs = await self.run_agent(...)`, then `outputs["reply"]`, `outputs["trace"]`. Don't unpack it as `reply, trace = ...`: unpacking a dict gives its *keys*, and three keys into two names raises `ValueError: too many values to unpack`.

### A2. The `.env` path (optional cleanup, nothing breaks)
`main.py` loads the anchored path first and only falls back to `load_dotenv("backend\.env")` in an `except:`. The fallback never runs: `load_dotenv` returns `False` for a missing file rather than raising. So it's dead code plus a `SyntaxWarning` for `\.`. Deleting the `try/except` and keeping just this line is tidier:
```python
load_dotenv(Path(__file__).resolve().parents[1] / ".env")
```
`parents[0]` is `app/` and `parents[1]` is `backend/`, which is correct for `backend/app/main.py`.

**Check:** `cd backend; uv run python scratch/try_main.py "hello"` prints a reply and a trace.

---

## Part B: Firestore (`db.py`)

### B1. Try Firestore by hand first (15 min, a throwaway script)
Before writing any app code, see a document go in and come out. Create `backend/scratch/try_firestore.py`:
```python
import asyncio
from datetime import UTC, datetime
from pathlib import Path

from dotenv import load_dotenv
from google.cloud import firestore

load_dotenv(Path(__file__).resolve().parents[1] / ".env")  # GOOGLE_CLOUD_PROJECT

async def main():
    db = firestore.AsyncClient()                     # project from env, database "(default)"
    ref = db.collection("users").document("dev-user").collection("chats").document()  # .document() with no id = auto id
    await ref.set({"title": "Test chat", "created_at": datetime.now(UTC)})
    snap = await ref.get()
    print(snap.id, snap.exists, snap.to_dict())

asyncio.run(main())
```
Run it: `cd backend; uv run python scratch/try_firestore.py`.

**Check:** open the GCP console → Firestore → Data and you'll see `users/dev-user/chats/<id>` with your fields. Delete it there afterwards.

What you just saw:
- `firestore.AsyncClient()` finds credentials through ADC, the same way Vertex does. No keys.
- **A reference (`ref`) is only a path.** Nothing touches the network until you `await` something on it (`set`, `get`, `update`, `delete`).
- `datetime` is stored as a Firestore Timestamp and comes back as a `datetime` subclass, which Pydantic accepts.

The Python package (`google-cloud-firestore` 2.34) is already installed as part of `firebase-admin`, so there's nothing to `uv add`.

### B2. Write `backend/app/db.py`
One class that hides the Firestore paths. Everything else talks to it in terms of your Pydantic models.

```python
"""Firestore access. The only module that knows collection paths.

Layout (HANDOFF §5):
    users/{uid}/chats/{chat_id}                    Chat (without `id`: the doc id is the id)
    users/{uid}/chats/{chat_id}/messages/{msg_id}  ChatMessage (without `id`)
    users/{uid}/recipes/{recipe_id}                StoredRecipe (without `id`)
"""
import uuid
from datetime import UTC, datetime

from google.cloud import firestore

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
```

Design notes:
- **The `id` isn't stored inside the document.** The document's own id *is* the id. On read, you put it back with `Chat(id=snap.id, **snap.to_dict())`.
- **Ids are generated in Python** (`uuid4().hex`) rather than by Firestore, so you know the id before the write and can return the model straight away.
- **Recipes are stored twice for now:** inside the assistant message (`RecipeContent.recipe`) and at `users/{uid}/recipes/{id}`. This keeps `GET /chats/{id}` a single query. The catch is that when Slice 3 adds "save" and "thumbs up", only the recipe document is updated, so the copy inside the message goes out of date. At that point, change the message to store just `recipe_id` and have `GET /chats/{id}` look the recipes up. It's fine to change it then, because there's no pilot data yet.
- `list_messages` has no limit. That's fine for the skeleton. Add `recent_messages(n)` (`order_by(..., direction=firestore.Query.DESCENDING).limit(n)`, then reverse) when you build tweaks.

**Check:** temporarily change `try_firestore.py` to use `ChatRepo`: create a chat, add a `TextContent` message, list it, and see both in the console.

### B3. Create the client and repo once at startup
In `main.py`, give `Main` the repo, and build both in `lifespan`:

```python
from google.cloud import firestore
from backend.app.db import ChatRepo

class Main:
    def __init__(self, repo: ChatRepo | None = None, sessions: BaseSessionService | None = None):
        self.repo = repo          # None is fine for scripts that only call run_agent()
        ...

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs once at server start. One Firestore client for the whole server: it keeps
    # a pool of connections open, so creating one per request would be slow.
    client = firestore.AsyncClient()
    app.state.repo = ChatRepo(client)
    app.state.main = Main(repo=app.state.repo)
    yield
    # Runs once at shutdown.
    await app.state.main.close()
    client.close()
```

---

## Part C: the simple routes (`POST /chats`, `GET /chats/{id}`)

### C1. `backend/app/deps.py`: dependencies
Why a new file: routers can't import from `main.py` (circular import, see the docstring at the top of `main.py`). Dependencies reach the shared objects through `request.app.state` instead. `TYPE_CHECKING` imports `Main` **only for your editor's type hints**, never at runtime, so there's no cycle. (Checked: FastAPI 0.165 accepts this.)

```python
"""Shared FastAPI dependencies. A route asks for one by type: `main: MainDep`."""
from typing import TYPE_CHECKING, Annotated

from fastapi import Depends, HTTPException, Request

from backend.app.auth import CurrentUser
from backend.app.db import ChatRepo
from backend.app.models import Chat

if TYPE_CHECKING:  # editor-only import; at runtime this would be circular
    from backend.app.main import Main


def get_main(request: Request) -> "Main":
    return request.app.state.main

def get_repo(request: Request) -> ChatRepo:
    return request.app.state.repo

MainDep = Annotated["Main", Depends(get_main)]
RepoDep = Annotated[ChatRepo, Depends(get_repo)]


async def existing_chat(chat_id: str, uid: CurrentUser, repo: RepoDep) -> Chat:
    """404 unless users/{uid}/chats/{chat_id} exists. Because the path includes the
    uid, another user's chat id is also a 404 (we don't reveal that it exists)."""
    chat = await repo.get_chat(uid, chat_id)
    if chat is None:
        raise HTTPException(404, "not_found")
    return chat

ExistingChat = Annotated[Chat, Depends(existing_chat)]
```
Note that dependencies can depend on other dependencies: `existing_chat` asks for `chat_id` (from the path), `uid` (from auth) and `repo`. FastAPI works out the order.

### C2. Implement the routes in `routers/chats.py`
```python
from backend.app.deps import ExistingChat, MainDep, RepoDep

@router.post("", responses=errors(401))
async def create_chat(uid: CurrentUser, repo: RepoDep) -> Chat:
    """..."""
    return await repo.create_chat(uid)


@router.get("/{chat_id}", responses=errors(401, 404))
async def get_chat(chat: ExistingChat, uid: CurrentUser, repo: RepoDep) -> ChatDetail:
    """..."""
    return ChatDetail(chat=chat, messages=await repo.list_messages(uid, chat.id))
```
Two changes from the stubs: `def` becomes `async def` (because they `await`), and they take dependencies instead of raising 501. `get_chat` no longer needs `chat_id` as a parameter, because `ExistingChat` reads it from the path.

### C3. Check it in `/docs`
```
cd backend
uv run fastapi dev app/main.py
```
Open http://127.0.0.1:8000/docs. This page is generated from your routes and models.
1. `POST /chats` → "Try it out" → "Execute". You get a `Chat` with an `id`. Copy it.
2. `GET /chats/{chat_id}` with that id → `{"chat": ..., "messages": []}`.
3. `GET /chats/nope` → 404.
4. Look in the Firestore console: the chat is there.

`fastapi dev` reloads whenever you save a file, so leave it running.

---

## Part D: sending a message (the main event)

### D1. What SSE looks like on the wire
`POST /chats/{id}/messages` doesn't return one JSON body. It keeps the HTTP response open and writes one line per event as things happen. Checked in this repo's FastAPI version:
```
data: {"type":"message","message":{...the saved user message...}}

data: {"type":"message","message":{...the assistant's reply...}}

data: {"type":"done","latency_ms":31800,"usage_remaining":30}

```
In the route, you just `yield` Pydantic models. FastAPI turns each one into a `data:` line. This is why the stream is an **async generator**: each `yield` sends one event to the browser immediately.

The rule from 2026-11-21 still applies: once the first byte is sent, the status code is fixed at 200. So "chat not found" must be a **dependency** (`ExistingChat`, which runs before the stream opens), and failures during generation are sent as an `ErrorEvent` inside the stream.

### D2. `Main.handle_message()` in `main.py`
This is the orchestration, as an async generator that yields `StreamEvent`s. It takes plain Python values and knows nothing about HTTP.

```python
from collections.abc import AsyncIterator
from backend.app.agents.food_agent.agent import RecipeReply
from backend.app.models import (AllergenCheck, Chat, ChatMessage, DoneEvent, ErrorEvent,
    GenerationMetadata, MessageContent, MessageEvent, RecipeContent, SendMessageRequest,
    StoredRecipe, StreamEvent, TextContent)

DEV_PROFILE = "Allergies: peanuts. Diet: vegetarian. Skill: beginner. Household: 2."  # until profile_context.py (part D)
PIPELINE_VERSION = "food_agent_v0"
DAILY_LIMIT = 30  # real counter in Slice 5

    # --- inside class Main ---
    async def handle_message(self, uid: str, chat: Chat, body: SendMessageRequest
                             ) -> AsyncIterator[StreamEvent]:
        started = time.monotonic()

        # 1. Save the user's message first, so it isn't lost if the agent fails.
        user_msg = await self.repo.add_message(uid, chat.id, "user", TextContent(text=body.text))
        yield MessageEvent(message=user_msg)

        # 2. Run the agent. The servings / max-time controls become part of the text for now.
        prompt = body.text
        if body.servings:
            prompt += f"\n(Serves {body.servings}.)"
        if body.max_minutes:
            prompt += f"\n(Max {body.max_minutes} minutes total.)"
        try:
            outputs = await self.run_agent(uid, prompt, DEV_PROFILE)
            reply, trace = outputs["reply"], outputs["trace"]
        except Exception:
            logger.exception("agent failed")  # the trace was already recorded inside run_agent
            yield ErrorEvent(code="generation_failed", message="Something went wrong. Please try again.")
            return
        if reply is None:
            yield ErrorEvent(code="generation_failed", message="No reply was produced.")
            return

        # 3. Turn the agent's reply into what the API stores and shows.
        content = self.to_message_content(reply, chat.id, prompt, trace)
        # TODO part D (safety): if it's a RecipeContent, run the allergen check here.

        # 4. Save it, then send it.
        is_recipe = isinstance(content, RecipeContent)
        if is_recipe:
            await self.repo.save_recipe(uid, content.recipe)
        assistant_msg = await self.repo.add_message(uid, chat.id, "assistant", content)
        await self.repo.touch_chat(
            uid, chat.id,
            title=body.text[:60] if chat.title == "New session" else None,  # first message names the chat
            new_recipe=is_recipe,
        )
        yield MessageEvent(message=assistant_msg)
        yield DoneEvent(latency_ms=int((time.monotonic() - started) * 1000),
                        usage_remaining=DAILY_LIMIT)

    def to_message_content(self, reply: AgentReply, chat_id: str, prompt: str,
                           trace: AgentTrace) -> MessageContent:
        """AgentReply (only what the LLM decided) → MessageContent (what the API shows).
        This is where the system adds what the LLM must not make up."""
        c = reply.content
        if isinstance(c, TextContent):
            return c
        stored = StoredRecipe(
            id=uuid.uuid4().hex,
            chat_id=chat_id,
            recipe=c.recipe,  # TODO A3(a): replace recipe.sources with URLs from grounding chunks
            # PLACEHOLDER until safety/allergens.py exists (part D). Not a real check.
            allergen_check=AllergenCheck(passed=True, checked_allergens=[]),
            generation=GenerationMetadata(
                prompt=prompt, model=trace.model, pipeline_version=PIPELINE_VERSION,
                latency_ms=trace.latency_ms, input_tokens=trace.input_tokens,
                output_tokens=trace.output_tokens, search_queries=trace.search_queries,
            ),
            created_at=datetime.now(UTC),
        )
        return RecipeContent(recipe=stored)
```

Why it's built this way:
- **Save, then yield.** The client only sees messages that are already in Firestore. If the user refreshes mid-stream, `GET /chats/{id}` shows the same thing.
- **The user message is saved before the agent runs**, so a crash doesn't lose what they typed.
- **The error message for the user is generic.** The details go to the logs and the trace, never to the client (they could contain internals).
- `handle_message` takes a `Chat`, not a `chat_id`, because the dependency already loaded it, so we reuse it for the title check.

### D3. The route becomes very small
In `routers/chats.py`:
```python
@router.post(
    "/{chat_id}/messages",
    response_class=EventSourceResponse,
    responses=errors(401, 404, 429),
)
async def send_message(
    chat: ExistingChat, body: SendMessageRequest, uid: CurrentUser, main: MainDep
) -> AsyncIterable[StreamEvent]:
    """..."""
    async for event in main.handle_message(uid, chat, body):
        yield event
```
Remove `dependencies=[Depends(not_implemented)]`. `ExistingChat` takes its place as the check that runs before the stream opens.

### D4. Check it with curl
With `fastapi dev` running, and a chat id from `POST /chats`:

**Git Bash:**
```bash
curl -N -X POST http://127.0.0.1:8000/chats/<CHAT_ID>/messages \
  -H "Content-Type: application/json" \
  -d '{"text": "quick vegetarian dinner for 2 under 30 minutes"}'
```
**PowerShell:** the bash command above won't work as written. Use this one-liner:
```powershell
curl.exe -N -i -X POST http://127.0.0.1:8000/chats/<CHAT_ID>/messages -H "Content-Type: application/json" -d '{\"text\": \"quick vegetarian dinner for 2 under 30 minutes\"}'
```
Three differences: `curl.exe`, not `curl` (in Windows PowerShell 5.1, `curl` is an alias for `Invoke-WebRequest`, which waits for the whole response and has different flags); one line, because `\` line continuation is bash-only; and `\"` inside the JSON, because PowerShell 5.1 strips plain `"` when passing arguments to a program, which would send broken JSON (a 422). `-i` also prints the status line. If it fails, see "When a request fails" in [learning/fastapi-request-flow.md](../learning/fastapi-request-flow.md).

`-N` turns off curl's buffering, so you see the user message straight away and the reply about 30 s later. That gap is the progress UX problem Slice 1's status chips solve. Then:
- `GET /chats/<CHAT_ID>` in `/docs` → both messages, and the chat now has a title.
- Firestore console → `users/dev-user/recipes/<id>` exists.
- `POST /chats/nope/messages` → a real 404, not a 200.

`/docs` can call the streaming route too, but it only shows the body once the stream ends.

---

## Part E: tests (no Firestore, no Gemini)

### E1. Fix the tests that now fail
[backend/tests/test_api.py](../../backend/tests/test_api.py) `test_stub_stream_returns_501` expects 501 from `POST /chats/c1/messages`. It will now fail or hit Firestore. Delete it. (`test_stub_returns_501` uses `/me`, which is still a stub, so it stays.)

### E2. Swap in fakes with `dependency_overrides`
This is FastAPI's built-in way to swap a dependency in tests: "whenever a route asks for `get_repo`, call this instead."

```python
# tests/unit/test_chats_api.py
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.deps import get_main, get_repo

class FakeRepo:  # same method names as ChatRepo, stores data in dicts
    def __init__(self): self.chats, self.messages, self.recipes = {}, {}, {}
    ...

class FakeMain:  # handle_message yields fixed events; no Gemini
    ...

def test_create_then_get_chat():
    repo = FakeRepo()
    app.dependency_overrides[get_repo] = lambda: repo
    with TestClient(app) as client:   # NB: `with` runs lifespan, which creates a real
        ...                            # Firestore client: see below
    app.dependency_overrides.clear()
```
One snag: `TestClient(app)` used as a context manager runs `lifespan`, which would create a real `Main` (building the agent) and a Firestore client. Either use `TestClient(app)` **without** `with` (lifespan doesn't run, and the overrides supply everything), or make `lifespan` read a setting. The first option is simpler.

This is also the right place for `MOCK_LLM` later: a `Main` whose `run_agent` returns a fixed recipe.

---

## Part F: real sign-in (Firebase Auth), when you get to Step 2 part B5

Only after Parts A–E work. Until then, `"dev-user"` keeps everything testable.

**F1. Console (one-off, about 10 min).**
1. https://console.firebase.google.com → "Add project" → **choose your existing GCP project** (don't create a new one). This attaches Firebase to it. Skip Google Analytics.
2. Build → Authentication → Get started → Sign-in method → **Google** → Enable.
3. Project settings → "Your apps" → Add app → Web (`</>`). This gives you the **public** web config (`apiKey`, `authDomain`, …). It goes in the frontend, and it isn't secret: it only identifies the project. What protects your data is the backend checking tokens.
4. Authentication → Settings → Authorized domains: `localhost` is there already. Add the App Hosting domain later.

**F2. `auth.py`: verify the token.**
```python
import firebase_admin
from firebase_admin import auth as fb_auth
from fastapi import Depends, Header, HTTPException

firebase_admin.initialize_app()  # uses ADC + GOOGLE_CLOUD_PROJECT; once per process

def current_user(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "unauthenticated")
    try:
        return fb_auth.verify_id_token(authorization.removeprefix("Bearer "))["uid"]
    except Exception:
        raise HTTPException(401, "unauthenticated")
```
`verify_id_token` checks the token's signature against Google's public keys, its expiry (tokens last 1 hour, and the frontend SDK refreshes them) and that it was issued for **your** project. It's a normal function call, and after the first call it doesn't need the network (the keys are cached). **VERIFY against the current firebase-admin docs when you get here.**

**F3. Testing without a frontend:** keep a `DEV_AUTH=true` setting (in `config.py`) that makes `current_user` return `"dev-user"`, local only, never on Cloud Run. Tests can override `current_user` with `dependency_overrides`, the same as the repo.

---

## Checklist

- [x] A1 `run_agent` returns a dict (documented)
- [x] A2 `.env` path anchored to the file
- [x] B1 Firestore tried by hand; seen in the console
- [x] B2 `ChatRepo` (in `app/databases/firebase.py`)
- [x] B3 Firestore client + repo created in `lifespan`, repo passed to `Main`
- [x] C1 `app/deps.py`
- [x] C2 `POST /chats`, `GET /chats/{id}` implemented
- [x] C3 checked in `/docs` and the Firestore console
- [x] D2 `Main.handle_message` + `to_message_content`
- [x] D3 `send_message` streams
- [x] D4 checked with `curl -N`
- [ ] E1/E2 tests pass with fakes (`cd backend; uv run pytest`): **deferred**, to be done in bulk later
- [x] Update `docs/progress.md`
- [x] F: Firebase console + real `auth.py` (2026-12-05/06; local Google sign-in works)
- [x] CORS (2026-12-05). `ErrorResponse` exception handlers: still to do, not needed for Step 2
- [ ] Next: deploy, in [step2c-deploy.md](step2c-deploy.md)
