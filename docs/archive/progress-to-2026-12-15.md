# Progress (archived 2026-12-15)

HANDOFF.md is the **spec**; this file is the **state**. Full history (old log entries, measurements, gotchas): [archive/progress-to-2026-12-12.md](progress-to-2026-12-12.md). Latest handover: [handovers/2026-12-05-step2-wiring-and-frontend-skeleton.md](../handovers/2026-12-05-step2-wiring-and-frontend-skeleton.md).

**For Claude:** read Current status + Next steps before starting. After each piece of work: a short dated Log entry (newest first, keep ~5; move older ones to the archive), refresh status/next steps, add decisions. Keep this file short: no detail that lives in HANDOFF, guides or code.

---

## Current status (2026-12-14, committed up to `087b7dc`)
- **Phase:** Steps 1 + 2 combined. A (minimal agent) ✅, B (API wiring) ✅, C (deploy) half done, D (make the agent good) in progress (memory + flexible recipe).
- **Backend live on Cloud Run:** `https://food-app-backend-277585231666.europe-west2.run.app` (rev `00002`, SA `food-app-backend@…`, env `infra/cloudrun-env.yaml`). Frontend not deployed yet.
- **Slice 1 streaming done:** thinking + status chips + rendered recipe card, verified in a browser. Recipe ≈ 39 s (search ≈ 14 s of it), text reply ≈ 5 s.
- **Memory (user-written, Claude reviews):** notes at `users/{uid}/memories`, `MemoryTools` (`remember`/`forget`/`update_memory`), `build_profile_context()` wired into `Main`. Live run works. Guide: [guides/step2b-memory-and-flexible-recipe.md](guides/step2b-memory-and-flexible-recipe.md).
- **Flexible recipe done in code** (`Step`, `RecipeNote`, `message`, `parent_recipe_id`, `recipe_to_markdown()`); a real-model check is left.
- **Tests:** 54 pass; 4 stale in `tests/test_api.py` (`/healthz`, old stub tests that expect 501 from `/me`/`/profile`), fixed with the B4 follow-up.
- **Slice 2 code done** (backend routes + onboarding form + `/me` redirect); browser try-out and the profile-changes-recipe check left.
- **Not started:** `config.py`, vocab lists, `safety/`, evals.

### Known issues / loose ends
- `scratch/try_main.py:39` top-level `await` → `SyntaxError` as a script; it also has no memory tools.
- No logging config, so the `agent_run` summary never prints: add `logging.basicConfig(level=logging.INFO)` in `main.py`.
- `handle_message` sends only the newest message (no chat history), so tweak chips don't know the recipe (Slice 4).
- Repo cleanup: committed `__pycache__/*.pyc` (`git rm -r --cached`), stray `backend/__init__.py`, root `scratch.py`.
- Memory minor: stray `...` in `ProfileRepo.add_memory`; `aggregate_to_doc` unused/raises on empty; smoke test stores an allergy as a note; `routers/memories.py` is an unregistered placeholder (real routes in Slice 2).
- **Local only (Norton HTTPS scanning):** gcloud and Python Google clients need the CA bundle at `%USERPROFILE%\.gcloud-ca\ca-bundle.pem` (`core/custom_ca_certs_file`; `GRPC_DEFAULT_SSL_ROOTS_FILE_PATH`, `REQUESTS_CA_BUNDLE`, `SSL_CERT_FILE`). See [learning/gcp-setup-cheatsheet.md](learning/gcp-setup-cheatsheet.md).
- Repo is in OneDrive: needs `UV_LINK_MODE=copy`; if `uv sync` says "Access is denied", delete `.venv` and resync.

## Next steps

**C. Finish Step 2 deploy** ([guides/step2c-deploy.md](guides/step2c-deploy.md), checklist is current)
1. **B4 follow-up (user):** rename `/healthz` → `/health` (Cloud Run reserves paths ending in `z`), fix `auth.py` docstrings, update `test_api.py` + `api-contract.md`, redeploy.
2. **C1:** Cloud Run URL into `frontend/apphosting.yaml` (`TODO-paste-cloud-run-url`); commit + push.
3. **C2:** App Hosting backend `food-app-web` (root `frontend`, branch `main`).
4. **C3:** hosted.app domain → Firebase authorized domains + `CORS_ORIGINS`; `gcloud run services update`.
5. **D:** phone test; check Firestore, logs, Cloud Trace (content redacted), Agent Platform dashboards. Closes Step 2.

