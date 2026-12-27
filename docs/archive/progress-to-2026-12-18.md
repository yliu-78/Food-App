# Progress

HANDOFF.md is the **spec**; this file is the **state**. History, older decisions and measurements: [archive/progress-to-2026-12-15.md](archive/progress-to-2026-12-15.md), [archive/progress-to-2026-12-12.md](archive/progress-to-2026-12-12.md).

**For Claude:** read Status + Next steps first. After each piece of work: one-line dated Log entry (keep 3; older go to the archive), refresh status/next steps, add decisions. Keep it short: nothing that lives in HANDOFF, guides or code.

## Status (2026-12-15, committed up to `8c3a64b`)
- **Backend live** on Cloud Run: `https://food-app-backend-277585231666.europe-west2.run.app` (rev `00002`, env `infra/cloudrun-env.yaml`). Frontend not deployed.
- **Done:** minimal agent + API wiring; Slice 1 streaming (recipe ≈ 39 s, text ≈ 5 s); memory tools + `build_profile_context()`; flexible recipe (code); Slice 2 code (routes + onboarding form + `/me` redirect).
- **Slice 3 done except redeploy:** backend steps 1–7 checked against real Firestore by user (§5); events under `users/{uid}/events`, old data deleted; step 8 card buttons written by Claude (type-checks; browser try-out pending).
- **Tests:** 94 pass, 4 stale in `test_api.py` (fixed by B4).
- **Not started:** `config.py`, `safety/`, evals.

**Loose ends:** `scratch/try_main.py:39` top-level `await`; repo cleanup (committed `__pycache__`, `backend/__init__.py`, root `scratch.py`); stray `...` in `ProfileRepo.add_memory`, unused `aggregate_to_doc`, placeholder `routers/memories.py`.
**Local env:** Norton needs the CA bundle (see [learning/gcp-setup-cheatsheet.md](learning/gcp-setup-cheatsheet.md)); OneDrive needs `UV_LINK_MODE=copy` (if "Access is denied", delete `.venv` and resync).

## Next steps
**Step 2 deploy** ([guides/step2c-deploy.md](guides/step2c-deploy.md)): B4 `/healthz` → `/health` + tests + redeploy → C1 URL in `apphosting.yaml` → C2 App Hosting `food-app-web` → C3 authorized domains + `CORS_ORIGINS` → D phone test + Firestore/logs/Trace check.

**Slice 2** ([guides/slice2-profile.md](guides/slice2-profile.md)): browser try-out, step 6 (profile changes recipe), deploy.
**Slice 3** ([guides/slice3-feedback-and-events.md](guides/slice3-feedback-and-events.md)): try the buttons in the browser ([learning/recipe-buttons.md](learning/recipe-buttons.md) "Checking it yourself"); step 9 redeploy + tap in production.
**Slice 1 leftovers:** `GET /chats` + sidebar, `MOCK_LLM`, generated TS types.

