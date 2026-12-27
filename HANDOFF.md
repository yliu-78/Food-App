# Project Hand-off: AI Food App (MVP)

> The spec: product, settled decisions, architecture, rules. Decisions are settled unless I say otherwise. **VERIFY** = check current docs before writing code (GCP/Gemini/ADK APIs change fast). How to work with me: [CLAUDE.md](CLAUDE.md). State: [docs/progress.md](docs/progress.md). **Shapes live in code:** Pydantic models in `backend/app/models/` are the source of truth; behaviour notes and screen → field mapping in [docs/api-contract.md](docs/api-contract.md). Full previous wording (code blocks, slice table, rationale): [docs/archive/HANDOFF-to-2026-12-18.md](docs/archive/HANDOFF-to-2026-12-18.md).

## 1. Product
- An AI food app. Each user has a **profile** (preferences, constraints, behaviour data) that drives **recipe creation** (the MVP): the user asks, an LLM agent researches the web and returns an original, structured recipe tailored to the profile. Restaurant recommendations are deferred (§7) but must fit without rework.
- The profile and behaviour data are the core asset. Long term a **recommender ranks candidates and the LLM filters and explains them**; the MVP uses heuristics behind interfaces a trained model can replace.

## 2. Constraints
- **Pilot users live by ~18 Dec 2026**, then code freeze (holiday). Solo, ~12 h/week. If time slips: cut onboarding polish, then profile edit; **never cut** the allergen checker, evals or event logging; move the pilot to January rather than ship something rushed.
- All on GCP, Google SDKs for agents. Web first: mobile-first installable PWA; a later native wrapper must reuse the backend unchanged.

## 3. Stack (settled)
| Layer | Choice |
|---|---|
| Frontend | Next.js (App Router, TS), Tailwind + shadcn/ui, PWA manifest only (no service worker) on Firebase App Hosting (fallback Cloud Run) |
| Auth | Firebase Auth, Google sign-in only; backend verifies ID tokens |
| Database | Firestore (Native), `europe-west2` |
| Backend | Python FastAPI + Google ADK 2.x, one Cloud Run service (`europe-west2`); not Agent Runtime (one service is simpler to deploy and debug) |
| LLM | Gemini via Vertex AI, `gemini-3.5-flash`; web research via Gemini Grounding with Google Search |
| API types | TS generated from FastAPI's OpenAPI (`openapi-typescript`) |
| Secrets / observability | Secret Manager. GCP only: JSON logs in Cloud Logging, ADK traces in Cloud Trace with `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false`, billing budget alert |
| Packages | `uv` (Python 3.12/3.13 to match Cloud Run), `pnpm` |

## 4. Repository layout
`backend/app/` (routers, models, `databases/firebase.py`, `agents/food_agent/` with `skills/`, `agents/memory/`, `vocab/`, `safety/`, `recommend/`, `profile_context.py`, `main.py` owning the ADK Runner in `Main`), `frontend/`, `infra/` (`setup.sh`, `firestore.rules`, `cloudrun-env.yaml`), `docs/`, `frontend-design/` (mockups).

## 5. Data model (Firestore)
Firestore for small structured records updated often; Cloud Storage only for whole files. BigQuery export later (paid, ask first).

| Layer | Holds | Where |
|---|---|---|
| 1. Stated profile | What the user told us, structured (`UserProfile`: `hard` allergens + diets, `soft` weights in [-1, 1], `practical`, `about_me`) | `users/{uid}` |
| 1b. Memory | Free-text notes from agent or user (`MemoryEntry`) | `users/{uid}/memories/{id}` |
| 2. Event log | Everything the user did (`Event`), append-only | `users/{uid}/events/{id}` |
| 3. Derived features | Inferred, rebuilt from events by `features.rebuild(uid)` (deterministic, no LLM) | `user_features/{uid}` |
| 4. Profile view | What agents see | `build_profile_context(uid)` |

Other collections: `users/{uid}/recipes/{id}` (every generated recipe + `GenerationMetadata` + `user_state`, `chat_id`, `parent_recipe_id`), `users/{uid}/chats/{id}/messages/{id}`, `users/{uid}/runs/{requestId}` (AgentTrace, planned), `usage/{uid}_{yyyymmdd}` (daily counter).

