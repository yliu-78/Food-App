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
   - **Chat history as context:** `handle_message` loads the last few messages and passes them to the agent (moved up from Slice 4; tweaks need it).
   - **Firestore rules:** `infra/firestore.rules` denying all client access (HANDOFF §9; file doesn't exist yet) + deploy them.
   - **Input limits:** `max_length` on `about_me` and the profile lists (they go into every prompt).
   - **Logging:** `logging.basicConfig` in `main.py` so the `agent_run` summary reaches Cloud Logging (before Step 2 check D).
6. `evals/` + runner; latency and cost per recipe.

**Slice 4** ([guides/slice4-library.md](guides/slice4-library.md), stubs in place, search `Slice 4, step`): ~~1 Saved list~~ (done 2026-12-17; saved path untested with data) → ~~2 memories routes~~ (done 2026-12-17; `/docs` check pending) → ~~3 Clear session~~ (Claude wrote it 2026-12-17; `/docs` check pending) → ~~4 clear history / delete profile~~ (Claude wrote it 2026-12-18; checked on a throwaway uid) → 5 export → 6 chat history + `recipe-tweaks` skill (covers item 5's "chat history as context") → 7 frontend (Claude) → 8 IAM role `firebaseauth.admin` + redeploy.

Then Slice 5 (HANDOFF §11). **Later:** open questions in `api-contract.md`; retention-feature data check; router walkthrough; Agent Platform after the pilot.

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
| Chat history → session state `chat_history` → `instruction()`; last 6 messages, latest recipe in full, older as a title line | Same path as the profile; token cost bounded |
| `parent_recipe_id` set by code (= latest recipe in the chat when `recipe-tweaks` loaded), never by the LLM | LLM-filled ids could be wrong or invented |
| Delete profile order: events + features → `users/{uid}` (`recursive_delete`) → Auth user last | A failure stays retryable by the user |
| Memory notes via `GET /profile/memories`, `DELETE /profile/memories/{id}` | Profile page "What the assistant remembers" |
| Prompt injection: no filter for the pilot; defence is the design (safety checks in code, tools scoped to the user's own data, `uid` from the token, `sources` system-owned). Model Armor after the pilot | Worst case is an odd recipe for that user only; Model Armor is paid |

## Log (last 3)
- **2026-12-18:** Slice 4 step 4 written by Claude at the user's request: `EventRepo.delete_all`, `ProfileRepo.delete_user` (`recursive_delete`), `auth.delete_auth_user` (`asyncio.to_thread`), routes `DELETE /profile/activity` + `DELETE /profile`. Checked against Firestore on a throwaway uid. Tests unchanged (95 pass).
- **2026-12-17:** Slice 4 step 3 written by Claude at the user's request: `ChatRepo.clear_chat` (saved recipes → `chat_id: None`, unsaved deleted, `recursive_delete` on messages, `recipe_count` reset) + `POST /chats/{id}/clear` route. Tests unchanged (95 pass).
- **2026-12-17:** Slice 4 step 2: `GET /profile/memories` + `DELETE /profile/memories/{id}` (404 detail set to the contract's `not_found`). Tests: 95 pass, 4 stale `test_api.py`, 6 `test_chat_history` pending (step 6).
