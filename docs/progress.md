# Progress

HANDOFF.md is the **spec**; this file is the **state**. History, full wording and older decisions: [archive/progress-to-2026-12-18.md](archive/progress-to-2026-12-18.md) (and earlier archives).

**For Claude:** read Status + Next steps first. After each piece of work: one-line dated Log entry (keep 3; older go to the archive), refresh Status / Next steps, add decisions. Keep it short: nothing that lives in HANDOFF, guides or code.

## Status (2026-12-18, committed up to `a2bba52`)
- **Backend live** on Cloud Run: `https://food-app-backend-277585231666.europe-west2.run.app` (rev `00002`, env `infra/cloudrun-env.yaml`). Frontend URL `https://food-app-web--numeric-drummer-515122-g4.europe-west4.hosted.app` and backend `/health` both answered 200 on 2026-12-20; the phone test (Step 2 D) isn't recorded as done.
- **Code done:** Slices 1–4 (streaming chat, profile + memory, feedback + events, library + tweaks + clear / export / delete). Browser and `/docs` checks for Slices 2–4 still pending.
- **Tests:** 111 pass (2026-12-24).
- **Not started:** `safety/allergens.py`, evals, Firestore rules.
- **Loose ends:** `scratch/try_main.py:39` top-level `await`; repo cleanup (committed `__pycache__`, `backend/__init__.py`, root `scratch.py`); stray `...` in `ProfileRepo.add_memory`, unused `aggregate_to_doc`, placeholder `routers/memories.py`.
- **Local env:** Norton needs the CA bundle ([learning/gcp-setup-cheatsheet.md](learning/gcp-setup-cheatsheet.md)); OneDrive needs `UV_LINK_MODE=copy` (on "Access is denied", delete `.venv` and resync).

## Next steps
0. **Email sign-in (user):** review [frontend/components/SignIn.tsx](../frontend/components/SignIn.tsx) (provider is enabled; tested 2026-12-27), push → App Hosting ([learning/email-sign-in.md](learning/email-sign-in.md) "How to check it").
1. **Step 2 deploy** ([guides/step2c-deploy.md](guides/step2c-deploy.md)): B4 `/healthz` → `/health` + tests + redeploy → C1 URL in `apphosting.yaml` → C2 App Hosting `food-app-web` → C3 authorized domains + `CORS_ORIGINS` → D phone test + Firestore / logs / Trace check. Logging is configured (Slice 5 step 1), so redeploy before D.
2. **Slice 4 step 8 (user):** grant `roles/firebaseauth.admin` to the Cloud Run SA (already in `infra/setup.sh`) + redeploy.
3. **Browser / `/docs` checks:** Slice 2 (+ step 6, profile changes recipe), Slice 3 buttons ([learning/recipe-buttons.md](learning/recipe-buttons.md)), Slice 4 pages ([learning/library-pages.md](learning/library-pages.md)), tweak near-miss. Then tap through in production.
4. **Safety + agent quality (before pilot):**
   - `tests/test_allergens.py` **first**, then `safety/allergens.py`. ← **in progress**
   - `infra/firestore.rules` denying all client access + deploy.
   - `max_length` on `about_me`, profile lists, `MemoryEntry`; `DataExport.memories`.
   - Memory checks 2 + 3 (guide 1D); real-model run of the flexible recipe.
   - `sources` from grounding; `config.py`; `ErrorResponse` handlers.
   - `evals/` + runner; latency and cost per recipe; JSONL trend rows (+ optional LLM-judge score).
5. **Slice 1 leftovers:** `GET /chats` + sidebar, `MOCK_LLM`, generated TS types.
6. **Slice 5** ← **today**: [guides/slice5-pilot-ready.md](guides/slice5-pilot-ready.md) (steps 0–7; includes the groundwork of item 7). Backend: user; frontend (step 5): Claude. Steps 1–3 done and checked on a local real server; step 0 done (111 tests green); step 5 frontend code done. Next: step 4 deploy backend, then push frontend, then step 5 browser + phone checks ([learning/pilot-polish.md](learning/pilot-polish.md)). **Step 7 is the gate before inviting pilots** (allergen checker, evals, rules: item 4).
7. **Monitoring minimum (HANDOFF §10a, before pilot)** ([guides/monitoring-plan.md](guides/monitoring-plan.md)): groundwork checklist there (`chat_id` + `runs/`, runs in export + clear history, price table, `regenerate` event, JSONL eval rows, pilot notice). **Next: decide what to measure** (open questions), then turn the plan into a step-by-step guide.

**First priority after the pilot: chat history as ADK session turns.** Replace history-in-the-system-prompt with `append_event` of each earlier message (`author="user"` / `"food_agent"`) before `run_async`; `render_history` becomes per-message, `instruction()` drops the block. Why: user text keeps the user role (less injection weight). Also review: 6 messages enough? summarise older turns? VERIFY the `Event` / `append_event` API. **User's learning exercise:** they write it from the ADK docs; Claude only answers questions and reviews (no stubs or exact lines).

