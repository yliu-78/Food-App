# Progress

HANDOFF.md is the **spec**; this file is the **state**. History, full wording and older decisions: [archive/progress-to-2026-12-18.md](archive/progress-to-2026-12-18.md) (and earlier archives).

**For Claude:** read Status + Next steps first. After each piece of work: one-line dated Log entry (keep 3; older go to the archive), refresh Status / Next steps, add decisions. Keep it short: nothing that lives in HANDOFF, guides or code.

## Status (2026-12-18, committed up to `a2bba52`)
- **Backend live** on Cloud Run: `https://food-app-backend-277585231666.europe-west2.run.app` (rev `00002`, env `infra/cloudrun-env.yaml`). Frontend URL `https://food-app-web--numeric-drummer-515122-g4.europe-west4.hosted.app` and backend `/health` both answered 200 on 2026-12-20; the phone test (Step 2 D) isn't recorded as done.
- **Code done:** Slices 1–4 (streaming chat, profile + memory, feedback + events, library + tweaks + clear / export / delete). Browser and `/docs` checks for Slices 2–4 still pending.
- **Tests:** 113 pass (2026-12-27).
- **Not started:** `safety/allergens.py`, evals, Firestore rules.
- **Loose ends:** `scratch/try_main.py:39` top-level `await`; repo cleanup (committed `__pycache__`, `backend/__init__.py`, root `scratch.py`); stray `...` in `ProfileRepo.add_memory`, unused `aggregate_to_doc`, placeholder `routers/memories.py`.
- **Local env:** Norton needs the CA bundle ([learning/gcp-setup-cheatsheet.md](learning/gcp-setup-cheatsheet.md)); OneDrive needs `UV_LINK_MODE=copy` (on "Access is denied", delete `.venv` and resync).

## Next steps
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
7. **Monitoring (HANDOFF §10a, before pilot):** guide [guides/monitoring.md](guides/monitoring.md), steps 1–9. Minimum before pilots: 1 (`reply_kind`), 2 (`message_handled` line), 6–7 (eval checks + runner, which also covers item 4's evals). Report (4–5) and hand labels (8) in pilot week 1; judge (9) after. Still open: define "bias"; own judge vs Vertex evaluation service.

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
| Monitoring metrics: code-countable first (outcomes, allergen attempts, feedback per impression, recipe vs text, tools, grounding, variety, cost per saved recipe); LLM judge after the pilot, checked against ~30 hand labels; counts not percentages | ~10 pilots; a judge needs an answer key |
| Custom eval runner (`backend/evals/`), not `adk eval`; one `message_handled` log line per message; `reply_kind` on `AgentTrace` | Debuggable; checks are about recipe fields; no record said how a message ended |
| Prompt injection: no filter for the pilot; defence is the design (checks in code, tools scoped to own data, `uid` from token, system-owned `sources`). Model Armor after the pilot | Worst case affects only that user; Model Armor is paid |

## Log (last 3)
- **2026-12-27:** Claude: monitoring guide [guides/monitoring.md](guides/monitoring.md) (metrics table, `reply_kind`, `message_handled` line, weekly report, eval checks + runner + JSONL, hand labels, judge outline); monitoring-plan open questions → decisions; HANDOFF §10a updated.
- **2026-12-27:** Claude, at the user's request: guardrails guide [guides/guardrails.md](guides/guardrails.md) (proposed, not started) and explainer [learning/guardrails-and-gateways.md](learning/guardrails-and-gateways.md). Checked: no `safety_settings` or ADK guardrail callbacks in the backend today; google-genai 2.34 has the `SafetySetting` enums, `FinishReason.SAFETY` and `BlockedReason`. Then **step 1 done** (user first pass; Claude, at the user's request, fixed it: blocked branch saves + yields `MessageEvent` / `DoneEvent` and returns, `blocked` no longer reset by later events, all four `SAFETY_SETTINGS`; 2 new tests). 113 pass. Real blocked-reply check pending (guide step 7).
- **2026-12-26:** Claude, at the user's request: [backend/scripts/logs.py](../backend/scripts/logs.py) loads logs as Python objects. `load_runs` (Firestore `runs/`, sorted in Python, no index), `run_steps` (one row per ADK event), `adk_events` (real ADK `Event`s), `fetch_logs` (`gcloud logging read`, flattened) and `load_log_file` (JSON / JSONL exports). JSON-in-strings (`events`, the reply part), ISO strings and Unix floats → dicts / datetimes. Checked on real runs + Cloud Run logs; terminal summary via `uv run --project backend python -m backend.scripts.logs`.