**Rules**
- Agents only ever see `build_profile_context()`.
- Anything code relies on (allergies, diets, filters, features) is a **structured field with a fixed-vocabulary ID** (`app/vocab/`: UK 14 allergens + `other`, diets, ~40 cuisines, ~300 ingredients + synonym map shared with the allergen checker; unknown → `other`, logged). Free text only for what only the LLM reads.
- New fields are optional with defaults (old docs keep loading); `schema_version` on stored docs.
- **Memory:** one note per fact (never a blob the LLM rewrites); wiki-style `section` field, existing names shown in the prompt for reuse; whole into the prompt (cap `MAX_MEMORIES = 100`, no vector search); **never holds allergies/diets** (agent proposes a `hard` update instead, because the checker only enforces structured fields). Not Vertex Memory Bank (paid, data outside `users/{uid}`).
- **Events:** log impressions (else "didn't like" ≡ "never saw"); snapshot `item_features`; `source` + `position` from day one; `uid` as a field so `collection_group("events")` gives the pooled training table; clients never write events. Append-only except the user's own "Clear activity history" / "Delete profile".
- Soft weights are cold-start priors a future model blends with what it learns.

## 6. Recipe agent
**Behaviour:** input = user text + `build_profile_context(uid)` (server-side) + recent chat messages. Researches via Search grounding, writes an **original** recipe, returns a structured reply rendered as a card.

**Recipe schema** (`models/recipe.py`): a **structured core** code relies on (cuisine, times, difficulty, spice, `ingredients` = every ingredient used, `main_ingredient_ids`, `dietary_tags`, `allergens_present`) + **flexible slots** (`steps` with markdown text/tip/timer, `notes` as the catch-all, `substitutions`, `suggested_tweaks`). **The LLM never invents fields**; flexibility goes in `notes`, `Step.tip`, `message`. `sources` are system-owned (filled by code from grounding). Per-user formatting comes from memory → prompt → applied in core (units) and slots (wording).

**Design: one agent with skills.**
- `food_agent` = one ADK `Agent` with Google Search (`bypass_multi_tools_limit=True`), `SkillToolset` (EAGER discovery) and the memory tools `remember` / `forget` / `update_memory` (uid from the request, never the model). `output_schema` = wrapper around a **plain** union `RecipeReply | TextContent` (Gemini rejects `oneOf` + discriminator).
- Thin core instruction (`prompts.py`): identity, hard constraints never broken, ask vs act, pick a skill else answer briefly, memory rules. Profile injected by the instruction function, never as a skill.
- One skill per **user intent** (`skills/<name>/SKILL.md`; description says when to use it and when not); tools unlocked via `adk_additional_tools`. MVP: `recipe-creation`, `recipe-tweaks`.
- **Adding a feature:** skill folder → tools in `tools.py` → reply type in `models/chat.py` + card → post-check in `Main` → routing evals. Post-checks key on **reply kind**, not skill; a test checks every `adk_additional_tools` name exists (wrong names are skipped silently); anything mandatory lives in code.
- Known costs: ~1 extra model call per message for `load_skill`; routing degrades silently as skills compete (routing evals guard it); one model/schema/profile for all skills (when that hurts → sub-agent).
- **Extension path:** same food intent → skill; other domain feeding a food answer → sub-agent via `AgentTool`; other domain with its own UI entry → separate agent + endpoint, routed by code. Avoid ADK `sub_agents=` transfer.
- **VERIFY:** Search grounding + structured output is preview on Gemini 3 and `grounding_metadata` may be empty; fallback `AgentTool(search_agent, propagate_grounding_metadata=True)`. Comply with Google's grounding display requirements in the UI.

**Safety and post-generation (in code, never a skill):** `safety/allergens.py` checks `ingredients` and `allergens_present` against `hard` via the synonym map, and scans free text (`message`, steps, tips, notes, substitutions) as a backstop. Fail → regenerate once with an explicit correction; fail again → error. **Never show a recipe that fails.** Runs on every `RecipeContent`.