**D. Make the agent good (before pilot, ~18 Dec)**
6. Memory: guide 1D checks 2 (a note changes a later recipe) and 3 (an allergy is never stored); then `DataExport.memories` + `max_length` on `MemoryEntry.content`/`section`.
7. Flexible recipe: real-model run of `try_main.py` (steps with tips, `notes`, `message`, UK terms).
8. Agent leftovers: fill `sources` from grounding chunks in `Main`; try `adk web`; save `AgentTrace` to `users/{uid}/runs/{request_id}`; `config.py`; `ErrorResponse` exception handlers.
9. `app/vocab/` + `tests/test_vocab.py`; `tests/test_allergens.py` **first**, then `safety/allergens.py` (also scans free text; thinking text is not covered).
10. `evals/` + runner (recipe, routing, memory, free-text ingredient checks); record latency and cost per recipe.

**Slice 1 leftovers:** `GET /chats` + sidebar, `MOCK_LLM`, generated TS types.

**Slice 2: profile + onboarding** ([guides/slice2-profile.md](guides/slice2-profile.md)): `put_profile` ✅, `GET /vocab` ✅, `PUT /profile` + `GET /me` routes ✅, onboarding form + `/me` redirect ✅ (frontend). Next: the user tries it in a browser (explainer §7), then guide step 6 (profile-changes-recipe check), then deploy.

**Slice 3: feedback + events** ([guides/slice3-feedback-and-events.md](guides/slice3-feedback-and-events.md)): stubs + tests in place (search `Slice 3, step`). User writes steps 1–7 (reducer, `EventRepo`, event builders, features, routes + impression, `recommend/`, features → prompt); Claude does step 8 (card buttons) after step 5. Then Slices 4–5 per HANDOFF §11.

### Later
- The user answers the open questions at the bottom of `docs/api-contract.md`; removes email/password from mockup 1.
- The user lists possible retention features; check each for data that must be recorded now (timestamps, timezone).
- Router walkthrough using `chats.py`, when wanted.
- Agent Platform integration after the pilot (details in HANDOFF §11 "After the pilot" and the archive).

## Teaching notes
The user understands: frontend/backend as two programs over HTTP + JSON; Pydantic → OpenAPI → TS types; the four roles of model classes (request body, response body, stored-only, nested) and request models as whitelists; the chat round trip; FastAPI mechanics ([learning/fastapi-request-flow.md](learning/fastapi-request-flow.md)); migrations (read-time upgrades, expand → migrate → contract). Not yet tried: the VS Code debugger.

**Pending quiz** (`chat.py`): which class is the send request body? (`SendMessageRequest`) Which is stored per message? (`ChatMessage`) Why no `role` on the request? (server sets it: whitelist.)

## Decisions
Decisions already written into HANDOFF (stack, agent design, memory, flexible recipe, observability, pilot date, Agent Platform timing) are not repeated here; see the archive for the dated originals.

| Date | Decision | Why |
|---|---|---|
| 2026-11-21 | Chat sessions; a tweak is the next message. "Clear session" empties messages + unsaved recipes, keeps the chat | The user's flow + mockups |
| 2026-11-21 | Saved-page search/filters client-side | No full-text search in Firestore |
| 2026-11-21 | `POST /chats/{id}/messages`: 404/429 in dependencies before the stream; failures during generation = in-stream `ErrorEvent` | A started stream can't change its 200 |
| 2026-11-21 | Unimplemented routes reference models by name only | Models can change without router edits |
| 2026-11-25 | `gemini-3.5-flash`, Vertex, `europe-west2` | Only Flash model served in London; 2.5-flash 404s |
| 2026-11-27 | ADK over LangChain/LangGraph | Gemini features land there first; skills built in |
| 2026-11-29 | Steps 1 + 2 combined: minimal agent → deploy → vocab/safety/evals | Deploy early |
| 2026-11-29 | `config.py` (pydantic-settings) kept | Typed env vars, fail fast |
| 2026-11-29 | Profile reaches the agent via instruction function + state, never a skill | Allergy data must be in every call |
| 2026-11-30 | Unit tests in `backend/tests/unit/` mirroring `app/`; pytest `--import-mode=importlib` | The user's choice |
| 2026-11-30 | Agent reply union is a plain union (`anyOf`); API `MessageContent` keeps its discriminator | Gemini rejects `oneOf` + discriminator |
| 2026-11-30 | No ADK `FirestoreSessionService`; per-request `InMemorySessionService` | It would copy conversations outside `users/{uid}` |
| 2026-12-04 | Docs layout: `guides/`, `learning/`, `handovers/`, `archive/`, index in `docs/README.md` | Separate work from learning material |
| 2026-12-04 | Firestore code in `app/databases/firebase.py` | The user's choice |
| 2026-12-05 | Claude writes the frontend; the user learns it from `docs/learning/` | Behind schedule; backend stays user-written |
| 2026-12-05 | Real `verify_id_token` always; `DEV_AUTH=true` (local `.env` only) makes token-less requests `dev-user`; CORS from `CORS_ORIGINS` | `/docs` + curl work locally |
| 2026-12-05 | `Main.run_agent` returns `{"reply", "session", "trace"}` | Session handy for debugging |
| 2026-12-05 | `ProfileRepo.add_memory` takes a full `MemoryEntry`; the caller builds id/timestamps/`order_num` | The repo only stores |
| 2026-12-11 | `update_memory` tool alongside `remember`/`forget` | Keeps id/position/`created_at`; one call |
| 2026-12-12 | `Recipe.sources` is system-owned: LLM told to leave it empty, `Main` clears it | The LLM invented URLs |
| 2026-12-12 | Old Firestore shapes upgraded on read with `mode="before"` validators | No migration script needed yet |
| 2026-12-12 | No separate memory log; history via saved `AgentTrace`s, user view on the profile page | Logs stay content-free |
| 2026-12-13 | No onboarding flag/timestamp: a profile existing = onboarding done; `put_profile` just writes (no read, `created_at` resets on edit) | Simplest; onboarding writes only once |
| 2026-12-13 | Onboarding starts as a single-page form; 6-step wizard after the pilot | Time (HANDOFF §11 "If time slips") |
| 2026-12-14 | `user_state` and `user_features` are both derived from events with one reducer, `RecipeUserState.apply`; features replay each recipe's events to a final state (a toggled-off 👍 counts as nothing) | Route and rebuild can't disagree; toggles handled without "undo" flags |
| 2026-12-14 | Event written before `user_state`; rebuild awaited in the request (no `BackgroundTasks`) | Log is the truth; Cloud Run may throttle CPU after the response |
| 2026-12-14 | `list_events` filters on `uid` and sorts in Python | `where` + `order_by` needs a composite index |
| 2026-12-14 | `GET /chats/{id}` refreshes each recipe message's `user_state` from the recipe doc | Messages hold a generation-time copy of the recipe |
| 2026-12-14 | `/onboarding` pre-fills from `GET /me` and is linked as "Edit profile" until the Profile page (Slice 4) | Needed to switch profiles for the step 6 check; no extra code path |

