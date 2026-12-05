# How a request flows through the backend

A personal reference: what actually happens, in what order, when the backend starts, when you click "Execute" in `/docs`, and when someone sends a chat message. It's written against this repo's code (Step 2, Parts C–D of [the wiring guide](../guides/step2-api-wiring.md)). Function names are given instead of line numbers so it stays correct as files change.

---

## 1. Two programs, not one

In Streamlit, `streamlit run app.py` runs your script and the script draws the page. FastAPI splits that into two programs:

| Program | What it does |
|---|---|
| **Your code**, [backend/app/main.py](../../backend/app/main.py) | Only **defines** an application object, `app = FastAPI(...)`: which URLs exist and which function handles each one. It never listens to the network itself. |
| **uvicorn**, the web server | Listens on a port (`127.0.0.1:8000`), turns incoming HTTP bytes into Python objects, and passes each request to `app`. |

`uv run fastapi dev app/main.py` means: import `app/main.py`, find the variable called `app`, and run it in uvicorn. `dev` adds **auto-reload**, which restarts the server whenever you save a file. (On Cloud Run, the same app runs without reload.)

## 2. Startup, in order

```
1. Python imports main.py from top to bottom
   ├─ load_dotenv(...)                      .env values into os.environ (local only)
   ├─ from backend.app.routers import chats this RUNS chats.py: each @router.post/@router.get
   │                                        decorator registers its function on chats.router
   ├─ class Main / def lifespan             defined, not run yet
   ├─ app = FastAPI(..., lifespan=lifespan) the app object exists
   └─ for module in (...): app.include_router(module.router)
                                            routes copied onto the app, with each router's
                                            prefix put in front ("/chats" + "" = POST /chats)
2. uvicorn runs lifespan() up to its `yield`
   ├─ firestore.AsyncClient()               one database client for the whole server
   ├─ app.state.repo = ChatRepo(client)
   └─ app.state.main = Main(repo=...)       builds the ADK Runner once
3. "Application startup complete": it waits for requests
4. Ctrl+C → the code after `yield` runs (close the Runner and the client)
```

**Gotcha: type hints are evaluated at import.** On Python 3.13, the hints in a `def` line are evaluated when the `def` runs, which for a method is when its class is built, which happens on import. So a missing import used only in a hint (e.g. `chat: Chat` without importing `Chat`) crashes `fastapi dev` and `pytest` straight away with `NameError`. A missing name in a function **body** only fails when that line runs.

`lifespan` is the FastAPI version of `@st.cache_resource`: expensive objects are built once and reused by every request through `app.state`.

## 3. `/docs` and `/openapi.json`

FastAPI reads every registered route and writes a JSON description of the API to **`/openapi.json`**. **`/docs`** is Swagger UI, a ready-made web page that renders that JSON as a clickable form. You didn't write either page; both are generated from your code:

| In your code | On `/docs` |
|---|---|
| `APIRouter(tags=["chats"])` | the "chats" section |
| `@router.get("/{chat_id}")` + `prefix="/chats"` | `GET /chats/{chat_id}` |
| the docstring | the route's description |
| `-> ChatDetail` | the 200 response shape |
| `responses=errors(401, 404)` | the documented error codes |
| Pydantic models | "Schemas" at the bottom |

**"Try it out" → "Execute" sends a real HTTP request** from your browser to your server. Your code runs and **writes to the real Firestore**. Swagger shows the equivalent curl command, the status code and the response body. Later, `openapi-typescript` turns the same `/openapi.json` into the frontend's TypeScript types.

## 4. How FastAPI fills a route's parameters

At startup, FastAPI reads each route function's **signature** and decides where every parameter comes from. Per request, it computes them all **before** calling the function:

| The parameter looks like… | FastAPI fills it from… | Example |
|---|---|---|
| a name matching `{...}` in the path | the URL | `chat_id: str` ← `/chats/abc123` |
| a Pydantic model | the **JSON body**, validated with `Model.model_validate`. Invalid input gets a **422**, and your function never runs | `body: SendMessageRequest` |
| `Annotated[T, Depends(fn)]` | **calls `fn`** and passes in its result. If `fn` raises (e.g. 404), the request stops | `uid: CurrentUser`, `repo: RepoDep` |
| `Request` | the request object itself (headers, `request.app.state`, …) | in `deps.get_repo` |

Rules worth remembering:
- **The type decides the source, not the name.** `body` could be called anything.
- **Dependencies can have dependencies.** FastAPI resolves the whole tree. Parameters of nested dependencies show up on `/docs` too, which is why `GET /chats/{chat_id}` has a `chat_id` box even though `get_chat` itself has no `chat_id` parameter: `ExistingChat` asks for it.
- **Each dependency runs once per request.** `uid` is computed once and shared by everything that asks for it.
- **The uid comes only from auth**, never from the URL or body. Client input can be faked; a verified token can't (HANDOFF §9).

Routers reach shared objects through `request.app.state` (in [backend/app/deps.py](../../backend/app/deps.py)), not by importing `main.py`. `main.py` imports the routers, so a router importing `main.py` would be circular.

