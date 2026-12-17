# Progress

HANDOFF.md is the **spec**; this file is the **state**. History, older decisions and measurements: [archive/progress-to-2026-12-15.md](archive/progress-to-2026-12-15.md), [archive/progress-to-2026-12-12.md](archive/progress-to-2026-12-12.md).

**For Claude:** read Status + Next steps first. After each piece of work: one-line dated Log entry (keep 3; older go to the archive), refresh status/next steps, add decisions. Keep it short: nothing that lives in HANDOFF, guides or code.

## Status (2026-12-15, committed up to `8c3a64b`)
- **Backend live** on Cloud Run: `https://food-app-backend-277585231666.europe-west2.run.app` (rev `00002`, env `infra/cloudrun-env.yaml`). Frontend not deployed.
- **Done:** minimal agent + API wiring; Slice 1 streaming (recipe ≈ 39 s, text ≈ 5 s); memory tools + `build_profile_context()`; flexible recipe (code); Slice 2 code (routes + onboarding form + `/me` redirect).
- **Slice 3 backend done** (Claude, steps 1–7, loose TDD): reducer, `EventRepo`, events/impressions, `features.rebuild`, routes, heuristics, features summary in the prompt. Not yet checked against real Firestore (guide §5 checks).
- **Tests:** 94 pass, 4 stale in `test_api.py` (fixed by B4).
- **Not started:** `config.py`, `safety/`, evals.

**Loose ends:** `scratch/try_main.py:39` top-level `await`; no `logging.basicConfig` in `main.py` (`agent_run` summary never prints); `handle_message` sends no chat history (Slice 4); repo cleanup (committed `__pycache__`, `backend/__init__.py`, root `scratch.py`); stray `...` in `ProfileRepo.add_memory`, unused `aggregate_to_doc`, placeholder `routers/memories.py`.
**Local env:** Norton needs the CA bundle (see [learning/gcp-setup-cheatsheet.md](learning/gcp-setup-cheatsheet.md)); OneDrive needs `UV_LINK_MODE=copy` (if "Access is denied", delete `.venv` and resync).

## Next steps
**Step 2 deploy** ([guides/step2c-deploy.md](guides/step2c-deploy.md)): B4 `/healthz` → `/health` + tests + redeploy → C1 URL in `apphosting.yaml` → C2 App Hosting `food-app-web` → C3 authorized domains + `CORS_ORIGINS` → D phone test + Firestore/logs/Trace check.

**Slice 2** ([guides/slice2-profile.md](guides/slice2-profile.md)): browser try-out, step 6 (profile changes recipe), deploy.
**Slice 3** ([guides/slice3-feedback-and-events.md](guides/slice3-feedback-and-events.md)): user runs the §5/§7 checks in `/docs` + Firestore console; Claude does step 8 (card buttons); step 9 redeploy.
**Events per user** ([guides/events-per-user.md](guides/events-per-user.md)): code + docs done; user deletes old top-level `events` + `user_features/dev-user` in the console, then the §4 checks.
**Slice 1 leftovers:** `GET /chats` + sidebar, `MOCK_LLM`, generated TS types.

**Make the agent good (before ~18 Dec):**
1. Memory checks 2 + 3 (guide 1D); `DataExport.memories`; `max_length` on `MemoryEntry`.
2. Real-model run of the flexible recipe.
3. `sources` from grounding; save `AgentTrace` to `runs/`; `config.py`; `ErrorResponse` handlers.
4. `tests/test_allergens.py` **first**, then `safety/allergens.py`.
5. `evals/` + runner; latency and cost per recipe.

Then Slices 4–5 (HANDOFF §11). **Later:** open questions in `api-contract.md`; retention-feature data check; router walkthrough; Agent Platform after the pilot.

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

## Log (last 3)
- **2026-12-17:** Event log moved to `users/{uid}/events` ([guides/events-per-user.md](guides/events-per-user.md)): `EventRepo` changed by user; docstrings, HANDOFF §5, feedback-flow.md, Slice 3 guide updated by Claude. Tests: 94 pass, same 4 stale `test_api.py`.
- **2026-12-15:** Slice 3 backend steps 1–7 written by Claude (at user's request) test-first; new `tests/unit/test_feedback_flow.py` (record_action, impression, routes with fake repos).
- **2026-12-15:** progress.md condensed again; previous version in `archive/progress-to-2026-12-15.md`.