**Later:** open questions in `api-contract.md`; retention-feature data check; router walkthrough.

## Teaching notes
Understood: HTTP + JSON between two programs; Pydantic → OpenAPI → TS; model-class roles and request whitelists; FastAPI mechanics; read-time migrations. Not tried: VS Code debugger. Pending quiz on `chat.py` (request body vs stored message; why no `role`).

## Decisions (not in HANDOFF; older ones in the archives)
| Decision | Why |
|---|---|
| Claude writes the frontend + explainer in `learning/`; backend user-written | Behind schedule |
| Unit tests in `tests/unit/` mirroring `app/`; `--import-mode=importlib` | User's choice |
| Real `verify_id_token`; `DEV_AUTH=true` (local only) → `dev-user`; CORS from `CORS_ORIGINS` | `/docs` + curl locally |
| Old Firestore shapes upgraded on read (`mode="before"` validators) | No migration scripts yet |
| A profile existing = onboarding done; single-page onboarding doubles as "Edit profile" | Time |
| `user_state` and `user_features` both from one reducer `RecipeUserState.apply` | Route and rebuild can't disagree |
| Event written before `user_state`; rebuild awaited in the request | Log is the truth; Cloud Run throttles CPU after response |
| Events ordered by `ts` in Firestore; saved list filters `user_state.saved`, Python sorts; no pagination | No composite indexes; dozens of items per user |
| `GET /chats/{id}` refreshes each recipe message's `user_state` | Messages hold a generation-time copy |
| Saved-page search / filters client-side | No full-text search in Firestore |
| Chat history → session state `chat_history` → `instruction()`; last 6 messages, latest recipe in full, older as titles. **Pilot-only** | Same path as the profile; bounded tokens |
| `parent_recipe_id` set by code (latest recipe in the chat when `recipe-tweaks` loaded), never the LLM | LLM ids could be invented |
| Delete profile order: events + features → `users/{uid}` (`recursive_delete`) → Auth user last | Failure stays retryable |
| Memory notes via `GET /profile/memories`, `DELETE /profile/memories/{id}` | Profile page |
| Monitoring = 3 layers (telemetry, evals, LLM judging chat logs); Google-only, no third-party tracing; minimum (cost + success) before the pilot; pilots told about chat analysis beforehand | User's choice; data already in `AgentTrace` + events |
| `runs/` included in export and deleted by Clear activity history | Holds user text (HANDOFF §9) |
| Rate limit counts every message (text replies too) | Each is a Gemini call |
| Email + password sign-in alongside Google (no phone/SMS); frontend only, backend unchanged | Tester without a Google account; free, no SMS cost or fraud risk |
| Prompt injection: no filter for the pilot; defence is the design (checks in code, tools scoped to own data, `uid` from token, system-owned `sources`). Model Armor after the pilot | Worst case affects only that user; Model Armor is paid |

## Log (last 3)
- **2026-12-27:** Claude, at the user's request: email + password sign-in ([frontend/components/SignIn.tsx](../frontend/components/SignIn.tsx): sign in / create account / forgot password, friendly Firebase error text); profile shows phone/email fallback; HANDOFF §3/§8/§12 updated; explainer [learning/email-sign-in.md](learning/email-sign-in.md). `tsc` + `pnpm build` pass. Tested: Firebase REST (sign-up, duplicate, wrong/weak password), prod `/me` with an email-user token (200, `profile: null`), headless Edge at 375px against local servers (errors, reset notice, create → onboarding, session survives reload); test users deleted. Google popup not re-tested (unchanged call).
- **2026-12-24 (evening):** Slice 5 step 5 frontend (Claude): counter in `NavBar` (`GET /me`, lowered by `done`), `ApiError` + friendly text by `code` in `lib/api.ts` (all pages use `errorText`), Send disabled at 0 with reset time, 1000-char `maxLength`, `error.tsx` / `global-error.tsx` / `not-found.tsx`, `manifest.ts` + PNG icons + iPhone meta tags; explainer [learning/pilot-polish.md](learning/pilot-polish.md). `pnpm build` passes; manifest / icons / 404 checked locally. Signed-in browser + phone checks not done.
- **2026-12-24 (later):** Real-server check of Slice 5 steps 1–3 (local, `DAILY_LIMIT=2`, real Gemini + Firestore, `dev-user`): `usage_remaining` 1 → 0, third send 429 + Retry-After in the agreed shape, unknown chat 404 without using a message, `/me` 2/2; two `runs` docs with the same `chat_id` and `cost_usd` (~$0.064 each); `regenerate` on the first recipe; `agent_run` lines with no user text; export includes `runs`; `search_queries` filled (the §6 gap didn't show). Then step 0 (Claude): `test_api.py` contract → `/health` + memory routes, 501 stub tests deleted, `chat_id=None` in both test fakes, contract doc `/health`; 111 pass. Not done: the `DELETE /profile/activity` check (it would wipe dev-user's history).
