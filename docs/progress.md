# Progress log

The running record of work on this project, so any new Claude Code session (or I) can pick up where the last one left off. HANDOFF.md is the **spec**; this file is the **state**.

**How to use it (for Claude):** read "Current status" and "Next steps" before starting work. At the end of each piece of work, add a dated entry at the top of the Log (newest first), update "Current status" and "Next steps", and add any decision to the Decisions table. Keep entries short: what changed, where, and anything surprising.

---

## Current status
- **Phase:** Steps 1 + 2 combined (see Next steps A–D). Step 1.1 (infra + Vertex access) is done; the agent architecture and observability are decided (2026-11-27); building has not started.
- **Done:** Step 0 (mockups, models, stub routers, API contract, tests) committed in `89d7434`; `.gitignore`; `uv` working; `infra/setup.sh` run.
- **Repo cleanup to do:** `__pycache__/*.pyc` were committed before the `.gitignore` existed (`git rm -r --cached` them); delete the stray `backend/__init__.py`; `scratch.py` (root) is a throwaway probe.
- **Not started:** `config.py`, vocab lists, `safety/`, the agent, evals, frontend code. `app/agents/default_agent.py` exists but is empty (move it to `food_agent/agent.py`).

## Next steps

### ▶ NEXT TASK: Steps 1 + 2 combined (decided 2026-11-29): minimal agent → deploy skeleton → make the agent good
**A. Minimal agent, local**
1. ~~`uv add google-adk pydantic-settings firebase-admin`~~ done 2026-11-29 (ADK 2.15.1, google-genai 2.34.0). Still to do: `app/config.py` (replaces the `load_dotenv` in `scratch.py`).
2. **Grounding test, folded into A3/A4 (the user's choice, 2026-11-29):** `run.py` logs whether `grounding_metadata` has chunks on the first real runs. Originally: one `google-genai` call, `gemini-3.5-flash` in `europe-west2`, Google Search tool + `Recipe` as response schema. Check (a) the JSON validates and (b) `grounding_metadata` has chunks. The result decides direct search vs `AgentTool` search (HANDOFF §6 step 3).
3. Bare `agents/food_agent/` (instruction + search + `Recipe` output, no vocab/safety yet), tried in `adk web` (check the `app.*` import path and which `.env` it loads).
4. `agents/run.py`: `generate(prompt, profile) -> Recipe`, the only place routers touch ADK.

**B. Wire the backend (Step 2)**
5. Firebase console: add Firebase to the GCP project, enable the Google sign-in provider, register a web app. Then real `auth.py` (`firebase_admin.auth.verify_id_token`).
6. Minimal `db.py` (chats + messages in Firestore; the database already exists from `setup.sh`).
7. Real `POST /chats` + `POST /chats/{id}/messages` (non-streaming JSON).
8. CORS + `ErrorResponse` exception handlers in `main.py`.

**C. Deploy (Step 2)**
9. Dockerfile + `gcloud run deploy` as the service account; env vars incl. `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false`; Cloud Trace on.
10. Bare Next.js on Firebase App Hosting: Google sign-in, text box, raw JSON.
11. Sign in on a phone, get a recipe from production.

**D. Make the agent good (rest of Step 1). Must be done before pilot users (~13 Dec)**
12. `app/vocab/` lists + `tests/test_vocab.py`; `tests/test_allergens.py` **first**, then `safety/allergens.py` (pure function → `AllergenCheck`). The user may write parts; review.
13. `profile_context.py` (takes a `UserProfile` for now), wired into the agent.
14. `evals/` + runner; write the measured latency and cost per recipe here.

### Later
1. The user answers the open questions at the bottom of `docs/api-contract.md`.
2. The user will list possible future retention features (streaks, notifications, digests…). Before the pilot, check each against the data model for anything that must be **recorded now** (e.g. timestamps, a profile timezone). Ask before adding paid or third-party services.
3. The user removes the email/password parts from mockup 1 (Google sign-in only).
4. Router walkthrough using `chats.py` as the worked example (the "how to read a route" guide at its top), when the user wants it.

## Teaching notes (where the user's understanding is)
The user is a backend AI engineer learning fullstack (see HANDOFF "About me"). As of 2026-11-21 they understand:
- The frontend and backend are two programs talking HTTP + JSON. The contract and Pydantic models define the shapes; FastAPI → `/openapi.json` → `openapi-typescript` → TS types.
- Why `models/` is a separate package: it's imported by routers, agents, db and safety alike.
- **Four roles of model classes:** request body (`FeedbackRequest`), response body (`RecipeUserState`, `ChatDetail`), stored-only document (`Event`, sent over the API only inside `DataExport`), and nested building block (`TextContent`, `Ingredient`). A class is "top-level" if it appears in a router signature (`body:` or `->`).
- Request models act as whitelists: `ProfileUpdate` vs `UserProfile`, so the client can't set server-owned fields.
- The full chat round trip: `GET /chats` → `POST /chats` → `POST /chats/{id}/messages` streaming status/message/done → `GET /chats/{id}` returning the history.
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
| 2026-11-27 | **Observability is Google-only:** Cloud Logging + Cloud Trace (ADK OTel, from Step 2). No Langfuse/third-party tracing | The user's choice: built on GCP, no new vendor or data processor. Message content kept out of spans (allergy data, deletability) |

## Log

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