**Make the agent good (before ~18 Dec):**
1. Memory checks 2 + 3 (guide 1D); `DataExport.memories`; `max_length` on `MemoryEntry`.
2. Real-model run of the flexible recipe.
3. `sources` from grounding; save `AgentTrace` to `runs/`; `config.py`; `ErrorResponse` handlers.
4. `tests/test_allergens.py` **first**, then `safety/allergens.py`. ← **in progress**
5. Hardening gaps (found 2026-12-17):
   - ~~**Chat history as context**~~ (done in Slice 4 step 6).
   - **Firestore rules:** `infra/firestore.rules` denying all client access (HANDOFF §9; file doesn't exist yet) + deploy them.
   - **Input limits:** `max_length` on `about_me` and the profile lists (they go into every prompt).
   - **Logging:** `logging.basicConfig` in `main.py` so the `agent_run` summary reaches Cloud Logging (before Step 2 check D).
6. `evals/` + runner; latency and cost per recipe.

**Slice 4** ([guides/slice4-library.md](guides/slice4-library.md), stubs in place, search `Slice 4, step`): ~~1 Saved list~~ (done 2026-12-17; saved path untested with data) → ~~2 memories routes~~ (done 2026-12-17; `/docs` check pending) → ~~3 Clear session~~ (Claude wrote it 2026-12-17; `/docs` check pending) → ~~4 clear history / delete profile~~ (Claude wrote it 2026-12-18; checked on a throwaway uid) → ~~5 export~~ (done 2026-12-18; `/docs` check pending) → ~~6 chat history + `recipe-tweaks`~~ (done 2026-12-18; routing checked with the real model, `/docs` chat check + near-miss pending) → ~~7 frontend~~ (Claude, 2026-12-18; builds, browser checks in [learning/library-pages.md](learning/library-pages.md) pending) → 8 **user:** grant `roles/firebaseauth.admin` to the Cloud Run SA (already added to `infra/setup.sh`) + redeploy.

Then Slice 5 (HANDOFF §11).

**First priority after the pilot: chat history as ADK session turns.** Replace history-in-the-system-prompt (step 6) with `append_event` of each earlier message (`author="user"` / `"food_agent"`) into the per-request session before `run_async`; `render_history` becomes a per-message renderer, `instruction()` drops the block. Why: user text keeps the user role (less injection weight); long, odd pilot chats shouldn't degrade the agent. Also review there: is 6 messages enough, should older turns be summarised. VERIFY the `Event`/`append_event` API first. Check against pilot transcripts. **User's learning exercise:** they write it from the ADK docs; Claude gives no step-by-step stubs or exact lines, only answers questions and reviews.

**Later:** open questions in `api-contract.md`; retention-feature data check; router walkthrough; Agent Platform after the pilot.

## Teaching notes
Understood: HTTP + JSON between two programs; Pydantic → OpenAPI → TS; model-class roles and request whitelists; FastAPI mechanics; read-time migrations. Not tried: VS Code debugger. Pending quiz on `chat.py` (request body vs stored message; why no `role`).

## Decisions (not in HANDOFF; older ones in the archives)
| Decision | Why |
|---|---|
| Saved-page search/filters client-side | No full-text search in Firestore |
| Unit tests in `tests/unit/` mirroring `app/`; `--import-mode=importlib` | User's choice |
| Agent reply = plain union (`anyOf`); API `MessageContent` keeps its discriminator | Gemini rejects `oneOf` + discriminator |
| Claude writes the frontend + explainer in `learning/`; backend user-written | Behind schedule |
| Real `verify_id_token`; `DEV_AUTH=true` (local only) → `dev-user`; CORS from `CORS_ORIGINS` | `/docs` + curl locally |
| `Recipe.sources` system-owned (`Main` clears what the LLM writes) | LLM invented URLs |
| Old Firestore shapes upgraded on read (`mode="before"` validators) | No migration scripts yet |
| A profile existing = onboarding done; `put_profile` just writes | Simplest |
| Single-page onboarding; `/onboarding` pre-fills and doubles as "Edit profile" until Slice 4 | Time |
| `user_state` and `user_features` both from one reducer `RecipeUserState.apply` | Route and rebuild can't disagree |
| Event written before `user_state`; rebuild awaited in the request | Log is the truth; Cloud Run throttles CPU after response |
| Events at `users/{uid}/events` (not top-level); pooled via `collection_group("events")`; `list_events` orders by `ts` in Firestore | Per-user reads/deletes, no composite index; same pooled export for training |
| `GET /chats/{id}` refreshes each recipe message's `user_state` | Messages hold a generation-time copy |
| Saved list: Firestore filters `user_state.saved`, Python sorts by `saved_at`; no pagination for the pilot | Avoids a composite index; dozens of recipes per user |
| Chat history → session state `chat_history` → `instruction()`; last 6 messages, latest recipe in full, older as a title line | Same path as the profile; token cost bounded. **Pilot-only**: move to session turns first thing after the pilot (see Next steps) |
| `parent_recipe_id` set by code (= latest recipe in the chat when `recipe-tweaks` loaded), never by the LLM | LLM-filled ids could be wrong or invented |
| Delete profile order: events + features → `users/{uid}` (`recursive_delete`) → Auth user last | A failure stays retryable by the user |
| Memory notes via `GET /profile/memories`, `DELETE /profile/memories/{id}` | Profile page "What the assistant remembers" |
| Prompt injection: no filter for the pilot; defence is the design (safety checks in code, tools scoped to the user's own data, `uid` from the token, `sources` system-owned). Model Armor after the pilot | Worst case is an odd recipe for that user only; Model Armor is paid |

## Log (last 3)
- **2026-12-24 (evening):** Slice 5 step 5 frontend (Claude): counter in `NavBar` (`GET /me`, lowered by `done`), `ApiError` + friendly text by `code` in `lib/api.ts` (all pages use `errorText`), Send disabled at 0 with reset time, 1000-char `maxLength`, `error.tsx` / `global-error.tsx` / `not-found.tsx`, `manifest.ts` + PNG icons + iPhone meta tags; explainer [learning/pilot-polish.md](learning/pilot-polish.md). `pnpm build` passes; manifest / icons / 404 checked locally. Signed-in browser + phone checks not done.
- **2026-12-24 (later):** Real-server check of Slice 5 steps 1–3 (local, `DAILY_LIMIT=2`, real Gemini + Firestore, `dev-user`): `usage_remaining` 1 → 0, third send 429 + Retry-After in the agreed shape, unknown chat 404 without using a message, `/me` 2/2; two `runs` docs with the same `chat_id` and `cost_usd` (~$0.064 each); `regenerate` on the first recipe; `agent_run` lines with no user text; export includes `runs`; `search_queries` filled (the §6 gap didn't show). Then step 0 (Claude): `test_api.py` contract → `/health` + memory routes, 501 stub tests deleted, `chat_id=None` in both test fakes, contract doc `/health`; 111 pass. Not done: the `DELETE /profile/activity` check (it would wipe dev-user's history).
- **2026-12-24:** Slice 5 step 3 guide rewritten: plain-English walkthrough (what happens on Send today, what 3a–3d change) paired with per-part requirements lists and code links; function-map links fixed. Then 3a (user: `chat_id`/`cost_usd` on `AgentTrace`, passed down) and 3b (Claude, at the user's request: `cost_usd` body in `config.py`, set at the end of `build_trace`; check gives 0.042, unknown model → `None`). 3d (Claude, at the user's request: `regenerate` on the parent in `handle_message`; checked with fakes: tweak → `regenerate` on `r1` + impression; no tweak, deleted parent, or no `EventRepo` → impression only). `test_feedback_flow.py` fake still needs `chat_id=None` (3a item 5).
- **2026-12-21:** Slice 5 step 2 code complete. User: `use_generation` (2c), `delete_profile` usage. Claude, at the user's request: 2e error handlers (`errors.py`, installed in `main.py`), 2a (`DAILY_LIMIT` from `config.py`), 2d (`send_message` takes `UseGeneration`, `done` carries the real count, `get_me` real usage), leftover imports. Checked with fakes (2 sends → 1, 0 left; 3rd → 429 + Retry-After; unknown chat → 404, count unchanged; `/me` matches). Real-server check (guide 2e list) not yet run.
- **2026-12-20:** Slice 5 stubs: plain-English docstrings (goal, caller, in, out) on every function still to write or change, plus a function map in [guides/slice5-pilot-ready.md](../guides/slice5-pilot-ready.md). `UsageRepo` wired into `lifespan` + `deps.py`; `config.py` moved from `routers/` to `app/`. Then Claude wrote all of `firebase.py` for this slice (`UsageRepo`, runs on `EventRepo`), checked against real Firestore with a throwaway uid. Next (user): 2a import in `main.py`, then `use_generation` (2c).
- **2026-12-20:** Slice 5 step 1: `app/logging_setup.py` (JSON on Cloud Run, text locally, uvicorn errors included), `agent_run` summary without user content, one `request_id` per request, dropped connections logged as `disconnected`. Not yet checked with a real message or deployed.
- **2026-12-18:** Planned Slice 5 and monitoring: [guides/monitoring-plan.md](../guides/monitoring-plan.md) (3 layers, groundwork, open questions); HANDOFF §10a + §10 trend tracking; Slice 5 row updated.
- **2026-12-18:** Condensed HANDOFF.md and progress.md (full copies in `archive/*-to-2026-12-18.md`).
- **2026-12-18:** Slice 4 code complete. Claude restored `EventRepo.delete_all` / `ProfileRepo.delete_user` (were back to stubs in the working copy), wrote step 7 frontend (`/saved`, `/recipes/[id]` with Suspense, `/profile`, Clear session, `NavBar` with saved count, `useSignedIn`, `lib/api.ts` Slice 4 calls) + [learning/library-pages.md](learning/library-pages.md), added `firebaseauth.admin` to `infra/setup.sh`. `pnpm build` passes; 103 tests pass (4 stale `test_api.py`).
- **2026-12-18:** Slice 4 step 6 wired: user wrote the 6a–6c wiring + a first `render_history`; Claude fixed `render_history` (last n not first n, `"\n\n"` join, recipe blocks), wrote `latest_recipe_id`, made the instruction block conditional, did 6d (`parent_recipe_id`), updated two test fakes. 103 pass (4 stale `test_api.py`). Real-model check: "make it spicier" after a recipe → `recipe-tweaks`, same dish, spice none → medium.
- **2026-12-18:** Slice 4 step 6: simple `recipe-tweaks/SKILL.md` written by Claude at the user's request (was a copy of recipe-creation); placeholder, user will refine. Agent tests pass (21).
- **2026-12-20:** Wrote the Slice 5 guide ([guides/slice5-pilot-ready.md](guides/slice5-pilot-ready.md)), then added plain-English descriptions of all seven features (its §0); no code changed.