## Log (last few; older in the archive)

- **2026-12-18:** Slice 4 step 5 (export): user wrote `export_profile`; Claude fixed missing `await`s, chats → `ChatDetail` with messages, the `events` name clash, and wrote `ChatRepo.list_chats`. Tests unchanged (95 pass); `/docs` check pending. (moved here from progress.md)
- **2026-12-18:** Slice 4 step 4 written by Claude at the user's request: `EventRepo.delete_all`, `ProfileRepo.delete_user` (`recursive_delete`), `auth.delete_auth_user` (`asyncio.to_thread`), routes `DELETE /profile/activity` + `DELETE /profile`. Checked against Firestore on a throwaway uid. Tests unchanged (95 pass). (moved here from progress.md)
- **2026-12-17:** Slice 4 step 3 written by Claude at the user's request: `ChatRepo.clear_chat` (saved recipes → `chat_id: None`, unsaved deleted, `recursive_delete` on messages, `recipe_count` reset) + `POST /chats/{id}/clear` route. Tests unchanged (95 pass). (moved here from progress.md)

- **2026-12-17:** Slice 4 step 2: `GET /profile/memories` + `DELETE /profile/memories/{id}` (404 detail set to the contract's `not_found`). Tests: 95 pass, 4 stale `test_api.py`, 6 `test_chat_history` pending (step 6). (moved here from progress.md)
- **2026-12-17:** Explainer `learning/firebase-crash-course.md` (Firebase vs Firestore, client vs admin SDK, ADC, data model, write/read/query/delete methods, batches + transactions, `firebase_admin` Auth, debugging); method names checked against the installed SDK. (moved here from progress.md)

- **2026-12-17:** Slice 4 planned: guide `guides/slice4-library.md`; stubs with final signatures (repo methods, routes incl. new `/profile/memories`, `auth.delete_auth_user`, `chat_history.py`, `RecipeSummary.from_stored`), TODOs in `main.py`/`agent.py`, tests `test_chat_history.py` + `test_recipe_summary.py` (fail until implemented); `DataExport.memories` added. Tests: 94 pass, 4 stale `test_api.py`, 7 new pending. (moved here from progress.md)

- **2026-12-17:** Plan review of chat history / security / monitoring: gaps added as "Make the agent good" item 5 (chat history moved up from Slice 4, Firestore rules, input limits, logging); prompt-injection decision recorded. (moved here from progress.md)

- **2026-12-17:** Slice 3 step 8: Save / cooked / 👍 👎 on the recipe card (`RecipeActions.tsx`, `setSaved`/`sendFeedback` in `lib/api.ts`), redraw from the server's `RecipeUserState`; explainer `learning/recipe-buttons.md`. User confirmed §5 checks + deleted old events. (moved here from progress.md)

- **2026-12-17:** Event log moved to `users/{uid}/events` ([guides/events-per-user.md](guides/events-per-user.md)): `EventRepo` changed by user; docstrings, HANDOFF §5, feedback-flow.md, Slice 3 guide updated by Claude. Tests: 94 pass, same 4 stale `test_api.py`. (moved here from progress.md)

### 2026-12-15: Slice 3 backend written (moved here from the newer progress.md)
- Slice 3 backend steps 1–7 written by Claude (at user's request) test-first; new `tests/unit/test_feedback_flow.py` (record_action, impression, routes with fake repos).

### 2026-12-15: progress.md condensed (moved here from the newer progress.md)
- progress.md condensed again; previous version is this file.

### 2026-12-14: Slice 3 planned and stubbed (Claude)
- [guides/slice3-feedback-and-events.md](guides/slice3-feedback-and-events.md). New stubs: `RecipeUserState.apply`, `ChatRepo.get_recipe`/`set_user_state`, `EventRepo`, `app/events.py`, `app/features.py`, `app/recommend/` (protocols done, heuristics stubbed); `models/features.py` `UserFeatures` + `EventsDep` done; route signatures final (501 until done); TODOs in `main.py`, `profile_context.py`, `chats.get_chat`.
- 28 new tests (`test_user_state`, `test_events`, `test_features`, `recommend/test_heuristics`) fail with `NotImplementedError` until implemented; checked against a throwaway reference implementation.
- 2026-12-15 pre-flight check: all stubs/routes match the guide; suite = 54 pass, 4 stale `test_api`, 28 Slice 3 `NotImplementedError`. Added the `features_summary` import hint to the step 7 TODO and `unsave` to HANDOFF §5's event types.

### 2026-12-14: Slice 2 frontend (Claude, at the user's request)
- `/onboarding` one-page form (chips from `GET /vocab`, food rules required, pre-filled from an existing profile so it doubles as "Edit profile"); `/` calls `GET /me` after sign-in and redirects when `profile` is null; `getMe`/`getVocab`/`putProfile` in `lib/api.ts`. `pnpm build` clean; not yet tried in a browser. Explainer: [learning/onboarding-form.md](learning/onboarding-form.md).

### 2026-12-14: `PUT /profile` + `GET /me` routes (user, Claude corrected)
- Fixed: the repo must be a route parameter (`profiles: ProfileDep`), not called on the `Annotated` type; routes are `async def` and `await` directly (no inner async function returning an un-awaited coroutine); `MeResponse.saved_count` added.

### 2026-12-13: `GET /vocab` (Claude, at the user's request)
- `app/vocab/lists.py` (label dicts: 14 allergens, 7 diets, 8 equipment, 41 cuisines, ingredients empty), route in `routers/vocab.py`, `tests/unit/vocab/test_lists.py` (labels match the Literals).

### 2026-12-13: `put_profile` done (Slice 2 Part 1)
- Tests in `tests/unit/databases/test_put_profile.py`; live check with `scratch/try_put_profile.py`. Simplified at the user's request: writes the form + timestamps, no read first; `onboarding_completed_at` and `complete_onboarding` removed (a profile existing = onboarding done). Next: Part 2 (`GET /vocab`).

### 2026-12-13: Slice 2 planned
- [guides/slice2-profile.md](guides/slice2-profile.md), cut back to the user's scope: `GET /me` → onboarding form or chat, `PUT /profile`, `/vocab`, profile-changes-recipe check. 409 guard, API tests and memory checks are optional.

### 2026-12-13: progress.md and HANDOFF.md condensed
- Full previous versions in `docs/archive/` (`progress-to-2026-12-12.md`, `HANDOFF-to-2026-12-13.md`). progress.md keeps state, open issues, next steps and non-HANDOFF decisions. HANDOFF dropped the "About me" duplicate, dated change notes and step status lines; all rules, schemas and VERIFY items kept.

### 2026-12-12: Slice 1 streaming (Claude, at the user's request), reviewed in a browser
- `BuiltInPlanner(include_thoughts=True)` + `StreamingMode.SSE`; `Main.stream_agent` yields `ThinkingEvent`/`StatusEvent` then the result; frontend chat bubbles, `RecipeCard`, `Markdown`, thinking box, tweak chips.
- Fixed: silent end on dropped connection / failed save; sign-out leaving the chat visible; `load_dotenv` fallback.

### 2026-12-12: flexible recipe (Task 2) finished; memory's first live run
- User added `Step`/`RecipeNote`/`notes`/`message`; Claude did the rest (see archive). `remember` writes notes to Firestore from a live `/docs` run.

### 2026-12-11: memory tools + wiring (Claude, TDD, at the user's request)
- `app/agents/memory/tools.py` `MemoryTools`; `app/profile_context.py`; `build_food_agent(memory_tools)`; `Main(profiles=...)`; `## Memory` prompt rules.
