# Slice 5 guide: pilot-ready

**Goal (HANDOFF §11, Slice 5):** nobody can run up the Gemini bill, you find out when something breaks, every request leaves a record of what it cost, and the app looks finished on a phone. Then pilots can be invited.

Spec: HANDOFF §9 (limits, logs), §10a (monitoring minimum). Behaviour: [api-contract.md](../api-contract.md) (Errors, `/me`, `/messages`). Run `cd backend; uv run pytest` after each step. Library behaviour below was checked on 2026-12-20 against the installed FastAPI 0.165, ADK 2.15 and Firestore 2.34.

> ⚠️ **Finishing this slice doesn't make the app ready for pilots.** The allergen checker doesn't exist yet: [`to_message_content`](../../backend/app/main.py#L222) stores `AllergenCheck(passed=True)` on every recipe without checking anything. HANDOFF §2 says never cut the checker or the evals, and to move the pilot to January rather than rush. Step 7 lists what has to be true before you send an invite.

### Your to-do list
| Step | File → what you write | Done when |
|---|---|---|
| **0** Green baseline | `tests/test_api.py`: 4 stale tests | `uv run pytest` is all green |
| **1** JSON logs | new `logging_setup.py`; `main.py`; `trace.py` `summary()`; `agent.py` (1 line) | one `agent_run` line per message, with no user text in it |
| **2** Daily limit ✅ (code; real-server check pending) | new `config.py`; `UsageRepo` in `firebase.py`; `deps.py`; `errors.py` handlers; `chats.py`, `me.py`, `profile.py` | with the limit set to 2, the third message gets a 429 |
| **3** Runs + cost | `trace.py`, `config.py`, `EventRepo`, `main.py`, `export.py` | `users/{uid}/runs/{id}` appears, with `cost_usd` |
| **4** Deploy backend | nothing new | the checks in §4 pass in production |
| **5** Frontend | nothing: Claude writes it | the browser and phone checks in §5 |
| **6** Alerts | Google Cloud console | a test alert email arrives |
| **7** Pilot gate | a checklist, not code | every box ticked |

**Order.** Logging comes first because it helps you debug the rest. Claude can start step 5 as soon as you begin, because the API shapes already exist (`MeResponse.usage`, `DoneEvent.usage_remaining`, `ErrorResponse`).

**If the day runs short:** do 0, 1, 2 and 4, plus the budget in step 6. That covers cost and visibility. Step 3 has to be done before the first pilot, because requests made before it leave no record.

---

## 0. How it works
Seven features, in plain English. The code is in the numbered steps below.

Most of the slice hooks into one path, the one that runs when a user presses Send:
```
Send → [daily limit check] → agent runs → recipe saved → reply shown
                                  ↓
                     [log line]  +  [saved run with cost]
```

| Feature | Built in |
|---|---|
| 1. Daily limit | step 2 (counter on screen: step 5) |
| 2. Searchable logs | step 1 |
| 3. Saved runs with their cost | step 3 |
| 4. Consistent errors | step 2e |
| 5. Frontend polish | step 5 |
| 6. Alerts | step 6 |
| 7. Pilot gate | step 7 |

### Feature 1: daily limit
**Goal:** nobody can run up the Gemini bill.

**What the user sees:** "Recipes left today 27 / 30", dropping by one per message. After 30 messages, "You've used today's recipes. More tomorrow." instead of a spinner.

**How it works:**
1. Firestore holds one small counter document per user per day. The date is part of its name, so a new day starts a new counter and nothing needs resetting.
2. The frontend calls `POST /chats/{id}/messages`. FastAPI runs the route's dependencies first: [`existing_chat`](../../backend/app/deps.py#L67) gives a 404 for an unknown chat, then the new `use_generation` adds 1 to the counter.
3. If the user is already at the limit, `use_generation` raises a 429 ("too many requests") and nothing after it runs: no stream, no Gemini call.
4. Otherwise the route runs as today, and the final `done` event carries the real number left instead of the fixed 30.
5. On page load, `GET /me` reads the same counter for the starting number.

**Data passed along:** the dependency returns `UsageInfo(used, limit, resets_at)`, the route passes `limit - used` to `handle_message`, and that ends up in `DoneEvent`.

**Worth knowing:**
- *Why a dependency and not a line in `handle_message`.* Once the stream has started, the `200` status has already been sent. Only code that runs before the stream can answer 429.
- *Why count before calling Gemini.* If you counted afterwards, someone could send 50 messages at once and all 50 would start before the first one was counted.
- *Why a transaction.* Two requests at the same moment could both read 29 and both write 30. In a transaction, Firestore notices that the document changed after you read it and reruns your function. Think of a database-backed `with lock:`.
- *What counts.* Every message, including text replies and failed ones (already decided).

### Feature 2: searchable logs
**Goal:** when something goes wrong, you can find out what.

**How it works:**
- The code already logs a summary of each agent run, but nobody has configured Python logging, so only warnings and above get through and the summary is dropped in production.
- A small setup file turns logging on. Locally, a log line is text for a person to read. On Cloud Run, each line is one JSON object, and Cloud Logging makes **every key a searchable field**, so you can ask for "all requests slower than 60 seconds".
- `severity` is a special key that sets the log level. The error alert (feature 6) relies on it.
- Each request gets one id, which appears on its log lines, so you can match a failure with its run.
- What the user typed stays out of the logs: only numbers, ids, tool names and error types go in.
- If a phone locks mid-recipe, the run is logged as "disconnected" instead of looking like a success.

### Feature 3: saved runs with their cost
**Goal:** know what each request cost, and have the data to analyse later.

**How it works:**
- [`build_trace`](../../backend/app/main.py#L331) already collects tokens, tools and latency for each request, but the full record is thrown away afterwards.
- Step 3 adds the chat id and a cost (tokens × a price table), then saves the record to `users/{uid}/runs/{request_id}`. If saving fails, the user still gets their recipe.
- The cost is a minimum, because ADK hides the search sub-agent's tokens.
- Runs contain user text, so they are included in the data download, and deleted by "Clear history" and "Delete profile".
- When a user tweaks a recipe, a `regenerate` event is logged against the **old** recipe: a hint that it wasn't quite right.

**How it differs from feature 2:** a log line is a short summary without user content, for spotting problems. A saved run is the full record, for analysis.

### Feature 4: consistent errors
**Goal:** the frontend can tell "limit reached" from "not found" from "broken".

**How it works:** a set of handlers, acting like one `try/except` around every route, turns HTTP and validation errors into the same shape: a code, a message and, for the limit, how long to wait. The frontend picks what to show from the code. Failures after the stream has started still arrive as an `ErrorEvent`, as today.

### Feature 5: frontend polish (Claude writes it)
**Goal:** it looks like a finished app on a phone.

**How it works:**
- **Counter and limit message:** shows the numbers from feature 1 and recognises the 429 from feature 4. Send is disabled at zero.
- **Error pages:** Next.js shows a special file when a page crashes or doesn't exist, so users get "Try again" instead of a blank screen.
- **Installable app:** a small manifest file gives the phone a name, icon and colours. "Add to Home Screen" then opens the app full-screen, without the address bar.

### Feature 6: alerts
**Goal:** you get an email instead of having to check.

**How it works:** both are set up in the Google Cloud console, with no code.
- **Budget alert:** emails you as spending reaches set percentages of a monthly amount. It **doesn't stop** spending; the daily limit is what holds the cost down.
- **Error alert:** watches the logs from feature 2 and emails you when an error appears.

### Feature 7: pilot gate
**Goal:** nobody is invited until it's safe.

**How it works:** a checklist, not code in this slice. The biggest item is the allergen checker: today every recipe is marked as passed without being checked. The real one compares the ingredients with the user's allergies, regenerates once on a match, then refuses. The gate also needs the evals, locked-down Firestore rules, a phone test and a test of "Delete profile".

### Function map: what you write and why
Every function below has a docstring in the code saying in plain English what it does, what goes in and what comes out. New functions raise `NotImplementedError` until you write them. Functions that already work have a "To implement", "To add" or "To change" note at the end of their docstring.

**Feature 1, daily limit. Goal: nobody can run up the Gemini bill.**
```
Send → use_generation → UsageRepo.use_one → _increment → Firestore
            ├─ limit reached → 429, Gemini is never called
            └─ message left  → send_message → handle_message → done event → counter on screen
Page load → get_me → UsageRepo.get → counter on screen
```
| Function | Step | What it does | How it fits |
|---|---|---|---|
| [`_increment`](../../backend/app/databases/firebase.py#L370) (written) | 2b | Adds 1, unless already at the limit | The actual enforcement, safe when two messages arrive at once |
| [`UsageRepo._today`](../../backend/app/databases/firebase.py#L421) (written) | 2b | Finds today's counter document | The date in its name is what makes the limit daily |
| [`_next_reset`](../../backend/app/databases/firebase.py#L396) (written) | 2b | Gives the next UTC midnight | The "more tomorrow" time |
| [`UsageRepo.use_one`](../../backend/app/databases/firebase.py#L450) (written) | 2b | Uses up one message | What the gate calls before Gemini runs |
| [`UsageRepo.get`](../../backend/app/databases/firebase.py#L434) (written) | 2b | Reads the count without changing it | The starting number on page load |
| [`UsageRepo.delete_all`](../../backend/app/databases/firebase.py#L467) (written) | 2b | Deletes a user's counters | "Delete profile" leaves nothing behind |
| [`use_generation`](../../backend/app/deps.py#L78) | 2c | Lets the message through, or answers 429 | The gate in front of `send_message` |
| [`send_message`](../../backend/app/routers/chats.py#L87) (change) | 2d | Asks for the gate, passes on the number left | Switches the limit on |
| [`handle_message`](../../backend/app/main.py#L116) (change) | 2d | Puts the number left in the `done` event | The counter drops after each reply |
| [`get_me`](../../backend/app/routers/me.py#L20) (change) | 2d | Returns the real usage | Replaces the fixed 0 / 30 |
| [`delete_profile`](../../backend/app/routers/profile.py#L140) (change) | 2d | Also deletes the counters | Privacy |

**Feature 4, consistent errors. Goal: the frontend can tell "limit reached" from "not found" from "broken".**
```
HTTPException raised anywhere → http_error       → {code, message, retry_after_seconds} → frontend picks the text
request body doesn't fit      → validation_error → same shape
```
| Function | Step | What it does | How it fits |
|---|---|---|---|
| [`http_error`](../../backend/app/errors.py#L43) | 2e | Turns any HTTP error into the agreed shape | How the 429 from feature 1 becomes readable |
| [`validation_error`](../../backend/app/errors.py#L65) | 2e | Same for an invalid request body | Never echoes what the user typed |
| [`install_error_handlers`](../../backend/app/errors.py#L82) | 2e | Registers both with FastAPI | Called from `main.py`; without it they never run |

**Feature 3, saved runs. Goal: know what each request cost, and keep the data for later analysis.**
```
handle_message → stream_agent → build_trace (+ cost_usd) → EventRepo.add_run → users/{uid}/runs
Request download → export_profile → EventRepo.list_runs
Clear history    → clear_activity → EventRepo.delete_all
```
| Function | Step | What it does | How it fits |
|---|---|---|---|
| [`handle_message`](../../backend/app/main.py#L116) (change) | 3a, 3d | Passes the chat id along; logs `regenerate` on a tweak | Groups runs per session; hints that a recipe wasn't right |
| [`stream_agent`](../../backend/app/main.py#L259) (change) | 3a, 3c | Saves the run when it ends | The one place that sees every run, failed ones too |
| [`build_trace`](../../backend/app/main.py#L331) (change) | 3a, 3b | Adds the chat id and cost to the record | Creates what gets saved |
| [`cost_usd`](../../backend/app/config.py#L13) | 3b | Turns tokens into dollars | The cost in both the saved run and the log line |
| [`EventRepo._runs`](../../backend/app/databases/firebase.py#L246) (written) | 3c | Finds a user's runs collection | Shared by the next three |
| [`EventRepo.add_run`](../../backend/app/databases/firebase.py#L254) (written) | 3c | Saves one run | The record itself |
| [`EventRepo.list_runs`](../../backend/app/databases/firebase.py#L268) (written) | 3c | Reads all of a user's runs | For the data download |
| [`EventRepo.delete_all`](../../backend/app/databases/firebase.py#L298) (written) | 3c | Also deletes runs | "Clear history" and "Delete profile" both use it |
| [`export_profile`](../../backend/app/routers/profile.py#L75) (change) | 3c | Includes runs in the download | Runs hold the user's own text |

Feature 2 (logs) is already written, feature 5 is Claude's, and features 6 and 7 have no functions.

---

## 1. JSON logs
> ✅ **Done 2026-12-20, written by Claude.** The code is the final version: [logging_setup.py](../../backend/app/logging_setup.py). Only the checks at the end of this step are left for you.

**a. `backend/app/logging_setup.py`** (new):
Two formats, chosen by whether `K_SERVICE` exists (Cloud Run sets it, your machine doesn't). On Cloud Run it also takes over uvicorn's own error log, so a crash in any route is one ERROR entry with its traceback, instead of loose text lines.

Call `setup_logging()` in `main.py`, just above `logger = logging.getLogger("food_app.agent")`.

`fields` is our own convention: `logger.info("agent_run", extra={"fields": {...}})`. Python copies whatever is in `extra` onto the log record, and the formatter reads it back.

**b. Take user content out of the summary** ([trace.py](../../backend/app/models/trace.py#L39)). `summary()` claims to be safe to log, but two of its fields aren't: `search_queries` ("nut free pad thai" says something about the user) and `error` (the text can quote the model's output). In `summary()`:
- also exclude `search_queries` and `error`;
- add `"searches"`: how many times `"google_search_agent"` appears in `tool_calls`;
- add `"error_type"`: the first word of `error`. `stream_agent` now stores errors as `"ErrorType: text"`, because `repr()` of a Pydantic error doesn't start with its type.

**c. Keep user content out of tracebacks** ([agent.py](../../backend/app/agents/food_agent/agent.py#L32)). When Gemini returns a malformed reply, Pydantic's error message quotes the bad input, and `logger.exception` would log it. Add this to `AgentReply` (import `ConfigDict`). It also covers the models nested inside it:
```python
    model_config = ConfigDict(hide_input_in_errors=True)
```

**d. One id for the whole request** ([main.py](../../backend/app/main.py#L116)). In `handle_message`, create `request_id = uuid.uuid4().hex` at the top and pass it to `stream_agent`, which already accepts it. Then use it in the failure log, so that line can be matched with its `agent_run` line:
```python
logger.exception("handle_message failed", extra={"fields": {"request_id": request_id, "chat_id": chat.id}})
```
Also log a `logger.error("no reply produced", …)` with the same fields where `reply is None`, which fails silently today.

**e. Notice dropped connections** ([`stream_agent`](../../backend/app/main.py#L259)). If a phone locks mid-generation, the connection drops and Python cancels the generator. `except Exception` doesn't catch that, so the run would be logged as a success. Add this above it:
```python
        except (asyncio.CancelledError, GeneratorExit):
            error = "disconnected"
            raise  # always re-raise: swallowing a cancellation leaves the task hanging
```
HANDOFF §6 says to switch to a `generations/{id}` document if pilots see generations that never finish. This line is how you'd find out.

**f. `record_trace`:** log with fields, and a level that matches the outcome:
```python
level = (logging.INFO if trace.error is None
         else logging.WARNING if trace.error == "disconnected" else logging.ERROR)
logger.log(level, "agent_run", extra={"fields": trace.summary()})
```

**Check:**
- Run locally and send a message: the terminal shows `INFO food_app.agent: agent_run {…}`, with no query text in it.
- Send another and close the browser tab while it's thinking: you get `WARNING … 'error_type': 'disconnected'`.
- See the production format: in PowerShell, `$env:K_SERVICE="local"`, then restart the server. Each line is now JSON. Afterwards run `Remove-Item Env:K_SERVICE`.

## 2. The daily limit

**a. [`config.py`](../../backend/app/config.py)** holds `DAILY_LIMIT`, because `deps.py` needs it and can't import `main.py` (circular import). Left to do: in `main.py`, replace the line `DAILY_LIMIT = 30` with `from backend.app.config import DAILY_LIMIT`.

**b. `UsageRepo`** in [firebase.py](../../backend/app/databases/firebase.py#L410). One document per user per day, `usage/{uid}_{yyyymmdd}`, holding `{uid, count}`. The UTC date is in the id, so the counter "resets" by moving to a new document; there's no midnight job. UTC matches UK time in winter, and the reset is at 1am in summer.

✅ **Written by Claude 2026-12-20** and checked against real Firestore. The `@firestore.async_transactional` decorator on `_increment` handles begin, commit and retry.

**c. The gate.** The wiring is done: `app.state.usage` in `lifespan`, and `get_usage` / `UsageDep` in `deps.py`. Write [`use_generation`](../../backend/app/deps.py#L78); this is one way to do it:
```python
async def use_generation(chat: ExistingChat, uid: CurrentUser, usage: UsageDep) -> UsageInfo:
    ...  # docstring
    info = await usage.use_one(uid)
    if info is None:
        resets_at = (await usage.get(uid)).resets_at
        seconds = int((resets_at - datetime.now(UTC)).total_seconds())
        raise HTTPException(429, "rate_limited", headers={"Retry-After": str(max(seconds, 1))})
    return info
```
`chat: ExistingChat` looks unused, but it makes the 404 check run **first**, so an unknown chat doesn't cost a message. FastAPI caches dependencies per request, so the chat is still read only once.

**d. The routes:**
- [`send_message`](../../backend/app/routers/chats.py#L87): add `usage: UseGeneration` and pass `usage_remaining=usage.limit - usage.used` to `handle_message`. That parameter already exists, with the default `DAILY_LIMIT` so the tests still run; use it in `DoneEvent`.
- [`get_me`](../../backend/app/routers/me.py#L20): `usage=await usage.get(uid)`.
- [`delete_profile`](../../backend/app/routers/profile.py#L140): `await usage.delete_all(uid)` **before** `delete_auth_user`.

**e. Errors in the agreed shape.** The contract promises `{code, message, retry_after_seconds}`, but FastAPI sends `{"detail": …}`. The frontend needs the real shape to recognise a 429, so write the three functions at the end of [errors.py](../../backend/app/errors.py#L43), then call `install_error_handlers(app)` in `main.py`:
- **`http_error`** handles `StarletteHTTPException` (from `starlette.exceptions`; the parent class, so it also catches unknown URLs): look up `code` by status (401, 404, 429, anything else → `"error"`), take `message` from `exc.detail`, and `retry_after_seconds` from the `Retry-After` header if there is one. Return a `JSONResponse` with the same status, passing `headers=exc.headers` on.
- **`validation_error`** handles `RequestValidationError` → 422 `validation_error`. Don't return `exc.errors()` as it is: it contains what the user typed.

An exception handler works like `except SomeError:` around every route: FastAPI looks up the handler by exception type and sends what it returns.

**One known gap:** an invalid body (empty, or over 1000 characters) still uses up one message, because FastAPI runs dependencies before it reports body errors. The frontend will prevent both cases, so it isn't worth extra code.

**Check** (local server, `DEV_AUTH=true`):
- In PowerShell: `$env:DAILY_LIMIT="2"`, then start the server. Send two messages from `/docs`. The last event of each shows `usage_remaining` 1, then 0.
- The third gives 429 with `{"code":"rate_limited", …,"retry_after_seconds":…}`, immediately, with no `agent_run` line in the terminal.
- Firestore console: `usage/dev-user_<date>` has `count: 2`. Change it to 0 there and you can send again.
- `GET /me` shows the same numbers. An unknown chat id gives 404 and the count doesn't move.
- Afterwards: `Remove-Item Env:DAILY_LIMIT`.

## 3. A record of every request, with its cost

This is the "groundwork" list from [monitoring-plan.md](monitoring-plan.md). It only **saves** the data. Which metrics to report is still open, and you can decide that later from what's stored.

**a. `AgentTrace`** ([trace.py](../../backend/app/models/trace.py)): add `chat_id: str | None = None` and `cost_usd: float | None = None`. Pass `chat_id` from `handle_message` through `stream_agent` into `build_trace`, with a default of `None` everywhere. The `fake_stream` functions in `test_main.py` and `test_feedback_flow.py` need a `chat_id=None` parameter too.

**b. Prices** ([`cost_usd`](../../backend/app/config.py#L13); the `PRICES` table is already there). Global endpoint, from [Google's pricing page](https://cloud.google.com/vertex-ai/generative-ai/pricing?hl=en) on 2026-12-20:
```python
# USD per 1M tokens: (input, output). Thinking tokens are billed as output.
PRICES = {"gemini-3.5-flash": (1.50, 9.00)}


def cost_usd(model: str, input_tokens: int, output_tokens: int, thinking_tokens: int) -> float | None:
    if model not in PRICES:
        return None  # unknown is not the same as free
    price_in, price_out = PRICES[model]
    return (input_tokens * price_in + (output_tokens + thinking_tokens) * price_out) / 1_000_000
```
Example: 10,000 tokens in and 3,000 out (including thinking) = $0.015 + $0.027 = **about 4 cents**. Call it at the end of `build_trace`.

**Treat this number as a minimum.** Search runs in a separate sub-agent inside ADK, and ADK throws that sub-agent's token counts away. Search also has its own charge: 5,000 queries a month free, then $14 per 1,000. The billing page is the real total; `cost_usd` is for comparing requests with each other.

**c. Save it.** ✅ `_runs`, `add_run` and `list_runs` are written, on [`EventRepo`](../../backend/app/databases/firebase.py#L202), because runs follow the same rules as events: append-only, and wiped by "Clear history". Left for you: `DataExport` and the call in `stream_agent`.
- `delete_all` (written): one more `recursive_delete`, for `_runs(uid)`. "Clear history" and "Delete profile" both call it, so both are covered.
- `DataExport`: add `runs: list[AgentTrace] = []` and fill it in `export_profile`.

Then call it in `stream_agent`'s `finally`, after `record_trace`:
```python
            if self.events and error != "disconnected":
                try:
                    await self.events.add_run(trace)
                except Exception:  # monitoring must never break the user's recipe
                    logger.exception("saving run failed", extra={"fields": {"request_id": request_id}})
```
Why skip disconnected runs: once a request is cancelled, every further `await` on the network is cancelled too, so the save can't finish. The log line needs no `await`, so it still gets through. Firestore also limits a document to 1 MiB; a run over that ends up in this `except` and is logged.

**d. The `regenerate` event.** It means "the user asked to change this recipe", the closest thing you have to "not quite right". In `handle_message`, where `parent_recipe_id` is set, fetch that parent with `repo.get_recipe`. If both it and `self.events` exist, log `new_event(uid, "regenerate", parent, request_id=request_id)`. The event is about the **old** recipe; the new one gets its own impression.

**Check:** send "quick vegetarian dinner for 2", then "make it spicier".
- Console: two documents in `users/dev-user/runs`, with the same `chat_id` and a `cost_usd`.
- `users/dev-user/events` has one `regenerate`, whose `item_id` is the first recipe.
- Look at `search_queries` in the first run. If it's empty while `tool_calls` contains `google_search_agent`, the known gap in HANDOFF §6 is real here: count searches from `tool_calls` instead.
- `GET /profile/export` includes `runs`. `DELETE /profile/activity` removes them.

## 4. Deploy the backend
Same command as [step2c-deploy.md, B2](step2c-deploy.md). Don't set `DAILY_LIMIT` in `cloudrun-env.yaml`; the default is 30. This deploy also finishes Slice 4 step 8 if you grant `roles/firebaseauth.admin` first (re-run `infra/setup.sh`).

**Check:**
- `curl.exe https://food-app-backend-277585231666.europe-west2.run.app/health` → `{"status":"ok"}`.
- The same for `/chats` → 401 with `{"code":"unauthenticated", …}`. The new shape shows the new code is live.
- Send a message from the live site. In Console → Logging → Logs Explorer, search for:
  ```
  resource.labels.service_name="food-app-backend"
  jsonPayload.message="agent_run"
  ```
  Open the entry: `latency_ms`, `cost_usd` and `chat_id` are separate fields. You can filter on them, e.g. `jsonPayload.latency_ms>60000`.

## 5. Frontend (Claude)
- **Counter:** "Recipes left today 27 / 30" in the nav bar, from `GET /me`, updated by each `done` event.
- **429:** a friendly message with the reset time, and Send disabled at 0. `lib/api.ts` reads the `ErrorResponse` body instead of showing raw JSON.
- **1000-character limit** on the message box (see the gap in step 2).
- **Error pages:** `app/error.tsx` (a page crashed; "Try again"), `app/global-error.tsx` (the layout itself crashed) and `app/not-found.tsx`.
- **Installable app:** `app/manifest.ts` plus icons. The manifest is a small JSON file that tells the phone the app's name, icon and colours. No service worker (HANDOFF §3).
- An explainer in `docs/learning/`.

**Deploy the backend first**, then push the frontend: App Hosting builds on every push to `main`.

**Check on your phone:** Android Chrome → menu → Add to home screen / Install; iPhone Safari → Share → Add to Home Screen. Open it from the icon: no address bar. **Sign in from there too**, because Google's sign-in popup can behave differently inside an installed app. A made-up URL shows the not-found page.

## 6. Alerts (Google Cloud console)
**a. Budget: "am I spending too much?"** Console → Billing → Budgets & alerts → Create budget.
- Scope: only this project. Amount: start at 20 a month in your billing currency and adjust once you've seen a week of real costs. Alerts at 50%, 90% and 100% of actual spend, plus 100% of **forecasted** spend.
- You need Billing Account Administrator or Costs Manager on the billing account. As the person who created it, you should have that.
- ⚠️ **A budget alert only sends an email. It doesn't stop spending**, and cost data arrives with a delay. The daily limit and `--max-instances 2` are what actually hold the cost down. For a rough worst case: 5 pilots × 30 messages × 4 cents ≈ $6 a day, before search. Redo that sum with your real `cost_usd`.

**b. Error alert: "is it broken?"** Logs Explorer → enter the query below → **Create log alert** (under Actions) → add your email as the notification channel, at most one notification per hour.
```
resource.type="cloud_run_revision"
resource.labels.service_name="food-app-backend"
severity>=ERROR
```
This works because step 1 sets `severity`. Alerting is free for now: Google's [pricing page](https://cloud.google.com/products/observability/pricing?hl=en) says charges start no sooner than 1 September 2027.

**Check:** make an ERROR line without breaking the app, then wait a few minutes for the email. It goes to a different log name, so for this test remove the first two lines of the alert's filter, then put them back:
```powershell
gcloud logging write alert-test "test error" --severity=ERROR --project numeric-drummer-515122-g4
```

## 7. Pilot gate
Don't send an invite until all of these are true. None of them are part of the steps above.

- [ ] **Allergen checker:** `safety/allergens.py`, with tests written first, called in `handle_message` before the recipe is saved. A failing recipe is regenerated once, then refused.
- [ ] **Evals:** the recipe, routing and memory sets (HANDOFF §10) pass.
- [ ] **Firestore rules** deny all direct client access, and are deployed.
- [ ] **Phone test** on the live site: sign in → onboarding → recipe → tweak → save (step 2c, part D).
- [ ] **Delete profile** works in production with a spare Google account.
- [ ] **Steps 1–6 here** are done and deployed.

**What the invite has to say:**
- the link, and how to add it to the home screen;
- it's a test, and there are 30 messages a day;
- **always check the ingredients yourself if you have an allergy**, whatever the app says;
- **your chats are stored and may be analysed, partly by an AI model, to improve the app** (decided in HANDOFF §10a: pilots are told beforehand);
- you can download or delete everything under Profile;
- how to reach you when something goes wrong, and that replies may be slow over the holidays.

Invite one person first, watch their requests in Logs Explorer, then invite the rest.

---

## Appendix: step 0, the stale tests
In [test_api.py](../../backend/tests/test_api.py):
- `CONTRACT`: `/healthz` → `/health`; add `("get", "/profile/memories")` and `("delete", "/profile/memories/{memory_id}")`.
- `test_healthz`: call `/health`.
- Delete `test_stub_returns_501` and `test_stub_stream_returns_501`: those routes are real now.

In [api-contract.md](../api-contract.md), change `GET /healthz` to `GET /health`.

## Checklist
- [ ] 0 All tests green
- [x] 1 JSON logs; no user content in the summary; disconnects logged (code done; real-message check pending)
- [ ] 2 `UsageRepo` (done), 429 before the stream, `/me`, delete profile, error handlers
- [ ] 3 `runs/` with `chat_id` + `cost_usd`; in export and clear history; `regenerate` event
- [ ] 4 Backend deployed; `agent_run` fields searchable in Logs Explorer
- [ ] 5 Frontend: counter, 429, error pages, manifest; installed on a phone
- [ ] 6 Budget + error alert; test email received
- [ ] 7 Pilot gate complete → invite the first pilot
- [ ] Update `progress.md`, `api-contract.md` (`runs` in the export) and tick the groundwork in `monitoring-plan.md`