**Sessions:** `InMemorySessionService` per request, `run_async`; Firestore is the only source of truth (not ADK's `FirestoreSessionService`).

**Recommendation pipeline:** `source.retrieve` (MVP: the LLM pipeline) → `hard_filter` (always) → `ranker.rank` (MVP: heuristic) → later LLM rerank/explain. `CandidateSource` / `Ranker` are Protocols in `app/recommend/`.

**Chats:** each assistant reply is a union on `kind` (`recipe`, `text`; `restaurants` later). Altering a recipe → a **complete new recipe** with `parent_recipe_id` + `message` explaining the change, never a patch. Guidance without a new recipe → `text`. Clear session empties messages + unsaved recipes, keeps saved recipes, events, profile.

**Endpoints:** in `backend/app/routers/` (browse `/docs`). SSE via `fastapi.sse.EventSourceResponse`. Errors checkable up front (404/429) in dependencies before the stream; mid-generation failures as an in-stream `ErrorEvent`. If pilots see generations that never finish (mobile drops backgrounded SSE), switch to a `generations/{id}` doc the client listens to. Backend logs `impression`, `view`, `save`, `regenerate` itself; `POST /feedback` writes an event + updates `user_state`.

**Mock mode:** `MOCK_LLM=true` → fixed recipe, still streaming status events.

## 7. Restaurants (deferred)
Prepared for: `item_type: "restaurant"`, the recommend Protocols, a future `users/{uid}/places`. Plan: one Gemini call with **Google Maps grounding** (`lat_lng`) + profile (**VERIFY** regions, response shape); fallback Places API (New) Text Search. In chat → `restaurant-recs` skill + `restaurants` reply kind; own screen → separate agent routed by code.

## 8. Frontend
- Mockups in `frontend-design/` are the wireframes (sign-in mockup's email/password is out of scope). Mobile-first (375px); desktop sidebar.
- Screens: sign-in (Google), onboarding (< 90 s; allergens and diets required, rest skippable, ends with "Anything else?" → `about_me`), app shell with sidebar ("Recipes left today"), home ("What do you want to cook?"), chat (recipe cards with allergen badges, sources, save / cooked / thumbs, tweak chips, clear session), saved (client-side search), profile (rules, preferences, about me, memory notes deletable, download / clear history / delete).
- Free text renders as **sanitised markdown, no raw HTML**. Progress UX while generating; skeletons.
- `lib/api.ts`: typed client attaching the Firebase ID token. The frontend never talks to Firestore directly.

## 9. Security, cost and ops
- Every route except health checks needs a valid Firebase ID token; `uid` only from the token.
- Firestore rules deny all client access except `users/{their uid}/**`; backend uses the Admin SDK.
- Prompts, memory notes and `about_me` are personal data: in export, deleted with the profile, kept out of spans and logs.
- Rate limit 30 generations/user/day: increment `usage/{uid}_{yyyymmdd}` in a transaction **before** calling Gemini.
- Structured JSON logs: `uid`, `request_id`, latency, tokens, grounding usage (no user content).
- Cloud Run SA roles: Vertex AI User, Datastore User, Secret Manager accessor, Logs Writer, Cloud Trace (via `telemetry.googleapis.com`), Firebase Auth admin (delete profile).

## 10. Evals (run before every deploy)
- **Recipe evals** (`backend/evals/`, 15–20 prompts + profiles): allergy edge cases (nut + "pad thai", coeliac + "pasta", dairy-free + "carbonara"), vegetarian/vegan, time limits, beginner, limited equipment. Checks: schema valid, allergen check passes, time within limit, IDs in vocab, every ingredient mentioned anywhere is in `ingredients`. Prints pass/fail + latency and token cost per prompt.
- **Routing evals:** ~5 prompts per skill incl. near-misses ("make it spicier" → `recipe-tweaks`).
- **Memory evals:** stated preference remembered; small talk not; allergy/diet **never** stored as memory; a remembered preference visibly changes a later recipe.
- **Trend tracking:** each eval run appends rows (git SHA, model, prompt version, pass/fail, scores, latency, cost) to a JSONL file, so runs compare over time. Optional **LLM-judge score** next to the deterministic checks: Gemini with structured output and a versioned rubric (e.g. profile fit, clarity, right for skill level, 1–5 + reason), calibrated once against ~10 hand scores. The judge never replaces a safety check.

## 10a. Monitoring (minimum before the pilot: cost + success)
Goal: know **whether it works for users** and **what it costs**. Google-only (GCP + Gemini + own Python), no third-party tracing (§12). Plan: [docs/guides/monitoring-plan.md](docs/guides/monitoring-plan.md); metrics and steps: [docs/guides/monitoring.md](docs/guides/monitoring.md). Before the pilot: `reply_kind` on runs, one `message_handled` log line per message (outcome, no user text), evals with JSONL rows; during the pilot: a weekly report script + ~30 hand-labelled chats; LLM judge after the pilot.
- **Three layers:** (1) **real-time telemetry**: every request's `AgentTrace` + events, reported by a script/notebook over Firestore (not a dashboard), live alerts via Cloud Monitoring on the JSON logs; (2) **standardised evals**: §10, with trend rows; (3) **judging chat logs**: Gemini labels real chats in a batch job; **pilots are told beforehand**; labels/scores stored, never copied text.
- **Groundwork (decided):** `chat_id` on `AgentTrace` + save to `users/{uid}/runs/{request_id}`; price table in `config.py` (**VERIFY** Vertex + grounding pricing); JSON logs with `severity` + `chat_id`; log the `regenerate` event (type exists, nothing writes it). **VERIFY** `search_queries` isn't silently empty (§6).
- **GCP built-ins to evaluate** (**VERIFY**; ask before anything paid): Cloud Monitoring log-based metrics + alerts; ADK `adk eval`; Vertex AI Gen AI evaluation service (billed per model call); Agent Platform monitoring (after the pilot, §11).
- **Privacy:** `runs/` holds user content → under `users/{uid}`, **in export, deleted by "Clear activity history"** and with the profile. Logs, aggregates and judge outputs hold no user content.

## 11. Build order
Principles: **reduce the biggest risk first** (agent quality + latency), **deploy early and keep deploying**, then **thin vertical slices** (UI + endpoint + data, then deploy). Detailed order and status: [docs/progress.md](docs/progress.md).

- **Step 0: Screens + API contract** (done): mockups, `docs/api-contract.md`, models, stub routers. Done when every screen action maps to an endpoint and every field to a model field.
- **Step 1: Recipe agent** (local): `infra/setup.sh`; `app/vocab/` + `safety/allergens.py` **tests first**; grounding + structured-output check (§6 VERIFY); `food_agent` in `adk web` + pytest; eval set + runner passing; **record latency and cost per recipe**. Done when "quick vegetarian dinner for 2 under 30 minutes" with a peanut-allergy profile returns a valid `Recipe` and evals pass.
- **Step 2: Walking skeleton, deployed:** FastAPI + auth, `POST /chats`, `POST /chats/{id}/messages` on Cloud Run with ADK traces in Cloud Trace (content off); Next.js on App Hosting with Google sign-in. Done when signing in on a phone returns a recipe from production. **Every later slice ends with a deploy.**
- **Step 3: Slices**

  | Slice | Content | Target |
  |---|---|---|
  | 1. Chat + recipe card | App shell + sidebar, `GET/POST /chats`, `GET /chats/{id}`, SSE progress (`stream_agent` yields status events then the result), recipe card (core + slots as markdown), recipe stored with metadata, `MOCK_LLM`, generated TS types | 8 Dec |
  | 2. Profile | Onboarding (incl. `about_me`), `GET /me`, `PUT /profile`, `GET /vocab`, `build_profile_context()` visibly changes output; memory tools + notes in context + memory evals | 8 Dec |
  | 3. Feedback & events | Event logger, impressions/views/saves, `POST /feedback` + save buttons + `user_state`, `features.rebuild()`, `recommend/` protocols + heuristics | 15 Dec |
  | 4. Library | Saved page, profile edit (About me, view/delete memories), tweaks as new versions (`parent_recipe_id`, chat history as context), clear session, export / clear history / delete profile (all cover memories) | 15 Dec |
  | 5. Pilot-ready | Rate limit + "Recipes left today", budget alert, structured logging, **monitoring minimum (§10a)**, PWA manifest, error page, **onboard pilots** | 18 Dec |

- **Step 4: Pilot + freeze from ~18 Dec:** only critical fixes while away; feedback fixes, latency and cost review after the holiday.
- **If time slips:** see §2 (cut onboarding polish, then profile edit; never cut allergen checker, evals, event logging).

**After the pilot (low priority): Agent Platform** (registry, identity, monitoring, Gateway / Model Armor). Note: `gcloud beta run deploy --functional-type=agent --identity-type=agent-identity` flags are **permanent**, the agent principal doesn't inherit the SA's roles, and it likely needs a GCP organisation. Gateway / Model Armor are paid; ask first.

## 12. Out of scope for MVP
Restaurants, trained recommender, email sign-in, offline, third-party LLM tracing, BigQuery analytics plugin, managed memory, app-store builds, meal planning, shopping lists, social, image generation, nutrition, payments, admin dashboards.

## 13. Working agreements for Claude Code
- Check current official docs before code touching ADK, Gemini grounding, Firebase App Hosting or Cloud Run deploy. Model name in config.
- Small, working, deployable increments. Pydantic is the source of truth; TS types are generated.
- Allergen checker tests first (safety-critical).
- New agent functionality = a skill folder first; safety and anything mandatory in code.
- Ask before adding any new paid GCP service (incl. BigQuery) or third-party dependency outside this stack.
