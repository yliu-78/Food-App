# Progress log

The running record of work on this project, so any new Claude Code session (or I) can pick up where the last one left off. HANDOFF.md is the **spec**; this file is the **state**.

**How to use it (for Claude):** read "Current status" and "Next steps" before starting work, plus the latest note in `docs/handovers/` (linked in Current status). At the end of each piece of work, add a dated entry at the top of the Log (newest first), update "Current status" and "Next steps", and add any decision to the Decisions table. Keep entries short: what changed, where, and anything surprising.

---

## Current status
- **Phase:** Steps 1 + 2 combined (see Next steps A–D). A (minimal agent) and B (API wiring) are done; **C (deploy) is half done**: the backend is live on Cloud Run, the frontend isn't deployed yet. Committed up to `69c01bc`.
- **▶ Step 2: what's left** (guide: [guides/step2c-deploy.md](guides/step2c-deploy.md), its checklist is current):
  1. **B4 follow-up** (user): rename `/healthz` → `/health` (Cloud Run reserves paths ending in `z`), fix the `auth.py` docstrings, update `test_api.py` + `api-contract.md`, redeploy.
  2. **C1:** Cloud Run URL into `frontend/apphosting.yaml` (still `TODO-paste-cloud-run-url`); commit + push.
  3. **C2:** create App Hosting backend `food-app-web` in the console (root `frontend`, branch `main`).
  4. **C3:** hosted.app domain → Firebase authorized domains + `CORS_ORIGINS`; `gcloud run services update`.
  5. **D:** phone test; check Firestore, logs, Cloud Trace (content redacted), Agent Platform dashboards. That closes Step 2.