## 5. Where `chat_id` comes from (it is not the uid)

| | `uid` | `chat_id` |
|---|---|---|
| Identifies | **who** is calling (one per person) | **which chat** (a person has many) |
| Made by | Firebase Auth (`"dev-user"` for now) | `uuid.uuid4().hex` in `ChatRepo.create_chat` |
| Reaches the server via | the auth token (`CurrentUser`) | the URL |

`@router.post("/{chat_id}/messages")` registers a **pattern**, not a path that gets created: FastAPI matches `/chats/<anything>/messages` and puts `<anything>` in `chat_id` (a regex with a named group). It doesn't know which ids exist, so `existing_chat` checks Firestore and returns a 404 for unknown ids. Routers only **listen**; the **client** builds the URL:

```
1. POST /chats                     → server makes chat_id, writes users/dev-user/chats/<id>,
                                     responds {"id": "<id>", ...}
2. client keeps the id             → Swagger: you copy it. Frontend: navigates to its page /chats/<id>
3. POST /chats/<id>/messages       → the client pastes the id into the URL
                                     (frontend: fetch(`${API_URL}/chats/${chatId}/messages`, ...))
```

**URL path vs Firestore path.** The URL (`/chats/<id>/messages`) has **no uid**. The Firestore path (`users/<uid>/chats/<id>`) does. The server combines them: `chat_id` from the URL plus `uid` from the verified token. Keeping the uid out of the URL means nobody can request another user's data by editing it.

## 6. Worked example: `POST /chats/abc123/messages`

The client (Swagger or curl today, the Next.js frontend later) sends:
```
POST /chats/abc123/messages
Content-Type: application/json
{"text": "quick vegetarian dinner", "servings": 2}
```

The route in [routers/chats.py](../../backend/app/routers/chats.py):
```python
async def send_message(chat: ExistingChat, body: SendMessageRequest, uid: CurrentUser, main: MainDep):
    async for event in main.handle_message(uid, chat, body):
        yield event
```

How each argument gets its value:
```
URL "/chats/abc123/messages" ─chat_id─┐
auth.current_user() ─uid──────────────┼─▶ existing_chat() ─Firestore read─▶ chat ─┐
app.state.repo ─repo──────────────────┘   (users/dev-user/chats/abc123,           │
                                           or 404 → stop)                         │
auth.current_user() (cached) ───────────────────────────────────────────▶ uid ────┤
JSON body ─validate (or 422 → stop)─────────────────────────────────────▶ body ───┼─▶ send_message
app.state.main ─────────────────────────────────────────────────────────▶ main ───┘
```
- **`uid`**: `CurrentUser = Annotated[str, Depends(current_user)]` in [auth.py](../../backend/app/auth.py). It returns `"dev-user"` until Part F verifies real Firebase tokens.
- **`chat`**: `existing_chat` in `deps.py` loads the `Chat` from Firestore. The path includes the uid, so you can only ever load **your own** chats.
- **`body`**: a validated `SendMessageRequest` (`text`, `mode`, `servings`, `max_minutes`).
- **`main`**: the `Main` **instance** built in `lifespan`. Not the `main.py` module, despite the name.

The handover `main.handle_message(uid, chat, body)` is an **ordinary method call**. That line is the boundary between layers:

| Layer | Knows about |
|---|---|
| `routers/chats.py` | HTTP: paths, status codes, the stream. No Firestore, no ADK. |
| `deps.py` | Getting shared objects; "does this chat exist?" → 404 |
| `Main.handle_message` (`main.py`) | Orchestration: save → run the agent → convert the reply → save → yield events. Knows **nothing about HTTP**, so scripts, evals and tests can call it directly. |
| `ChatRepo` (`databases/firebase.py`) | Firestore paths and reads/writes, in terms of Pydantic models |
| `agents/food_agent` | The LLM part |

## 7. Inside `handle_message`

