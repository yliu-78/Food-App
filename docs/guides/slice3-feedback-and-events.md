# Slice 3 guide: feedback and events

**Goal (HANDOFF §11, Slice 3):** the Save / "I cooked it" / 👍 👎 buttons on the recipe card work and remember their state; everything the user does to a recipe is written to an **event log**; a deterministic `features.rebuild()` turns the log into per-user scores; `recommend/` holds the ranking interfaces + heuristics; the agent sees a short summary of what was learned.

Spec: HANDOFF §5 (layers 2 + 3, Event), §6 ("Recommendation pipeline", "Feedback loop"). Models: [models/event.py](../../backend/app/models/event.py), [models/recipe.py](../../backend/app/models/recipe.py) (`RecipeUserState`), [models/features.py](../../backend/app/models/features.py) (new). Run `cd backend; uv run pytest` after each step.

**Every stub is already in place** with its final signature and a docstring that says exactly what to do; each one raises `NotImplementedError("Slice 3, step N")` (or returns 501 for routes) until you fill it in. Search the code for `Slice 3, step` to find them all. Tests for the pure functions are written and fail until you implement them.

### Your to-do list (what you actually type)
"Fill in" = delete the `raise NotImplementedError(...)` (or `raise HTTPException(501, ...)`) line and write the body the docstring describes. Each step is small: roughly 3 to 30 lines.