- **Backend on Cloud Run** (2026-12-07): `https://food-app-backend-277585231666.europe-west2.run.app`, revision `00002`, service account `food-app-backend@…`, env from `infra/cloudrun-env.yaml`. Checked: `/openapi.json` 200, `POST /chats` 401 (no `DEV_AUTH` in prod).
- **Done:** Step 0 (mockups, models, stub routers, API contract, tests) committed in `89d7434`; `.gitignore`; `uv` working; `infra/setup.sh` run.
- **Repo cleanup to do:** `__pycache__/*.pyc` were committed before the `.gitignore` existed (`git rm -r --cached` them); delete the stray `backend/__init__.py`; `scratch.py` (root) is a throwaway probe.
- **Latest handover:** [handovers/2026-12-05-step2-wiring-and-frontend-skeleton.md](handovers/2026-12-05-step2-wiring-and-frontend-skeleton.md): read it first.
- **Step 2 wiring done (2026-12-05)** ([guide](guides/step2-api-wiring.md), user-written): `ChatRepo` in `app/databases/firebase.py`, `deps.py`, `POST /chats`, `GET /chats/{id}`, streaming `send_message`; real `auth.py` + CORS (Claude). Firebase attached to `numeric-drummer-515122-g4`. Tests deferred (the user will do them in bulk).
- **Frontend skeleton (2026-12-05, written by Claude):** `frontend/` (Next.js 16.5, React 19, Tailwind 4, Firebase JS SDK 13, pnpm 12), explained in [learning/frontend-skeleton.md](learning/frontend-skeleton.md). Works locally end to end with real Google sign-in (2026-12-06).
- **Memory system (item 13b, Task 1; part D, paused while Step 2 is finished), written by the user, Claude reviews/explains.** Guide (updated to the built architecture): [guides/step2b-memory-and-flexible-recipe.md](guides/step2b-memory-and-flexible-recipe.md) Task 1, which has ✅/🔧/⬜ per part.
  - **Architecture as built:** one Firestore doc per note at `users/{uid}/memories/{id}` = `MemoryEntry` (`id, order_num, section, content, created_at, last_updated, source`) in `app/models/memory.py` (`MAX_MEMORIES = 100`). At read time, `MemoryOperations.build_memory_doc(entries, uid)` in `app/agents/memory/utils.py` (moved from `databases/memory/` 2026-12-08) groups entries into `MemorySection`s → one `MemoryDoc` (never stored), and `MemoryOperations.convert_to_markdown` (an `isinstance` strategy: entry → `- [id] content`, section → `## name` + entries by `order_num`, doc → sections or "No memory notes yet.") renders what the agent sees. `ProfileRepo` in `app/databases/firebase.py`: `get_profile`, `list_memories`, `add_memory(uid, MemoryEntry)` (the caller builds id/timestamps/`order_num`), `delete_memory` → bool. `about_me` is on `UserProfile` + `ProfileUpdate`. Smoke test: `scratch/memory_smoke.py` (run from the repo root with `uv run --project backend python -m backend.scratch.memory_smoke`).
  - ~~Bug: `add_memory` didn't await `.set()`~~ fixed 2026-12-08; smoke test passes (`found 3/3`, deletes `True/False/False`). Remove the stray `...` line in `add_memory`.
  - **Live run works (2026-12-12):** via `fastapi dev` + `/docs`, the agent calls `remember` and notes land in `users/dev-user/memories`. Still to confirm from guide 1D: check 2 (a note changes a later recipe) and check 3 (an allergy is never stored).
  - **Seeing memory activity:** stored notes in the Firestore console (`users/{uid}/memories`); what the model read and did via a breakpoint in `Main.record_trace` (`trace.final_state["user_profile"]`, `trace.tool_calls`). Chat messages don't record tool calls. The `agent_run` summary line never prints because nothing configures logging: add `logging.basicConfig(level=logging.INFO)` to `main.py`.
  - **Next, in order:** (1) finish the 1D checks above; (2) `DataExport.memories` + `max_length` on `MemoryEntry.content`/`section`. ~~`profile_context.py`, `MemoryTools`, `build_food_agent(memory_tools)`, `Main` wiring, `## Memory` prompt rules~~ done 2026-12-11 (see Log).
  - **Deferred:** `routers/memories.py` is an unregistered placeholder (copied chat imports, `tags=["chats"]`); real `/profile/memories` routes are Slice 2. The agent path needs no router.
  - **Minor:** `aggregate_to_doc` is unused (raises on empty input, uses the first section's id); `aggregate_to_section` is inconsistent on empty input vs. no match; the smoke test stores "Allergic to peanuts" as a note (swap it for a non-allergy fact).
- **Flexible recipe (item 13b, guide Task 2) done in code (2026-12-12)**: `Step`/`RecipeNote`/`notes`, `message` (agent + API), `parent_recipe_id`, `recipe_to_markdown()` (see Log). **Left:** a real-model run of `scratch/try_main.py` to see steps with tips, `notes`, `message` and UK terms. One thing blocks that run (user's file):
  - `scratch/try_main.py:39` has a top-level `await main(...)` (an interactive-window cell): `SyntaxError` when run as a script.
- **Stale tests:** 3 in `tests/test_api.py` fail (`/healthz` → `/health`; stub tests for routes that are now real). Fix with the B4 follow-up.
- **Not started:** `config.py`, vocab lists, `safety/`, evals.

## Next steps

### ▶ NEXT TASK: Steps 1 + 2 combined (decided 2026-11-29): minimal agent → deploy skeleton → make the agent good
**A. Minimal agent, local**
1. ~~`uv add google-adk pydantic-settings firebase-admin`~~ done 2026-11-29 (ADK 2.15.1, google-genai 2.34.0). Still to do: `app/config.py` (replaces the `load_dotenv` in `scratch.py`).
2. **Grounding test, folded into A3/A4 (the user's choice, 2026-11-29):** check `AgentTrace.search_queries` / the events' `grounding_metadata` on the first real runs. Originally: one `google-genai` call, `gemini-3.5-flash` in `europe-west2`, Google Search tool + `Recipe` as response schema. Check (a) the JSON validates and (b) `grounding_metadata` has chunks. The result decides direct search vs `AgentTool` search (HANDOFF §6 step 3).
3. Bare `agents/food_agent/`: **works end to end (2026-11-30)** via `scratch/try_main.py`. Done: `prompts.py`, `tools.py` (empty `TOOL_POOL`), `recipe-creation/SKILL.md` draft, skill/tool-pool test, agent-side `RecipeReply | TextContent` reply union. **Still to do:** (a) `sources`: described as "leave empty" and cleared in `Main` (2026-12-12); still to do: fill it in `Main` from grounding chunks; (b) ~~per-field formatting rules in `Field(description=...)`~~ done 2026-12-12 (UK/metric, chip length); check on the next real run; (c) try it in `adk web`.
4. ~~Runner~~ `Main` in `app/main.py` done 2026-11-30: `run_agent(uid, text, profile) -> {"reply", "session", "trace"}`; one instance on `app.state.main`. Still to do: save traces to Firestore once `db.py` exists (`record_trace` only logs the summary for now).

**B. Wire the backend (Step 2).** Step-by-step guide: [docs/guides/step2-api-wiring.md](guides/step2-api-wiring.md). The user is doing it and Claude reviews.
5. ~~Real `auth.py`~~ done 2026-12-05 (`verify_id_token`, `DEV_AUTH` fallback). ~~Google provider + web app~~ done 2026-12-06; sign-in works locally.
6. ~~Minimal `db.py`~~ done (`app/databases/firebase.py` `ChatRepo`).
7. ~~Real `POST /chats` + `POST /chats/{id}/messages`~~ done (streaming SSE).
7b. ~~SSE progress chips + live thinking + rendered reply~~ done 2026-12-12 (see Log). Verified in a browser. Tweak chips need chat history sent to the agent (Slice 4). Left of Slice 1 per HANDOFF §11: `GET /chats` + sidebar, `MOCK_LLM`, generated TS types.
8. ~~CORS~~ done 2026-12-05 (`CORS_ORIGINS`). Still to do: `ErrorResponse` exception handlers in `main.py`.

**C. Deploy (Step 2)**
**Guide: [guides/step2c-deploy.md](guides/step2c-deploy.md)** (the user follows it; `frontend/apphosting.yaml` written by Claude).
9. ~~Dockerfile + `gcloud run deploy`~~ done 2026-12-07 (guide A–B). Left: the `/health` rename (B4 follow-up).
10. Bare Next.js: code done and ~~run locally~~ (2026-12-06). Left: deploy to Firebase App Hosting (guide C1–C3).
11. Sign in on a phone, get a recipe from production (guide D). **Closes Step 2.**

**D. Make the agent good (rest of Step 1). Must be done before pilot users (~18 Dec)**
12. `app/vocab/` lists + `tests/test_vocab.py`; `tests/test_allergens.py` **first**, then `safety/allergens.py` (pure function → `AllergenCheck`). The user may write parts; review.
13. `profile_context.py` (takes a `UserProfile` for now), wired into the agent. Include `about_me` and memory notes (HANDOFF §5 "Memory").
13b. **Flexible recipe + memory (decided 2026-12-05, HANDOFF §5, §6).** ~~Model changes: `Step` + `RecipeNote` + `notes` on `Recipe`, `message` on `RecipeReply`/`RecipeContent`, `parent_recipe_id` on `StoredRecipe`, markdown in `TextContent`, `recipe.py` docstring, `recipe-creation/SKILL.md`~~ done 2026-12-12 (real-model check left). `parent_recipe_id` is set once `recipe-tweaks` exists. Then `about_me` on `UserProfile`, `models/memory.py`, `remember`/`forget` tools + `MemoryRepo` (Slice 2), allergen checker scanning free text (with item 12), memory + free-text-ingredient evals (with item 14). Guide: [guides/step2b-memory-and-flexible-recipe.md](guides/step2b-memory-and-flexible-recipe.md) (written 2026-12-05; Task 1 updated to the user's built architecture). **Memory status: see the ▶ ACTIVE block in Current status.**
14. `evals/` + runner; write the measured latency and cost per recipe here.

### Later
1. The user answers the open questions at the bottom of `docs/api-contract.md`.
2. The user will list possible future retention features (streaks, notifications, digests…). Before the pilot, check each against the data model for anything that must be **recorded now** (e.g. timestamps, a profile timezone). Ask before adding paid or third-party services.
3. The user removes the email/password parts from mockup 1 (Google sign-in only).
4. Router walkthrough using `chats.py` as the worked example (the "how to read a route" guide at its top), when the user wants it.
5. **Agent Platform integration (after the pilot, low priority; decided 2026-12-06, in HANDOFF §11 "After the pilot").** Researched 2026-12-06:
   - **Monitoring:** the Step 2 Cloud Trace setup (deploy guide A3) is the foundation; whether the Agent Platform dashboards show a Cloud Run agent is checked in guide part D.
   - **Agent Registry + Agent Identity on Cloud Run:** `gcloud beta run deploy … --functional-type=agent --identity-type=agent-identity` auto-registers the service ([docs](https://docs.cloud.google.com/run/docs/ai/agent-platform-features)). **Preview**; both flags **can't be changed or unset** once set; the service gets a new principal (`principal://agents.global.org-<ORG_ID>.system.id.goog/…`) that does **not** inherit the service account's roles (re-grant Vertex/Firestore/Trace first, deploy with `--no-traffic`); needs `agentregistry` + `apphub` APIs and Agent Registry set up; the principal format implies the project must be in an **organization** (check `gcloud projects get-ancestors`). Region support for europe-west2 undocumented. A non-A2A agent is registered with name + type only, and the flag applies to the whole service (our REST API too), so it fits better once the agent is its own service (e.g. A2A), which is the §6 step 7 extension path.
   - **Agent Gateway + Model Armor:** govern an agent's calls to tools/other agents (MCP, A2A) and screen for prompt injection and data leakage. Little to govern today (one agent, Google Search only); revisit when tools/MCP arrive. New paid services: ask first (HANDOFF §13).

## Teaching notes (where the user's understanding is)
The user is a backend AI engineer learning fullstack (see "About me and how to work with me" in CLAUDE.md). As of 2026-11-21 they understand:
- The frontend and backend are two programs talking HTTP + JSON. The contract and Pydantic models define the shapes; FastAPI → `/openapi.json` → `openapi-typescript` → TS types.
- Why `models/` is a separate package: it's imported by routers, agents, db and safety alike.
- **Four roles of model classes:** request body (`FeedbackRequest`), response body (`RecipeUserState`, `ChatDetail`), stored-only document (`Event`, sent over the API only inside `DataExport`), and nested building block (`TextContent`, `Ingredient`). A class is "top-level" if it appears in a router signature (`body:` or `->`).
- Request models act as whitelists: `ProfileUpdate` vs `UserProfile`, so the client can't set server-owned fields.
- The full chat round trip: `GET /chats` → `POST /chats` → `POST /chats/{id}/messages` streaming status/message/done → `GET /chats/{id}` returning the history.
- FastAPI mechanics (2026-12-04), written up in [learning/fastapi-request-flow.md](learning/fastapi-request-flow.md): app vs uvicorn, startup + `lifespan`, where routes are registered, `/docs` sends real requests, how parameters are filled (path / body / `Depends`, nested + cached), `send_message` → `handle_message` as a plain call, generators + SSE, why routes return models (contract-first). Not yet tried: the VS Code debugger.
- Migrations (2026-11-22): Firestore stores each document in the shape it was written in; fix old shapes with read-time upgrades (`schema_version` + a `model_validator`) or a one-off re-runnable script. API renames use expand → migrate → contract, because old frontends stay in use after a deploy. Change models freely until pilot data exists.

**Pending quiz (the user asked to come back to it):** using `chat.py`:
1. When the user hits send, which class is the request body? (`SendMessageRequest`)
2. Which class is stored for each message? (`ChatMessage`)
3. Why does `SendMessageRequest` have no `role` field when `ChatMessage` does? (The server sets `role="user"` itself, since the client can't post as the assistant. This is the whitelist idea again.)

## Decisions
| Date | Decision | Why |
|---|---|---|
| 2026-11-21 | Google sign-in only (the mockup's email/password is out of scope) | Less to build; matches HANDOFF |
| 2026-11-21 | **Chat sessions** replace "single prompt + regenerate"; a tweak is the next message | The user's choice, from the user flow + mockups |
| 2026-12-06 | Agent Platform integration (Registry, Agent Identity, dashboards, Gateway/Model Armor) after the pilot, low priority | Cloud Run support is Preview and one-way, needs IAM re-grants and likely an organisation; little to govern with one agent and no MCP tools |
| 2026-12-06 | Pilot launch moved to ~18 Dec; code freeze from launch, feedback fixes after the holiday | ~13 Dec was too tight; the user is away from 18 Dec |
| 2026-11-21 | Restaurants deferred, but extensible via `mode`, a `kind` union and `ItemType` | MVP scope; mockups show "SOON" |
| 2026-11-21 | Data and privacy: export, clear activity history, delete profile | GDPR, real UK pilot users; in the mockups |
| 2026-11-21 | "Clear session" empties a chat (messages + unsaved recipes); it doesn't delete the chat | Matches the mockup confirm dialog |
| 2026-11-21 | Saved-page search and filters run client-side | No full-text search in Firestore; small data |
| 2026-11-21 | Wireframes = the `frontend-design/` mockups (no `docs/wireframes.md`) | Already done in another format |
| 2026-11-21 | Write stub routers in Step 0; models stay open to change until the routers are done | Endpoint needs shape the models; seeing both side by side helps the user learn |
| 2026-11-21 | SSE via FastAPI's native `fastapi.sse.EventSourceResponse` (FastAPI ≥ 0.135), not hand-rolled `StreamingResponse` | Built in; the `StreamEvent` union appears in OpenAPI with no workarounds |
| 2026-11-21 | `POST /chats/{id}/messages`: 404/429 are checked in dependencies **before** the stream opens; failures during generation are an in-stream `ErrorEvent` | Once a stream starts, the 200 status can't be changed |
| 2026-11-25 | LLM: `gemini-3.5-flash` on Vertex AI, location `europe-west2` (also works on `global`) | Probed live: stable, available in London; `gemini-2.5-flash` returns 404 for this project |
| 2026-11-21 | Until a route is implemented, it references models **by name only** (in its signature), never by field | The models are still changing; field changes then need no router edits |
| 2026-11-27 | **One ADK agent with skills** (`SkillToolset`), not a multi-agent system; replaces research→writer `SequentialAgent` | The user's choice; ADK now allows `output_schema` + tools and Search alongside other tools. Pending the grounding test |
| 2026-11-27 | ADK (`google-adk` 2.x) over LangChain/LangGraph | Gemini features (grounding metadata, combined tools) land there first; skills built in; already in the stack |
| 2026-11-29 | Steps 1 + 2 combined: minimal agent → deploy the skeleton → then vocab/safety/evals | "Deploy early": deployment issues show up before there's much code. The deployed build has no allergen check until part D; fine before pilot users arrive |
| 2026-11-29 | `config.py` (pydantic-settings) kept, written in A1 | Typed env vars (`"false"` is truthy as a string), fails at startup on missing values; needed once FastAPI/`MOCK_LLM`/Cloud Run arrive |
| 2026-11-29 | Profile store (`db.py`, `PUT /profile`) + `profile_context.py` built with the agent, not in Slice 2 | The user's choice: core functionality |
| 2026-11-29 | The profile reaches the agent via an instruction function + session state, never as a skill | Skills load only if the model picks them; allergy data must be in every call |
| 2026-11-30 | **Thin core + every capability as a skill** (incl. `recipe-creation`); tool pool in `tools.py` unlocked by skills; post-checks keyed on reply kind. Replaces "core recipe rules in the main instruction" (HANDOFF §6 step 2) | The user's choice: add features as folders (restaurants etc. later). Cost: ~1 extra model call per message for `load_skill`; measure in evals, fall back to moving the main skill into the core |
| 2026-11-30 | Sub-agents (`AgentTool`) for domains further from food, separate agents behind their own endpoints for features with their own UI entry, and a router once there are several agents: **all deferred past the MVP** (HANDOFF §6 step 7) | Only one agent in the MVP; rule recorded now so extensions follow it |
| 2026-11-30 | Routing evals (~5 prompts per skill, including near-misses) are part of the eval set | Skill selection fails silently and degrades as skills are added |
| 2026-11-30 | Unit tests live in `backend/tests/unit/`, mirroring `app/`; pytest runs with `--import-mode=importlib` | The user's choice: a base for unit testing; room for `tests/integration/` later |
| 2026-12-05 | **Memory layer (1b):** user-written `about_me` + agent-written memory notes (`users/{uid}/memories`, one fact per note, via always-on `remember`/`forget` tools), fed through `build_profile_context()`; visible/deletable on the profile page; never holds allergies/diets. Not Vertex AI Memory Bank | The user wants a free-flowing, long-term profile alongside the fixed fields. Separate notes can't be silently lost or distorted, and the user can see each one; own Firestore = no new paid service, easy deletion |
| 2026-12-05 | **Recipe = structured core + flexible slots** (`Step.text/tip`, titled markdown `notes`, a conversational `message`); the LLM never invents fields. Tweaks return a complete new recipe with `parent_recipe_id` + a `message` explaining the change. Allergen checker also scans the free text. Replaces "structured only, no free-form markdown" | The user wants tone, nuance, guidance and per-user formatting. Code still gets the fields it relies on; arbitrary LLM fields couldn't be rendered, typed or evaluated |
| 2026-12-04 | `docs/` layout: `progress.md` + `api-contract.md` at the top, build guides in `docs/guides/`, explainers and cheat sheets in `docs/learning/`, index in `docs/README.md`. "About me / how to work with me" moved to `CLAUDE.md` (HANDOFF points there) | The user's request: separate work from learning material; learning is the main goal, so explanations are kept as docs |
| 2026-12-04 | Firestore code lives in `app/databases/firebase.py` (+ a README on the layout), not `app/db.py` (moved from `app/firebase/db.py` 2026-12-05) | The user's choice |
| 2026-12-05 | Claude writes the frontend code; the user learns it afterwards from `docs/learning/` explainers (not step-by-step guides) | The user's choice: behind schedule, frontend is all new; backend stays user-written |
| 2026-12-05 | Auth: real `verify_id_token` always for requests with a token; `DEV_AUTH=true` (local `.env` only, never Cloud Run) makes token-less requests `dev-user`. CORS origins from `CORS_ORIGINS` (default `http://localhost:3000`) | `/docs` + curl keep working locally; the frontend always uses real auth |
| 2026-12-05 | `Main.run_agent` returns a dict `{"reply", "session", "trace"}`, not a tuple | The user's choice: the session is handy while debugging |
| 2026-12-05 | **Custom memory on Firestore** (not Memory Bank / Mem0 / Letta etc.): one `MemoryEntry` doc per note with a `section`; grouped into `MemorySection`/`MemoryDoc` and rendered to markdown only at read time. `MAX_MEMORIES = 100` | Pilot-scale notes fit whole in the prompt; no new paid/third-party service; easy export/deletion; nothing for the LLM to rewrite |
| 2026-12-12 | `Recipe.sources` is system-owned: its description tells the LLM to leave it empty, and `Main` discards whatever it writes (later: filled from grounding chunks) | The LLM invented URLs (`https://www.google.com`); links shown to users must come from real searches |
| 2026-12-12 | Old Firestore shapes are upgraded on read with `mode="before"` validators (first case: string `steps` → `Step`) | Dev runs already stored recipes in the old shape; no migration script needed at this scale |
| 2026-12-11 | Third memory tool `update_memory(memory_id, content)` alongside `remember`/`forget` | Changing a fact via forget + remember is two calls (can half-fail) and loses the note's id, position and `created_at` |
| 2026-12-12 | No separate logging system for memory activity. History comes later from saving each `AgentTrace` to `users/{uid}/runs/{request_id}` (item A4); the user-facing view is the Slice 2 profile page | Firestore already holds the notes; traces in `users/{uid}` stay deletable; logs keep only content-free summaries (HANDOFF §9) |
| 2026-12-05 | `ProfileRepo.add_memory` takes a full `MemoryEntry`; the caller (the tool, or a route later) builds id, timestamps and `order_num` | The user's design: the repo only stores |
| 2026-11-27 | **Observability is Google-only:** Cloud Logging + Cloud Trace (ADK OTel, from Step 2). No Langfuse/third-party tracing | The user's choice: built on GCP, no new vendor or data processor. Message content kept out of spans (allergy data, deletability) |

## Log

### 2026-12-12: Slice 1 streaming reviewed and verified in a browser (Claude)
- Real run in headless Edge at 375px (faked sign-in, `dev-user`): thinking visible at 6.5 s, recipe card at 39.5 s; a text-only answer took 5.4 s.
- Fixed: a dropped connection or failed Firestore save ended silently (now an error message: `handle_message`'s `try` covers saving, `sendMessage` throws if the stream ends without `done`/`error`); signing out left the chat on screen for the next user; `load_dotenv` fallback path (`except NameError`, `backend/.env`).
- **Gap:** `handle_message` sends the agent only the newest message, no chat history, so tweak chips ("Less garlic") and follow-ups don't know which recipe they refer to. Planned for Slice 4.

### 2026-12-12: Slice 1 streaming: live thinking + rendered recipe (by Claude at the user's request)
- Backend: `BuiltInPlanner(include_thoughts=True)` + `StreamingMode.SSE`; `Main.stream_agent` yields `ThinkingEvent` / `StatusEvent` (`progress_events()`), then the result dict; `run_agent` wraps it (same return shape). New `ThinkingEvent` model. Thoughts aren't stored with messages (they are in the trace events).
- Frontend: chat bubbles, `components/{RecipeCard,Markdown}.tsx`, collapsible thinking box, tweak chips; added `react-markdown`. Type check + build pass.
- Real run: first thought at 12 s, search 12.5 → 26.6 s (the biggest cost), recipe at 39 s.
- Note for part D: the allergen check won't cover thinking text.

### 2026-12-12: memory system's first live run
- The user ran the server (`fastapi dev`) and sent messages from `/docs`: the agent called `remember` and the notes appeared in Firestore. Guide 1D checks 2 and 3 not yet reported.
- Found: the `agent_run` log line is never printed (no logging config); `scratch/try_main.py` can't run as a script (top-level `await`) and has no memory tools. A brief "connection refused" on `/docs` was the server starting or reloading (OneDrive syncs can trigger `fastapi dev` reloads); it answered 200 straight after.
- Decided: no separate memory log (see Decisions).

### 2026-12-12: flexible recipe (Task 2) finished
- The user added `Step`, `RecipeNote`, `notes` and `message` (agent `RecipeReply` + API `RecipeContent`). Claude did the rest: `steps: list[Step]`, `parent_recipe_id` on `StoredRecipe`, UK/metric descriptions on `Ingredient.unit`/`equipment`, chip-length description on `suggested_tweaks`, docstrings (`Recipe`, `TextContent`, `RecipeContent`), SKILL.md (steps/tips/notes, summary vs message, memory → formatting, "every ingredient anywhere" check), `app/recipe_markdown.py` + tests, markdown output in `try_main.py`.
- Beyond the guide: a `mode="before"` validator upgrades old string `steps` on read (recipes already in Firestore from dev runs); `sources` is described as "always leave empty" and `Main.to_message_content` clears it until A3(a) fills it from grounding. Checked offline that google-genai still converts `AgentReply` to a Gemini schema.
- Suite: 45 pass, 3 stale `test_api.py` failures (B4 follow-up).

### 2026-12-11: memory wired into the agent (by Claude at the user's request)
- `app/profile_context.py` `build_profile_context(profile, entries, uid)`: pure; hard constraints, soft weights as likes/avoids, practical, fenced `about_me`, memory notes via `MemoryOperations`, existing + suggested section names. `SEED_SECTIONS` in `models/memory.py`. Tests: `tests/unit/test_profile_context.py` (8).
- `build_food_agent(memory_tools=None)`: memory tools always-on, after the `SkillToolset`. `Main(repo=None, profiles=None, sessions=None)`: with `profiles`, builds its own agent with `MemoryTools(profiles).as_tools()`; `load_profile_context(uid)` (parallel reads) replaces `DEV_PROFILE` (kept only for when there's no `ProfileRepo`). `lifespan` creates `app.state.profiles`. `## Memory` rules in `prompts.py`.
- Suite: 39 pass; the 3 `test_main.py` failures are fixed (`repo` optional); 3 stale `test_api.py` failures remain.

### 2026-12-11: memory tools written (TDD, by Claude at the user's request: short on time)
- `app/agents/memory/tools.py` `MemoryTools`: `remember`, `forget`, **`update_memory`** (new: rewords a note, keeps id/section/`order_num`/`created_at`), `as_tools()`. `add_memory` dropped from the tools (duplicated `remember`). Extras: trims input, reuses an existing section that differs only in case, a repeated fact returns the existing id, every repo error comes back as an error dict (never raises). `update_memory` reuses `list_memories` + `add_memory` (`.set()` overwrites), so `ProfileRepo` is unchanged.
- Tests first: `tests/unit/agents/test_memory_tools.py` (requirements R1–A2 in its docstring, `FakeRepo`, 15 tests, all pass). Also checks the model-facing schema: ADK 2.x puts it in `FunctionDeclaration.parameters_json_schema`, and `tool_context` is absent.
- Full suite: 28 pass, 6 pre-existing failures (`/healthz` rename, `Main(repo)` not optional yet).

### 2026-12-08: memory smoke test passes; Norton blocks Python's Google clients too
- The user added the missing `await` in `ProfileRepo.add_memory`; `scratch/memory_smoke.py` now writes, lists (round trip equal) and deletes correctly. `MemoryOperations` moved to `app/agents/memory/utils.py` (nothing imported the old path).
- **Surprise:** the smoke test **hung**. Norton's HTTPS re-signing (see 2026-12-07) breaks Python's Google clients as well, in two places: gRPC (Firestore) retries forever, and `requests` fails while fetching the ADC access token. Fix: point `GRPC_DEFAULT_SSL_ROOTS_FILE_PATH`, `REQUESTS_CA_BUNDLE` and `SSL_CERT_FILE` at the existing `%USERPROFILE%\.gcloud-ca\ca-bundle.pem`. Set per run so far; making them permanent with `setx` is for the user to do. Written up in [learning/gcp-setup-cheatsheet.md](learning/gcp-setup-cheatsheet.md) (Norton section). Local only: Cloud Run is unaffected.

### 2026-12-08: Step 2 docs aligned
- Ticked off what's done in the `step2-api-wiring.md` and `step2c-deploy.md` checklists (wiring: all but tests, deferred; deploy: A1–B4) and added status lines to both. Added the B4 follow-up (`/health` rename, with every file it touches) to the deploy guide, plus PowerShell notes (backtick line endings, `curl.exe`). The user redeployed once (revision `00002`).
- progress.md: Step 2's remaining work is one list in Current status; HANDOFF §11 Step 2 has a status line.

### 2026-12-07: backend deployed to Cloud Run
- Claude ran the B2 deploy at the user's request. Service URL: `https://food-app-backend-277585231666.europe-west2.run.app`. Checks: `/docs` and `/openapi.json` return 200; `POST /chats` returns 401 `{"detail":"unauthenticated"}` (so `DEV_AUTH`/`.env` didn't ship).
- **Blocker found and fixed: Norton Antivirus HTTPS scanning.** gcloud failed with `CERTIFICATE_VERIFY_FAILED` (plus a misleading "run gcloud auth login"). Norton re-signs TLS with its own root; Windows trusts it, but gcloud's bundled Python doesn't. Fix: `%USERPROFILE%\.gcloud-ca\ca-bundle.pem` = gcloud's certifi bundle + the Norton root, set as `core/custom_ca_certs_file`. Other Python tools (uv, pip, `requests`) may hit the same issue.
- Two Cloud Run gotchas added to the guide (B3/B4): `/healthz` is answered with 404 by Google's front end (paths ending in `z` are reserved), so the route should become `/health`; a POST with no body gets 411 (send `-d '{}'`). Also a note on bash `\` vs PowerShell backtick continuation.

### 2026-12-06: Firebase Auth enabled, local sign-in works
- Sign-in failed with `auth/configuration-not-found`: the Firebase web config was right, but Authentication had never been initialised for the project. Confirmed by calling the Identity Toolkit REST API directly with the web API key (`CONFIGURATION_NOT_FOUND`). Fixed in the console; the console menu no longer has a "Build" group, so the doc now gives the direct URL. Troubleshooting row added to [learning/frontend-skeleton.md](learning/frontend-skeleton.md) §9.
- Google sign-in works locally. Step 2 is **not** closed: the local prompt → recipe check and all of part C (deploy) remain.
- The user confirmed the local round trip (sign in → prompt → recipe) works.
- Wrote [guides/step2c-deploy.md](guides/step2c-deploy.md) (part C, checked against current docs) and `frontend/apphosting.yaml` (values from `.env.local`; `NEXT_PUBLIC_API_URL` is a placeholder until the backend is deployed). Found while writing: Cloud Run does **not** set `GOOGLE_CLOUD_PROJECT` (the `auth.py` docstring is wrong), so it goes in `infra/cloudrun-env.yaml`; `backend/` has no ignore file, so without `.gcloudignore`/`.dockerignore` `backend/.env` (`DEV_AUTH=true`) would ship in the image. ADK's GCP exporter sends via OTLP to `telemetry.googleapis.com` (needs that API + `roles/telemetry.tracesWriter`); the exporter package comes in only via `fastapi[standard]`.
- **Pilot moved to ~18 Dec** (was ~13–15 Dec): the user goes on holiday from 18 Dec. HANDOFF §2 and §11 updated; Step 4's feedback-fix window moves to after the holiday.

### 2026-12-05: frontend skeleton + real auth + CORS
- Backend: `auth.py` verifies Firebase ID tokens (lazy `firebase_admin` init; `DEV_AUTH` fallback added to `backend/.env`); `CORSMiddleware` in `main.py`. Checked with TestClient: no header → dev-user / 401 depending on `DEV_AUTH`, bad token → 401, preflight from :3000 allowed, other origins refused.
- Frontend: scaffolded with `create-next-app` (defaults: `cacheComponents`, Tailwind via the Turbopack loader), trimmed to `app/{layout,page}.tsx`, `lib/{firebase,api}.ts`, `.env.example`. pnpm 12 blocks dependency install scripts by default; `pnpm-workspace.yaml` lists them as not allowed (none are needed). SSE read by hand with `fetch` (`EventSource` can't POST or send headers); FastAPI sends `: ping` every 15 s, which the reader skips.
- Review pass: a missing/incomplete `.env.local` now shows a readable message instead of crashing. `pnpm install` run in `frontend/` (works inside OneDrive; Turbopack's "waiting for the filesystem to settle" is OneDrive syncing `node_modules`, harmless); `pnpm dev` serves the page. Windows setup gotchas (restart VS Code for PATH; PowerShell `RemoteSigned` for `npm.ps1`) added to the doc §8.
- Wrote [learning/frontend-skeleton.md](learning/frontend-skeleton.md) (from zero: two programs, vocab, HTTP/REST, files, sign-in, SSE, CORS, setup, debugging).

### 2026-12-05: Step 2 wiring reviewed; Firebase attached
- Parts A–D of the step 2 guide done; `run_agent`'s dict return is now documented (signature, guide A1/D2, learning doc). Firebase was attached to the existing GCP project (first attempt created a separate project, named after the ID; deleted). Next: auth (F2), CORS, then the frontend skeleton.

### 2026-12-05: memory system started (user-written); guide + HANDOFF synced to it
- The user built `MemoryEntry`/`MemorySection`/`MemoryDoc` (`models/memory.py`), `ProfileRepo` (`databases/firebase.py`), `scratch/memory_smoke.py`, and `MemoryOperations` (`databases/memory/utils.py`). Claude wrote `convert_to_markdown` (an `isinstance` strategy) and `build_memory_doc` (group by section) on request, and recreated `utils.py` after it was accidentally deleted.
- Rewrote guide Task 1 around this architecture (`add_memory` takes a full entry, so the tool builds it, including `order_num`); updated HANDOFF §5 (field names, `MAX_MEMORIES` 100, grouping/rendering location) and §6 (`remember(content, section)`).
- Explained: routers are only for browser → backend calls. The agent's memory path is in-process; `/profile/memories` routes come with the profile page (Slice 2).
- Found: `add_memory` doesn't await `.set()`.

### 2026-12-05: memory notes get wiki-style sections
- Compared pre-built memory systems (ADK in-memory, Vertex AI Memory Bank, Mem0, LangMem, Letta, Zep) with a custom one; the user chose custom on Firestore. Each note gains a `section` field (seed list + agent-created sections); `build_profile_context()` groups by section and renders markdown. Updated HANDOFF §5 (Memory) + §6 (`remember(text, section)`) and the step2b guide.

### 2026-12-05: guide for memory + flexible recipe (item 13b)
- Wrote [guides/step2b-memory-and-flexible-recipe.md](guides/step2b-memory-and-flexible-recipe.md) for the user to follow. Task 1 (memory): `about_me`, `models/memory.py`, `ProfileRepo` (profile + memories) in `databases/firebase.py`, pure `profile_context.py`, `MemoryTools` class in `agents/memory/tools.py` injected via `build_food_agent(memory_tools)` / `Main(profiles=...)`. Task 2 (recipe): `Step`, `RecipeNote`, `notes`, `message` (agent + API), `parent_recipe_id`, field descriptions, SKILL.md, and a code-generated `recipe_to_markdown()`.
- Verified against installed ADK 2.15: a bound async method works as a tool; `self` and `tool_context` are hidden from the model's schema; `tool_context.user_id` is the Runner's `user_id`.

### 2026-12-05: flexible profile and recipes (design)
- The user found the profile and recipe too rigid. Agreed design: structured fields for what code relies on, free text for what only the LLM reads. Profile gets a memory layer (`about_me` + agent-written notes); recipes get flexible slots (`Step` tips, `notes`, `message`). Recorded in HANDOFF §4, §5 (layers table, collections, `UserProfile`, new "Memory" section), §6 (behaviour, recipe schema, memory tools, allergen checker scans free text, tweaks as new versions), §8, §9, §10 (memory evals, free-text ingredient check), §11 (Slices 1, 2, 4), §12, §13. No code changed yet (Next steps 13b).

### 2026-12-04: FastAPI walkthrough, docs reorganised
- Reviewed the user's Step 2 work (parts B–C done; open issues listed in Current status). Explained FastAPI startup, `/docs`, dependency resolution and the `send_message` → `handle_message` → agent → SSE flow; summarised in `docs/learning/fastapi-request-flow.md`.
- **Surprise:** the guide's D2 import list left out `Chat`. On Python 3.13, type hints in a `def` are evaluated at import, so this crashes `main.py` on import with `NameError` (not only an editor warning). Fixed in the guide; the user added the import.
- Docs split into `guides/` and `learning/` with an index (`docs/README.md`); links updated. "How to work with me" now lives in `CLAUDE.md`.

### 2026-12-02: GCP setup cheat sheet
- Added `docs/gcp-setup-cheatsheet.md` (now `docs/learning/`) (the user's personal reference): the commands run by hand before `infra/setup.sh` (`gcloud auth login`, `config set project`, `auth application-default login`, `set-quota-project`, the read-only checks), what `setup.sh` does, the checks afterwards, and CLI login vs ADC. Rebuilt from PowerShell history + `%APPDATA%\gcloud\logs`.

### 2026-12-01: API wiring guide
- Wrote `docs/step2-api-wiring.md`: FastAPI and Firestore basics, then steps A–F (bug fixes → `db.py` `ChatRepo` → `deps.py` → `POST/GET /chats` → `Main.handle_message` + SSE `send_message` → tests with `dependency_overrides` → Firebase Auth).
- Checked in this repo's versions: a `TYPE_CHECKING` forward ref works as a FastAPI dependency type (`Annotated["Main", Depends(get_main)]`), and yielding models from an `EventSourceResponse` route sends `data: {json}\n\n` lines. `google-cloud-firestore` 2.34 is already installed through `firebase-admin`.
- Plan: for the skeleton, a recipe is stored both inside its chat message and at `users/{uid}/recipes/{id}`. Switch the message to a `recipe_id` when Slice 3 adds `user_state` updates.

### 2026-11-30 (night): first end-to-end runs
- `scratch/try_main.py "<message>"` runs one message through `Main.run_agent` from the terminal (`asyncio.run`) and prints the reply + trace summary. In the interactive window, use `await Main().run_agent(...)` instead.
- Fixed "No API key was provided": nothing in `app/` loaded `backend/.env`, so google-genai defaulted to the public Gemini API. `main.py` now calls `load_dotenv(<backend>/.env)` (anchored to the file; it doesn't override existing variables, so it does nothing on Cloud Run). Added `python-dotenv` as a direct dependency (it was only there via `pydantic-settings`).
- Fixed "'await' outside function": a top-level `await` test cell at the bottom of `main.py` broke every import of it. Moved to `scratch/try_main.py`. **Rule: no test cells in `app/` modules.**
- **Surprise:** Gemini's schema format rejects Pydantic's discriminated union (`oneOf` + `discriminator`). The agent's reply union is a **plain** union (`RecipeReply | TextContent`, which becomes `anyOf`); Pydantic still parses by the `kind` Literal. The API's `MessageContent` keeps its discriminator (it never goes to Gemini).
- **First measurements** (`gemini-3.5-flash`, `europe-west2`): text reply ("hello") 4.4 s, 2.7k in / 78 out / 350 thinking tokens, no skill loaded (correct). Recipe ("quick dinner for 2 under 30 minutes", vegetarian + peanut profile) **31.8 s**, 11.1k in / 1.1k out / 3.2k thinking tokens; loaded `recipe-creation`, 3 search queries captured. Valid `Recipe` (vegetarian, gluten/milk declared).
- **Surprise:** with `bypass_multi_tools_limit=True`, Search shows up as a `google_search_agent` function call: ADK wraps it in a sub-agent. `grounding_metadata.web_search_queries` still came through to the trace. Still to check: grounding *chunks* (URLs) for `sources`.

### 2026-11-30 (late night): `Main` runner + agent traces
- The user chose to put the runner in a `Main` class in `app/main.py` (replaces `agents/run.py`; HANDOFF §4, §6 updated). Created once in FastAPI's `lifespan`, stored on `app.state.main`; routers use `request.app.state.main` (importing `main.py` from a router would be circular).
- `Main.run_agent()`: per-request `InMemorySessionService` session → `run_async` → in `finally` (so failures are captured too) `get_session` → `build_trace` → `record_trace` → `delete_session`.
- New `app/models/trace.py` `AgentTrace`: summary fields (skills loaded, tool calls, search queries, input/output/**thinking** tokens, latency, error) + full detail (`final_state`, events as JSON strings: Firestore rejects nested arrays, and `Event.model_validate_json` loads them back). `summary()` is the log-safe part (no user content). Planned home: `users/{uid}/runs/{request_id}`.
- Not chosen: ADK 2.15's `google.adk.integrations.firestore.FirestoreSessionService`. It writes a second copy of the conversation outside `users/{uid}` (`adk-session/...`), runs a transaction per event, and exists for resuming sessions, which we don't do.
- Sync vs async: `Runner.run()` exists but is a wrapper that starts a thread with its own event loop; ADK marks it "local testing only". In FastAPI, use `run_async` (a blocking call inside an `async def` route stalls every other request).
- Tests: `tests/unit/test_main.py` (`build_trace` from hand-built ADK Events, no model calls). 19/19 pass. Note: `app/agents/tools/tool_pool.py` (empty) appeared alongside `food_agent/tools.py`; the agent uses the latter.

### 2026-11-30 (late): skill tool pool wired + first unit tests
- `app/agents/food_agent/tools.py`: `TOOL_POOL` (empty for now), passed to `SkillToolset(additional_tools=...)` in `agent.py`, with `SkillDiscoveryMode.EAGER`. A pool tool is only visible after a skill naming it in `adk_additional_tools` is loaded; Search stays always-on.
- `agent.skill_dirs()`: skill folders = folders containing a `SKILL.md`. The old `is_dir()` check would also pick up `skills/__pycache__` and crash `load_skill_from_dir`.
- New **`backend/tests/unit/`** tree for unit tests (mirrors `app/`; integration tests go in `tests/integration/` later). First file: `tests/unit/agents/test_skills.py`. It checks that skills are found and load (ADK validates the frontmatter and that `name` matches the folder), that pool names are unique, and that every `adk_additional_tools` name exists in the pool. A wrong name was confirmed to fail it. Toolsets (MCP) in the pool fail the test explicitly until it's extended.
- pytest `--import-mode=importlib` (in `pyproject.toml`), so test files in different folders can share a name without `__init__.py` files. 16/16 tests pass.
- Checked in ADK 2.15 source: `output_schema` accepts a model, a list of models or primitives, a dict, or a `Schema` (hence the `AgentReply` wrapper around the union); a string `instruction` gets `{key}` / `{key?}` state templating, a callable doesn't. `SkillToolset.load_skill(ctx, name)` exists and activates a skill's tools from code, but not its instructions (untested).

### 2026-11-30 (night): agent architecture for extensibility
- Discussed how to structure the agent so features can be added quickly. Decided: thin core instruction, every capability a skill (incl. `recipe-creation`), tool pool unlocked by skills, post-checks keyed on reply kind, routing evals. Sub-agents / separate agents / a router are the recorded extension path, deferred past the MVP.
- HANDOFF updated: §3 stack table, §4 layout (`prompts.py`, `tools.py`, `skills/`), §6 steps 2 and 7, §7 (where restaurants would live), §10 (routing evals), §13 (working agreement).
- Teaching: skills vs instruction vs code vs tools ("who decides it happens"); skills per user intent, not per workflow step; skill vs `AgentTool` sub-agent vs separate agent routed by code; weaknesses of the single-agent design.

### 2026-11-30 (evening): playground runs in the VS Code interactive window
- `run_playground.py` is split into `# %%` cells and works both as a script and in the interactive window. Three notebook problems fixed: `asyncio.run()` fails inside Jupyter's already-running loop (new `run()` helper uses a worker thread there; top-level `await main(...)` also works), `__file__` doesn't exist in cells (repo root found by walking up from the current folder), and `sys.argv[1]` is the kernel's `-f` flag. Each run reloads `agent.py`, so edits to it or to `SKILL.md` apply without restarting the kernel. The script's `backend.scratch...` import is kept and works because the repo root is added to `sys.path`.
- **Surprise:** stdio MCP fails in Jupyter with the bare error `fileno`, because ipykernel's `sys.stderr` has no OS file handle and the child process's stderr needs one. `agent.py` now passes `errlog=` (the kernel's real stderr) to `McpToolset`. The server's `[pantry]` log lines then appear in VS Code's Jupyter output panel, not the cell.
- ipykernel 7 on Windows uses a `ProactorEventLoop`, so starting subprocesses from a cell works (older ipykernel used a Selector loop, which can't).
- Added `ipykernel` to the **dev** group (it was installed but not in `uv.lock`, so `uv sync` would have removed it).
- Verified in a real kernel started from the repo root and from `backend/scratch/`, plus as a plain script. Hit Vertex `429 RESOURCE_EXHAUSTED` after ~8 runs in a row: that's the rate limit, not a bug.

### 2026-11-30 (later): playground moved to `backend/scratch/`, paths fixed
- The playground now lives in `backend/scratch/`. Fixed what the move broke: `agent.py` loaded `backend/backend/.env` (silently, since `load_dotenv` ignores missing files), the package `__init__.py` didn't import `agent` (so `adk web` couldn't find `root_agent`), and `run_playground.py` imported `backend.scratch...` (fails because `python path/script.py` puts the script's folder on `sys.path`, not the current folder). It now adds `adk_agents/` to `sys.path` and imports `playground_agent`, the same way `adk web` does.
- Re-verified: stdio mode (full skill → MCP → `convert_units` → L3 resource flow), HTTP mode with `GATE_MCP=1`, and `adk web` listing `playground_agent`. README commands updated to `backend/scratch/...`.
- Teaching: walked through the scratch code (MCP transports, toolsets vs tools, skill progressive disclosure, Runner/session/events) with LangGraph equivalents.

### 2026-11-29: uv cheat sheet
- Added `docs/uv-cheatsheet.md` (the user's personal reference): pip → uv mapping, what each command touches, `uv tree` commands, Dockerfile flags, and the ADK 0.0.1 and "Access is denied" gotchas.
- Teaching: explained uv vs pip (`pyproject.toml` + `uv.lock`, `uv add` = edit + lock + install, `uv run` auto-syncs) and how `uv.lock` + `uv sync --frozen --no-dev` give Cloud Run the same versions you tested.

### 2026-11-30: ADK playground (skills + MCP) in `scratch/`
- `scratch/` holds a throwaway agent with a `pantry-cook` skill, a skill-gated `convert_units` tool, and an MCP server (`mcp_servers/pantry_server.py`) usable over stdio or HTTP (port 8001). See `scratch/README.md`. Verified working via the script, HTTP mode with gating, and `adk web` (stdio MCP child processes work on Windows).
- Added `google-adk[mcp]` to the **dev** group only (not shipped to Cloud Run).
- **Surprise:** that installed `mcp` 2.3.0, where `FastMCP` is renamed `MCPServer` (`from mcp.server.mcpserver import MCPServer`). Most tutorials show the old name.
- **Surprise:** `adk web` looks for `.env` only in the agent folder and its parents, so agents outside `backend/` must load `backend/.env` themselves.
- Confirmed from source: a skill's `adk_additional_tools` binds by name via session state (`_adk_activated_skill_<agent>`); unknown names are skipped silently. MCP toolsets can be gated the same way.

### 2026-11-29: ADK installed; profile pulled forward
- **Surprise:** `uv add google-adk` silently installed **v0.0.1** (an empty placeholder). Every ADK 2.x requires `google-genai<3`, and `pyproject.toml` pinned `>=3.6.1`, so uv fell back to the only release with no requirements. Fixed: `google-genai>=2.34,<3` (ADK owns it), `google-adk>=2.15`. Got 2.15.1. Check `uv tree --depth 1` after every `uv add`.
- **Surprise:** `uv sync` then hit "Access is denied" (os error 5) deleting old files in `.venv` (open in VS Code or OneDrive). Fix: `rm -rf .venv` then `uv sync`. `.venv` is fully rebuilt from `uv.lock`, so it's always safe to delete.
- The user chose to build the profile store + profile context now, with the agent; the grounding test is checked inside the agent build instead of a separate spike.
- The profile goes into the instruction via code (an ADK instruction function reading session state), **not** as a skill: a skill is loaded only if the model chooses, and the profile carries allergy data.

### 2026-11-29: Steps 1 + 2 replanned as one sequence
- Firestore needs no setup: `infra/setup.sh` created `(default)` in `europe-west2`. It's first used in part B (`db.py`), not in the Step 1 spike.
- New order in "Next steps" (A–D). The 1 Dec target for both steps is unrealistic at ~12 h/week; expect A–C to take about a week.
- Teaching: explained Firebase (projects vs GCP, Auth + ID tokens, the Admin SDK, App Hosting, security rules).

### 2026-11-27: Step 1 planning (agent architecture, packages, observability)
- Agreed Step 1 folder structure (now in HANDOFF §4): `config.py`, `profile_context.py`, `vocab/` lists + `lookup.py`, `safety/allergens.py`, `agents/food_agent/` (+ `skills/`), `agents/run.py`, `evals/`.
- Checked the ADK docs: skills arrived in ADK Python 1.25; ADK is now 2.x (Google's tracing docs install `>=2.12`). `google_search` stays alone on an agent unless you use `GoogleSearchTool(bypass_multi_tools_limit=True)`.
- Agent Platform observability dashboards (sessions, tools, online evals, Topology) are documented for Agent Runtime + Registry agents; it's unclear whether they work for Cloud Run. Cloud Trace/Logging work from anywhere.
- **Surprise:** ADK sets `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false` automatically only on Agent Runtime. On Cloud Run it must be set explicitly.
- Teaching: mapped LangGraph concepts to ADK (`create_react_agent` → `Agent`, checkpointer → `SessionService`, `.astream` → `Runner.run_async` events, Studio → `adk web`).

### 2026-11-25: Vertex AI access verified (Step 1.1)
- `infra/setup.sh` run by the user; ADC works (`gcloud auth application-default login`).
- Probed models: `gemini-3.5-flash` OK in `europe-west2` + `global`; `gemini-3.1-flash-lite` and `gemini-3.1-pro-preview` OK on `global`; `gemini-2.5-flash` 404 everywhere.
- Model catalog: `gcloud ai model-garden models list --model-filter=gemini --billing-project=<id>`. It lists models the project **can't** call (2.5-flash is listed but returns 404), so probe with a real call.
- Newer Flash models are **`global` only**: `gemini-3.7-flash`, `gemini-3.8-flash` (neither supports `thinking_level="minimal"`; 3.8 at `low` used 0 thinking tokens), `gemini-3.5-flash-lite`. In London, only `gemini-3.5-flash` works. Choose region vs model in the Step 1.4 evals.
- Thinking tokens are most of the cost: 3.5-flash default = 544 thinking vs 32 answer tokens; `minimal` = 0 and about 5x faster. Use `HttpRetryOptions(attempts=5)` for 429s (shared quota).
- **Surprise:** the repo is in OneDrive, which breaks uv's hardlinks (os error 396). Set `UV_LINK_MODE=copy` (user env var).

### 2026-11-21 (evening): stub routers
- Added `app/main.py`, `app/auth.py` (`CurrentUser` = `Annotated[str, Depends(current_user)]`, returns `"dev-user"`), `app/errors.py` (`errors(401, 404)` builds the `responses=` dict) and `app/routers/{me,profile,vocab,chats,recipes,feedback}.py`. Paths use `{chat_id}` / `{recipe_id}`.
- **Surprise:** raising `HTTPException(501)` inside an SSE generator returns **200 with an empty body**, because the status line goes out before the generator runs. So real 404/429 checks must go in dependencies.
- The `send_message` stub first yielded an `ErrorEvent`, which tied it to that model's fields. At the user's request it now uses a `not_implemented` dependency (`app/errors.py`), so it returns a real 501. **Rule: routers reference models by name only (in signatures) until implemented, so models can change freely.** Verified: adding a required field, renaming `Chat.recipe_count` and renaming `ErrorEvent.message` all leave the router code and `test_api.py` passing.
- Model change: new `DataExport` (`app/models/export.py`) for `GET /profile/export`. It's the one place `Event` is sent over the API.
- Deps: `fastapi[standard]>=0.135` (SSE + the `fastapi dev` CLI), `httpx` (dev, for `TestClient`). Latest FastAPI is 0.165.0.
- Tests: split into `test_models.py` and a new `test_api.py` (every contract path exists, nothing extra, SSE schema in OpenAPI, `/healthz` 200, stubs return 501). Run in a temporary pip venv, since `uv` still isn't installed.
- `docs/api-contract.md`: replaced the endpoint table with a pointer to `app/routers/` and `/docs`; added the two kinds of streaming errors.
- Commented every backend file for the pre-push code review: module docstrings on each router, a "how to read a route" guide at the top of `chats.py`, and notes on `prefix`, 204, query params and `Query`.
- TODO Step 2 (also in `main.py`): CORS, and exception handlers so errors return `ErrorResponse` instead of FastAPI's default `{"detail": ...}`.

### 2026-11-21 (later): model walkthrough, stub routers agreed
- Taught the user how `models/` relates to endpoints (see Teaching notes). The user's key insight: models and endpoints should be designed together, which led to the decision to write stub routers next.
- Updated HANDOFF §4, §6, §8, §11 and §14 so the later steps match chat sessions (routers `me/vocab/chats`, frontend routes `/chats/[id]` and `/saved`, Slices 1–5 re-cut by endpoint).
- `CLAUDE.md` @-imports HANDOFF.md + this file, about 6–7k tokens per session. The user cares about context use; if it becomes a problem, import only this file.

### 2026-11-21: Step 0 drafted
- Checked Step 0: nothing existed except the mockups. Explained Pydantic → OpenAPI → TypeScript to the user (new to frontend).
- Added an "About me" section to HANDOFF.md: the user is a backend AI engineer learning fullstack + deployment. **Explain frontend and deploy concepts from first principles.**
- Read all 9 mockup PNGs and derived extra fields: `display_name`, `other_allergens`, `AllergenCheck`, `RecipeUserState`, `suggested_tweaks`, `latency_ms`, `search_entry_point_html`, `GET /me` (usage + saved count), `GET /vocab`.
- Created `backend/pyproject.toml`, `app/vocab/ids.py`, `app/models/{common,profile,recipe,chat,event}.py`, `tests/test_models.py`, `docs/api-contract.md`.
- Updated HANDOFF.md §4, §5, §6, §8, §11 and §14 for chat sessions and the new endpoints; created `CLAUDE.md` + this file.
- Note: `uv` isn't installed locally, so the tests ran in a temporary pip venv. The local Python is 3.15.

### Note for adding to progress.md file
- Ensure this file remains streamlined: do not add anything that is not required and contistently prune unneeded information from here
- Add to this file after every major update or decision and/or when requested