1. **Save the user's message**, then `yield MessageEvent`. Saving first means nothing is lost if the agent fails.
2. **Build the prompt** from `body.text`, plus `body.servings` / `body.max_minutes` as extra lines.
3. **Run the agent:** `outputs = await self.run_agent(uid, prompt, DEV_PROFILE)`, then `outputs["reply"]` and `outputs["trace"]`. `run_agent` creates a one-request ADK session (profile in its state), loops over `runner.run_async(...)` while the agent calls the model, loads skills and searches, then reads the structured answer from `state["reply"]` and returns a dict `{"reply", "session", "trace"}`.
4. **Convert** the `AgentReply` (only what the LLM decided) into `MessageContent` (what the API stores and shows): `to_message_content` adds ids, the chat id, generation metadata and (later) the allergen check result, which the LLM must never make up.
5. **Save, then yield:** recipe document (if it's a recipe), assistant message, `touch_chat` (title + `updated_at` + recipe count), then `yield MessageEvent`, then `yield DoneEvent`. The client only ever sees what's already in Firestore, so a page refresh shows the same thing.
6. **Errors** are logged in full on the server; the client gets a generic `ErrorEvent`, never internal details.

## 8. Streaming (SSE): why everything is a generator

A function containing `yield` is a **generator**: calling it runs nothing, it returns an object that runs **one step at a time** each time someone asks for the next value. (In LangGraph terms: `async for chunk in graph.astream(...)`.) There's a chain of them:

```
EventSourceResponse (FastAPI)  pulls from  send_message  pulls from  handle_message
  └─ writes each yielded model to the open HTTP connection as:   data: {...json...}\n\n
```

Every `yield` pauses `handle_message`, and that event reaches the browser **immediately** while the connection stays open:

```
t=0s     request arrives → dependencies run (404 / 422 stop it here)
         status 200 is sent and the connection stays open
t≈0.1s   user message saved → MessageEvent                → browser shows it
         run_agent(...) ··· silent, ~30 s ···
t≈31s    recipe + assistant message saved → MessageEvent  → browser shows the recipe
         DoneEvent → generator ends → FastAPI closes the connection
```

What follows from this:
- **Once streaming starts, the status is stuck at 200.** So a real 404 / 429 must come from a **dependency** (it runs before the stream opens), and failures during generation are sent as an `ErrorEvent` inside the stream.
- The silent ~30 s is why Slice 1 adds **status events** ("Searching…", "Writing recipe…"), mapped from ADK's events inside `run_agent`'s loop.

## 9. Why routes return Pydantic models

FastAPI can return dicts, lists, strings or custom `Response` objects (`/healthz` returns a dict). Declaring `-> Model` gets you:
1. **Validation** of what you send out.
2. **Filtering**: only declared fields are sent, so internal fields can't leak (a whitelist).
3. **Serialisation**: datetimes become ISO strings, nested models become JSON.
4. **Docs and types**: the shape appears on `/docs` and in the generated TypeScript.

On the way **in**, a model parameter is what makes FastAPI parse and validate the body, with an automatic 422.

The models were written first (Step 0) because of **contract-first design**, not because FastAPI requires them. They're the agreement between frontend and backend. Every mockup field was mapped to a model field. The same models are also the Gemini output schema, the Firestore document shapes, the allergen check's input and the source of the TS types. It's like defining a LangGraph `State` before writing any nodes.

## 10. Debugging toolkit

| Tool | Use it for |
|---|---|
| **The `fastapi dev` terminal** | One line per request (`"POST /chats HTTP/1.1" 200`). On a **500**, the full traceback is here, not in the browser. Look here first. |
| `print(...)` in a route | Quickest probe; prints to that terminal. (`logger.info` may not show: Python only prints WARNING+ until logging is configured.) |
| **`/docs`** | Send requests by hand; see status codes and bodies. Try bad input to see a 422. |
| **`curl.exe -N ...`** | Watch a stream arrive event by event (`-N` = no buffering; in PowerShell type `curl.exe`, not `curl`). |
| **VS Code debugger** | Breakpoints with every variable visible. Auto-reload runs your code in a child process, so debug with uvicorn directly: `.vscode/launch.json` with `"module": "uvicorn"`, `"args": ["backend.app.main:app", "--port", "8000"]`, `"cwd": "${workspaceFolder}"`. Stop `fastapi dev` first (same port). |
| **Firestore console** | See what was actually saved. Delete test documents now and then. |
| **`TestClient` + `dependency_overrides`** (Part E) | Automated tests with fake repos and agents: no server, no Firestore, no Gemini. |

### When a request fails: work out where it failed
Add `-i` to curl to see the status line. Then:

| What you see | Where it failed | Look at |
|---|---|---|
| A PowerShell error (`parameter name 'N'`…) | Your shell; the request never left your machine | The command (below) |
| 404 `{"detail":"not_found"}` | `existing_chat`: no such chat (e.g. `<CHAT_ID>` left in literally) | Use a real id from `POST /chats` |
| 422 `{"detail":[{"loc":["body",...]...}]}` | Body validation, before your code runs | The message names the field; in PowerShell, usually mangled quotes |
| 500 `Internal Server Error` | Your code crashed **before** the stream opened | Server terminal traceback |
| 200 then `data: {"type":"error",...}` | Your code crashed **during** the stream; `handle_message` caught it | Server terminal (`logger.exception` prints the traceback) |

The client only ever gets a generic message, on purpose. The real error is in the server terminal.

**PowerShell vs the guide's bash curl command:** use `curl.exe` (plain `curl` is `Invoke-WebRequest`); put it on one line (`\` continuation is bash-only); escape inner quotes, because PowerShell 5.1 strips them when passing arguments to a native program:
```powershell
curl.exe -N -i -X POST http://127.0.0.1:8000/chats/<id>/messages -H "Content-Type: application/json" -d '{\"text\": \"quick vegetarian dinner\"}'
```
Or run the bash version unchanged in a Git Bash terminal.

**Cheap iterations:** every attempt that reaches `run_agent` costs a Gemini call and ~30 s. While debugging the plumbing, temporarily replace the agent call with a hard-coded `TextContent` reply (what `MOCK_LLM` will do properly in Slice 1).