| Step | File → what you write | Done when |
|---|---|---|
| **1** | `models/recipe.py` `RecipeUserState.apply`: an `if/elif` on `event_type`, each branch `return self.model_copy(update={...})` (or `return self`). ~15 lines | `pytest tests/unit/test_user_state.py` → 8 pass |
| **2a** | `databases/firebase.py` `ChatRepo.get_recipe` (copy `get_chat`'s 2 lines), `set_user_state` (1 line of `.update`) | (checked in step 5) |
| **2b** | Same file, `EventRepo`: `add_event` (1 line), `list_events` (query + loop + sort, ~4), `get_features` (2), `put_features` (1) | (checked in step 5) |
| **2c** | `main.py`, 3 small edits: import `EventRepo` next to `ChatRepo`; `Main.__init__` gets `events: EventRepo \| None = None` + `self.events = events`; `lifespan` gets `app.state.events = EventRepo(client)` and passes `events=app.state.events` to `Main(...)` | `uv run fastapi dev app/main.py` starts |
| **3** | `events.py` `item_features` (return a dict of 7 keys), `new_event` (return `Event(...)` with 11 fields) | `pytest tests/unit/test_events.py` → 4 pass |
| **4** | `features.py` `item_score` (~8 lines), `compute_features` (~25, the biggest piece), `rebuild` (3) | `pytest tests/unit/test_features.py` → all but the 2 `test_summary_*` pass |
| **5a** | `events.py` `record_action`: the 6 numbered lines from its docstring | (checked below) |
| **5b** | `routers/recipes.py` `get_recipe`, `save_recipe`, `unsave_recipe`; `routers/feedback.py` `post_feedback`: 3–4 lines each, copied from the docstrings. Add `from backend.app.events import new_event, record_action` at the top of each router | the `/docs` checks in section 5 |
| **5c** | `main.py` `handle_message`: uncomment the impression TODO; import `new_event` | an `impression` doc appears after a generation |
| **5d** | `routers/chats.py` `get_chat`: loop over messages, refresh each recipe's `user_state` (~5 lines) | `GET /chats/{id}` shows the current buttons |
| **6** | `recommend/heuristics.py`: `hard_filter`, `PassThroughRanker.rank`, `HeuristicRanker.score` + `rank`. Independent of 1–5: do it whenever | `pytest tests/unit/recommend` → 6 pass |
| **7** | `features.py` `features_summary` (~10); `profile_context.py`: the import + uncomment the TODO; `main.py` `load_profile_context`: also fetch features and pass them on | all Slice 3 tests pass; the chat question in section 7 |
| **8** | Nothing: tell Claude steps 1–5 are done; Claude writes the buttons | buttons keep their state after a reload |
| **9** | Redeploy (same command as step2c), tap a button in production | an event in the Firestore console |

Order: 1 → 2 → 3 → 4 are building blocks, and 5 wires them into endpoints (it can't work until 1–4 do). 6 stands alone. 7 needs 4. Steps 1, 3, 4, 6 and 7 are pure Python with tests; 2 and 5 touch Firestore and are checked by hand in `/docs` + the console.

---

## 0. How it works

### The idea in one paragraph
When the user taps a button, we do **not** just flip a flag on the recipe. We first **append a row** to an append-only log (`events`), saying who did what to which recipe and when, with a snapshot of the recipe's attributes. Everything else is **derived** from that log: the button state on the card (`user_state`) and the learned taste scores (`user_features/{uid}`). Because they're derived, they can always be thrown away and recomputed, for example when the scoring logic improves or a trained model replaces it. This pattern is called **event sourcing**.

Analogies:
- **Bank statement vs balance.** The transactions (events) are the truth. The balance (`user_state`) is just the sum, kept around so you don't have to re-add everything on every page load.
- **LangGraph reducers.** `RecipeUserState.apply(event)` is a reducer: `(old_state, update) -> new_state`. Replay all of a recipe's events through it, oldest first, and you get its current state. The route and the features rebuild both use this one function, so they can never disagree.

### The four layers (HANDOFF §5) and what this slice adds
```text
  layer 1  users/{uid}             what the user TOLD us (onboarding)             Slice 2 ✅
  layer 2  users/{uid}/events/{id} everything the user DID          ← this slice: written
  layer 3  user_features/{uid}     what we INFERRED from layer 2    ← this slice: rebuilt from 2
  layer 4  build_profile_context   what the agent SEES (1 + memory + a summary of 3)  ← step 7
```
`users/{uid}/recipes/{id}.user_state` sits beside these: a per-recipe cache of layer 2, only so the card renders fast.

### One button tap, end to end
```text
BROWSER                         BACKEND                                        FIRESTORE
tap 👍 on a recipe card
POST /feedback  ------------->  post_feedback (routers/feedback.py)
{item_id, type:"thumbs_up"}       └ record_action (events.py)
                                    1 repo.get_recipe  ------------------->  users/{uid}/recipes/{id}  (read)
                                      (missing → None → route sends 404)
                                    2 new_event(...)   builds the Event row (pure)
                                    3 events.add_event ------------------->  users/{uid}/events/{id}  (append)
                                    4 user_state.apply("thumbs_up", ts)  (pure)
                                    5 changed? repo.set_user_state ------->  recipes/{id}.user_state   (update)
                                               features.rebuild:
                                                 list_events  <-----------  users/{uid}/events by ts  (read all)
                                                 compute_features (pure)
                                                 put_features  ---------->  user_features/{uid}       (replace)
                <-------------- RecipeUserState {saved, cooked, rating}
redraw the buttons from it
```

### Who logs which event
| Event | Logged by | When |
|---|---|---|
| `impression` | `Main.handle_message` | a recipe card was generated and shown in chat |
| `view` | `GET /recipes/{id}` | the full recipe was opened (Saved page, Slice 4) |
| `save` / `unsave` | `PUT` / `DELETE /recipes/{id}/save` → `record_action` | Save button |
| `thumbs_up` / `thumbs_down` / `cooked` / `swap` | `POST /feedback` → `record_action` | the other buttons; `swap` carries a `detail` text |

Why each field of `Event` matters (HANDOFF §5):
- **Impressions**: without them, "saw it and didn't care" looks the same as "never saw it". A recipe with only an impression scores slightly negative (`IGNORED`).
- **`item_features` snapshot**: recipes are one-offs, so the system can't learn "likes recipe r1". It learns over attributes ("likes thai", "rejects coriander"), copied into the event because the recipe itself may be deleted later (Clear session).
- **`source` + `position`**: which system produced the item (`"llm_v1"`) and where it appeared in the list. Always `0` today; they matter once several candidates are ranked and we want to compare a heuristic with a model.

### How the scores are computed (features.py, `heuristic_v1`)
For each recipe the user has events for: replay its events → final state → `item_score` (saved +1, cooked +2, 👍 +1.5, 👎 −2, no reaction −0.1) → fade by age (half every 30 days) → add to the recipe's cuisine and each of its main ingredients. Finally squash each total into [−1, 1] with `tanh`, the same range as the onboarding preference weights. Ingredients below −0.5 are "rejected". All constants are at the top of `features.py`: change them and re-run `rebuild`.

### Files in this slice
| File | What | Status |
|---|---|---|
| `models/recipe.py` `RecipeUserState.apply` | the reducer | stub, **step 1** |
| `databases/firebase.py` `ChatRepo.get_recipe`, `set_user_state`, class `EventRepo` | Firestore reads/writes | stubs, **step 2** |
| `deps.py` `EventsDep` | gives routes the `EventRepo` | done |
| `main.py` lifespan + `Main.__init__` | create/pass `EventRepo` | TODO comments, **step 2** |
| `events.py` `item_features`, `new_event` | build an Event (pure) | stubs, **step 3** |
| `features.py` `item_score`, `compute_features`, `rebuild` | layer 3 | stubs, **step 4** |
| `events.py` `record_action`; `routers/recipes.py`, `routers/feedback.py`; impression in `main.py`; `routers/chats.py` `get_chat` | the endpoints | stubs/TODOs, **step 5** |
| `recommend/protocols.py`, `recommend/heuristics.py` | ranking interfaces + MVP | protocols done; heuristics stubs, **step 6** |
| `features.py` `features_summary`; `profile_context.py`; `Main.load_profile_context` | features → prompt | stub/TODOs, **step 7** |
| `frontend/` buttons | RecipeCard | Claude, **step 8** |

---

## 1. The reducer: `RecipeUserState.apply`
**What you write:** the body of `apply` in [models/recipe.py](../../backend/app/models/recipe.py) (search `Slice 3, step 1`). **The docstring has the rules and what to write.**

**What it's for:** the four buttons on a recipe card (Save, cooked, 👍, 👎) are `RecipeUserState`. `apply` answers "the buttons were in state X, the user tapped Y: what's the new state?" (👍 twice turns it off, Save twice keeps the first `saved_at`, ...). The route in step 5 calls it once per tap; the rebuild in step 4 replays a recipe's whole event history through it, starting from blank. One function, so the two can't disagree.

**Check:** `uv run pytest tests/unit/test_user_state.py -v` → 8 pass. Nothing visible in the app yet (the route comes in step 5).

## 2. Firestore layer + wiring
**a. `ChatRepo.get_recipe`, `set_user_state`** in [databases/firebase.py](../../backend/app/databases/firebase.py): same patterns as `get_chat` / `get_profile`. New here: `.update({...})` changes only the named fields; `.set(...)` replaces the whole document.

**b. `EventRepo`** (same file): `add_event`, `list_events`, `get_features`, `put_features`. Path helpers are written. New here:
- **Changed 2026-12-17:** events now live at `users/{uid}/events` (see [events-per-user.md](events-per-user.md)). This section originally used a top-level `events` collection queried with `where uid == …` and sorted in Python.
- **Composite indexes.** Firestore answers every query from an index. Single-field indexes exist automatically. `where uid == …` **plus** `order_by("ts")` would need a *composite* index you'd have to create (the error message even contains a link to create it). With the per-user path there is no `where`, so `order_by("ts")` alone uses the automatic index.

**c. Wiring** (TODO comments in [main.py](../../backend/app/main.py)):
- `lifespan`: `app.state.events = EventRepo(client)` next to `repo`/`profiles`, and `Main(repo=..., profiles=..., events=app.state.events)`.
- `Main.__init__`: new parameter `events: EventRepo | None = None`, stored as `self.events`. Optional, like the others, so tests/scripts can build a `Main` without Firestore.
- Import `EventRepo` next to `ChatRepo, ProfileRepo`. `EventsDep` in [deps.py](../../backend/app/deps.py) is already written and reads `request.app.state.events`.

**Check:** `uv run fastapi dev app/main.py` starts without errors; `uv run pytest` still has the same passes as before. (Firestore itself gets exercised in step 5.)

## 3. Building an event: `item_features`, `new_event`
[events.py](../../backend/app/events.py) (step 3). Both pure; the docstrings list every key/field. Note the bare `*` in `new_event(uid, event_type, recipe, *, request_id=None, ...)`: everything after it must be passed by name (`position=0`), which prevents mixing up four optional arguments. `now=` exists only so tests can pass a fixed time.

**Check:** `uv run pytest tests/unit/test_events.py -v` → 4 pass.

## 4. Layer 3: `item_score`, `compute_features`, `rebuild`
[features.py](../../backend/app/features.py) (step 4). The module docstring is the summary from section 0; each function's docstring lists the steps.
- `compute_features` is the whole computation, **pure** (a list of events in, `UserFeatures` out) so it's testable without Firestore. `rebuild` is the thin async wrapper: read → compute → write.
- Tools you'll use: `collections.defaultdict(list)` / `defaultdict(float)` for grouping and summing; `math.tanh`; `(a - b).total_seconds()` on datetimes.
- Why recompute everything instead of adding to the old scores: the score is then a pure function of the log. Change a weight, run `rebuild` for every uid, done. No migration, no drift.

**Check:** `uv run pytest tests/unit/test_features.py -v` → all pass except the two `test_summary_*` (step 7).

## 5. The endpoints
**a. `record_action`** in [events.py](../../backend/app/events.py) (step 5): the six numbered steps in its docstring. Two ordering decisions to notice:
- The **event is written before the state**. The log is the truth: if the state write fails afterwards, the next rebuild still counts the tap.
- The rebuild is **awaited**, not run in the background (`BackgroundTasks`). On Cloud Run the CPU may be throttled once the response is sent, so background work can stall. The rebuild is milliseconds at our scale.

**b. Routes**: [routers/recipes.py](../../backend/app/routers/recipes.py) `get_recipe`, `save_recipe`, `unsave_recipe`; [routers/feedback.py](../../backend/app/routers/feedback.py) `post_feedback`. Signatures (async, `repo: RepoDep`, `events: EventsDep`) are final; each docstring has the 3–4 lines to write. The `404` comes from `record_action` returning `None`.

**c. Impression**: TODO in `Main.handle_message` ([main.py](../../backend/app/main.py), right after `save_recipe`). Import `new_event` from `backend.app.events`. Guard with `if self.events:` because `events` is optional. `trace.request_id` links the event to the agent run.

**d. Fresh button state in old chats**: TODO in `get_chat` ([routers/chats.py](../../backend/app/routers/chats.py)). A recipe message stores a *copy* of the recipe from generation time, so its `user_state` never changes. Loop over the messages; for each `m.content.kind == "recipe"`, load `await repo.get_recipe(uid, m.content.recipe.id)` and, if found, set `m.content.recipe.user_state = fresh.user_state`.

**Check (local server + `/docs` + Firestore console):**
1. Get a recipe id: generate one in `/docs` (`POST /chats`, then `POST /chats/{id}/messages`, ~40 s), or copy one from `users/dev-user/recipes` in the [Firestore console](https://console.firebase.google.com/). The generation should also create an `impression` doc in `users/dev-user/events` (`uid: dev-user`, `position: 0`, `request_id` set, `item_features` filled).
2. `PUT /recipes/{id}/save` → `{"saved": true, "saved_at": "…"}`. Console: a `save` event; the recipe's `user_state.saved` is `true`; `user_features/dev-user` exists with `cuisine_scores` for the recipe's cuisine.
3. `PUT` again → same `saved_at`; a second `save` event; `user_features/dev-user.rebuilt_at` **unchanged** (nothing changed, so no rebuild).
4. `POST /feedback` `{"item_id": "<id>", "type": "thumbs_up"}` → `"rating": "up"`; again → `"rating": null`.
5. `GET /recipes/{id}` → the full recipe; a `view` event appears.
6. `PUT /recipes/nonexistent/save` → 404.
7. `GET /chats/{chat_id}` → the recipe message shows the current `user_state`.

**Debugging tips:**
- A 500 in `/docs`: the traceback is in the terminal running `fastapi dev`. `AttributeError: 'State' object has no attribute 'events'` → step 2c wiring is missing.
- `NotImplementedError: Slice 3, step N` in the traceback → the stub it names isn't filled in yet.
- To step through `record_action` line by line, use the VS Code debugger: *Run and Debug* → *create a launch.json* → *Python Debugger* → *FastAPI*, set the app path to `backend/app/main.py`, put a breakpoint (click left of a line number) in `record_action`, and call the route from `/docs`. Execution pauses there and you can inspect `recipe`, `event` and `state` in the Variables pane. If the launch config doesn't start, ask me and we'll set it up together.

## 6. `recommend/`: protocols + heuristics
[recommend/protocols.py](../../backend/app/recommend/protocols.py) is complete: read it. A `Protocol` is checked duck typing: any class with a `name` and a matching `rank` method *is* a `Ranker`, no inheritance needed. That's how a trained model later drops in.

Fill in [recommend/heuristics.py](../../backend/app/recommend/heuristics.py): `hard_filter`, `PassThroughRanker.rank`, `HeuristicRanker.score` + `rank`.

Honest scope note: one chat message makes **one** recipe, so nothing calls these yet. They're the plug points for when there are several candidates ("give me 3 ideas", restaurants). `hard_filter` is a pre-filter on what a recipe *declares*; it is not the allergen safety check (`safety/allergens.py`, Step D).

**Check:** `uv run pytest tests/unit/recommend -v` → 6 pass.

## 7. What the agent sees: features → prompt
- `features_summary` in [features.py](../../backend/app/features.py) (step 7): up to three short lines ("Liked cuisines: …", "Liked ingredients: …", "Rejected ingredients: …").
- [profile_context.py](../../backend/app/profile_context.py): `build_profile_context` already has the new `features=None` parameter; the TODO shows the three lines that add the summary under a `LEARNED FROM FEEDBACK` heading. It's labelled as weak hints because a few taps are less reliable than what the user stated.
- `Main.load_profile_context` ([main.py](../../backend/app/main.py)): add `self.events.get_features(uid)` to the `asyncio.gather(...)` (when `self.events` is set; else `features = None`) and pass `features` on.

**Check:**
1. `uv run pytest` → every Slice 3 test passes (only the 4 known-stale `test_api.py` failures remain).
2. Look at the exact text: in a Python shell from the repo root (`cd ..` from `backend`, then `backend/.venv/Scripts/python`):
   ```python
   from dotenv import load_dotenv; load_dotenv("backend/.env")  # what main.py does on import
   import asyncio
   from google.cloud import firestore
   from backend.app.databases.firebase import EventRepo
   from backend.app.features import features_summary
   f = asyncio.run(EventRepo(firestore.AsyncClient()).get_features("dev-user"))
   print(features_summary(f))
   ```
   You should see the cuisine of the recipe you saved/liked in step 5.
3. Behaviour: in a chat, ask "what have you learned about my tastes from my feedback?" The answer should mention it.

## 8. Frontend buttons (Claude)
On `RecipeCard`: Save/Saved, "I cooked it", 👍 👎, each drawn from `recipe.user_state`; tapping calls `PUT`/`DELETE /recipes/{id}/save` or `POST /feedback` (new functions in `lib/api.ts`) and redraws from the returned `RecipeUserState`. Explainer added to `docs/learning/`. Done after steps 1–5, since it needs the working endpoints.

**Done 2026-12-17:** `components/RecipeActions.tsx` (new), `RecipeCard.tsx`, `page.tsx`, `lib/api.ts` (`setSaved`, `sendFeedback`); explainer [learning/recipe-buttons.md](../learning/recipe-buttons.md).

**Check:** in the browser, tap each button; each redraws from the server's reply. The page can't reopen an old chat yet (Slice 1 leftover: chat list/sidebar), so check persistence with `GET /chats/{chat_id}` in `/docs` (that's step 5d).

## 9. Deploy and close
Redeploy the backend with the same `gcloud run deploy food-app-backend …` command as in [step2c-deploy.md](step2c-deploy.md) (no new env vars or IAM roles: the service account already has Datastore User). Then tap a button in production and look for the event in the console. Update `docs/progress.md`.

---

**Known limitation (fine for the pilot):** two very fast taps on one recipe can both read the old state before either writes (a "read-modify-write race"). The log still has both events, so the next rebuild is correct; only the card could briefly show the wrong state. A Firestore transaction fixes it if it ever matters.

*Optional, not part of this slice:* a `regenerate` event when a tweak is sent in reply to a recipe (belongs with tweaks, Slice 4); `dismiss`; API tests for the four routes with a fake `EventRepo`.
