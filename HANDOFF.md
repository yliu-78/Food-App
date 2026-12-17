# Project Hand-off: AI Food App (MVP)

> The spec: product, settled decisions, architecture, build order. **Decisions** are settled unless I say otherwise. **VERIFY** = check current docs before writing code (GCP/Gemini APIs change fast). Who I am and how to work with me: [CLAUDE.md](CLAUDE.md). State: [docs/progress.md](docs/progress.md). Full previous wording (with dated change notes): [docs/archive/HANDOFF-to-2026-12-13.md](docs/archive/HANDOFF-to-2026-12-13.md).

## 1. Product
An AI food app. Each user has a **profile** (preferences, constraints, behaviour data) that drives **recipe creation** (the MVP): the user asks ("quick high-protein dinner with what's in my fridge"), an LLM agent researches the web and returns an original, structured recipe tailored to the profile. **Restaurant recommendations are deferred** (§7) but the data model and pipeline allow them without rework.

The profile and behaviour data are the core asset. Long term: a **recommender ranks candidates, the LLM agent filters and explains them**. The MVP uses heuristics, structured so a trained model can be swapped in without new infrastructure (§5, §6).

## 2. Constraints
- **Deadline:** pilot users live by **~18 Dec 2026**, then code freeze (I'm on holiday from 18 Dec). Some pilots already signed up. Timeline (§11) is a target, not a commitment.
- Solo, spare time (~12 h/week). Strong Python/AI; new to frontend and deployment.
- **All on GCP**, Google SDKs for agents (ADK + Gemini).
- **Web first:** mobile-first installable PWA. A native wrapper may come later and must reuse the backend unchanged: keep a clean API boundary.

## 3. Decisions (settled)
| Layer | Choice |
|---|---|
| Frontend | Next.js (App Router, TS), Tailwind + shadcn/ui, mobile-first, PWA manifest (no offline caching) |
| Frontend hosting | Firebase App Hosting (fallback: Cloud Run) |
| Auth | Firebase Auth, **Google sign-in only**; backend verifies Firebase ID tokens |
| Database | Firestore (Native mode), see §5 |
| Backend / agents | Python, FastAPI + Google **ADK** 2.x, one **Cloud Run** service. **One agent with skills** (`SkillToolset`): thin core, each capability a skill folder. Sub-agents/router are a later extension (§6) |
| LLM | Gemini via Vertex AI (`GOOGLE_GENAI_USE_VERTEXAI=True`); `gemini-3.5-flash` (verified served in `europe-west2`) |
| Web research | Gemini Grounding with Google Search |
| API types | TS types from FastAPI's OpenAPI via `openapi-typescript`; Pydantic is the source of truth |
| Secrets | Secret Manager |
| Observability | **GCP only:** JSON logs in Cloud Logging, ADK OpenTelemetry traces in Cloud Trace, billing budget alert. No Langfuse etc. `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false` on Cloud Run (prompts hold allergy/diet data; full content only in Firestore, where "Delete profile" removes it) |
| Packages | `uv` (Python 3.12/3.13 to match the Cloud Run image; local machine has 3.15), `pnpm` (frontend) |
| Region | `europe-west2` for Cloud Run + Firestore; Vertex location set separately if a model needs `global` |

Cloud Run rather than Agent Runtime: agent + REST API in one service keeps deploy and debugging simple. Revisit if managed sessions/memory are needed.

## 4. Repository layout (monorepo)
```
CLAUDE.md, HANDOFF.md
frontend-design/          # mockups (the wireframes) + user flow
docs/                     # README.md (index), progress.md, api-contract.md, guides/, learning/, handovers/, archive/
backend/
  pyproject.toml, Dockerfile, evals/, tests/
  app/
    main.py               # FastAPI app, routers, CORS + `Main` (owns the ADK Runner: run_agent/stream_agent, AgentTrace,
                          #   pre/post-processing: profile, allergen check, sources, metadata); routers use request.app.state.main
    auth.py               # Firebase ID token verification (`CurrentUser`)
    errors.py             # ErrorResponse docs helper (+ exception handlers)
    config.py             # pydantic-settings (model name, MOCK_LLM, limits)
    databases/firebase.py # Firestore client + repositories
    vocab/                # allergens, diets, cuisines, ingredients + synonyms
    models/               # Pydantic: common, profile, memory, recipe, chat, event, export, trace
    routers/              # me, profile, vocab, chats, recipes, feedback
    events.py, features.py
    recommend/            # CandidateSource / Ranker protocols + heuristics
    profile_context.py    # build_profile_context(): the only way agents see the profile
    agents/
      food_agent/         # agent.py (root_agent; rarely changes), prompts.py (thin core), tools.py (tool pool), skills/<name>/
      memory/             # MemoryTools + MemoryOperations (grouping, markdown)
    safety/allergens.py   # deterministic allergen + diet check
frontend/                 # app/ (/, /onboarding, /chats/[id], /saved, /recipes/[id], /profile), components/, lib/, public/manifest.json
infra/                    # setup.sh (APIs, SAs, IAM, secrets), firestore.rules, cloudrun-env.yaml
.github/workflows/        # optional deploy on push
```

## 5. Data model (Firestore)
**Why Firestore:** small structured records updated often; queries, partial updates, transactions (rate limit), Auth-tied rules, free tier, zero idle cost. Cloud Storage only for whole files (eval outputs, exports, model files). Analytics: export events to BigQuery later (paid, ask first).

### Layers
| Layer | Holds | MVP | Later |
|---|---|---|---|
| 1. Stated profile | What the user told us, **structured** | `users/{uid}` with `schema_version` | New optional fields |
| 1b. Memory | Free text from user or agent | `about_me` on `users/{uid}` + `users/{uid}/memories/{id}` | Retrieval/summaries only if it outgrows the prompt |
| 2. Event log | Everything the user did | Append-only `users/{uid}/events` | Exported to BigQuery for training |
| 3. Derived features | What we inferred | `user_features/{uid}`, **rebuilt from events** | Embeddings/model outputs, same slot |
| 4. Profile view | What agents see | `build_profile_context(uid)` | Same function, richer inputs |

Agents only ever see `build_profile_context()`. **Rule:** anything code relies on (allergies, diets, filters, recommender features) is a structured field; what only the LLM reads (tastes, quirks, formatting wishes, reactions) may be free text.

### Collections
```
users/{uid}                        # profile (1) + about_me (1b)
users/{uid}/memories/{memoryId}    # memory notes (1b)
user_features/{uid}                # derived (3), rebuildable
users/{uid}/recipes/{recipeId}     # every generated recipe + metadata + user_state; chat_id; parent_recipe_id for tweak versions
users/{uid}/chats/{chatId}[/messages/{messageId}]
users/{uid}/runs/{requestId}       # AgentTrace per run (planned)
users/{uid}/events/{eventId}       # append-only (2); all users at once via collection_group("events")
usage/{uid}_{yyyymmdd}             # daily generation counter
```
Events are a subcollection, so they don't count toward the user doc's 1 MiB cap. Each event keeps `uid` as a field, so a collection-group export gives the pooled training table; the name `events` is used for nothing else. Clients must never write to `users/{uid}/events` (backend only; see §9 rules).

### Vocabularies (`app/vocab/`)
Every preference and recipe attribute uses a fixed-vocabulary ID (usable as a feature): allergens = UK 14 + `other`; diets (vegetarian, vegan, pescatarian, halal, kosher, gluten_free, dairy_free…); ~40 cuisines; ~300 canonical ingredients with a synonym map shared with the allergen checker. Unknown values → `other` and are logged so vocabularies can grow.

### UserProfile (layer 1)
```python
class HardConstraints(BaseModel):     # enforced in code, never only in the prompt
    allergens: list[AllergenId]
    dietary_rules: list[DietId]
class SoftPreferences(BaseModel):     # weights in [-1, 1]; onboarding chips set ±0.5
    cuisines: dict[CuisineId, float] = {}
    ingredients: dict[IngredientId, float] = {}
    spice_tolerance: Literal["none", "mild", "medium", "hot"] | None = None
class Practical(BaseModel):
    cooking_skill: Literal["beginner", "intermediate", "advanced"] | None = None
    equipment: list[EquipmentId] = []
    typical_time_minutes: int | None = None
    household_size: int | None = None
    budget_level: Literal["low", "medium", "high"] | None = None
class UserProfile(BaseModel):
    schema_version: int = 1
    hard: HardConstraints
    soft: SoftPreferences = SoftPreferences()
    practical: Practical = Practical()
    about_me: str | None = None       # user-written free text (onboarding "Anything else?", profile page)
    created_at: datetime; updated_at: datetime
```
New fields are always optional with defaults (old docs keep loading). Soft weights are **cold-start priors** a future model blends with what it learns.

### Memory (layer 1b)
`about_me` (user's own words) + **memory notes** the agent writes via `remember` / `forget` / `update_memory` tools ("prefers grams", "has a wok, no oven", "last curry too salty").
```python
class MemoryEntry(BaseModel):          # one doc per note at users/{uid}/memories/{id}
    id: str; order_num: int; section: str; content: str
    created_at: datetime; last_updated: datetime
    source: Literal["agent", "user"]
# Built at read time only, never stored:
class MemorySection(BaseModel):  id: str; section: str; entries: list[MemoryEntry]
class MemoryDoc(BaseModel):      id: str; sections: list[MemorySection]   # id = uid
```
Rules:
- **One note per fact**, never a blob the LLM rewrites: nothing silently lost, each note visible and deletable.
- **Wiki-style sections:** seed list ("Tastes", "Kitchen & equipment", "Household", "Formatting", "Past recipes"); the agent may add one when none fits. The prompt shows existing section names so they're reused. Sections are only a field (no section docs). `build_profile_context()` groups by section and renders markdown (`## Section` + bullets with note ids) via `MemoryOperations.build_memory_doc` / `convert_to_markdown` (`app/agents/memory/utils.py`).
- **Never holds hard constraints:** an allergy/diet in chat → the agent proposes adding it to `hard` (user confirms; UI decided in Slice 2), because the checker only enforces structured fields.
- On the profile page ("What the assistant remembers"), in "Download my data", removed by "Delete profile".
- Whole into the prompt, no vector search; cap `MAX_MEMORIES = 100`.
- Not Vertex AI Memory Bank / managed memory (paid, data outside `users/{uid}`, built for Agent Runtime). Revisit later; ask first.

### Event (layer 2)
```python
class Event(BaseModel):
    event_id: str; uid: str; ts: datetime
    type: Literal["impression", "view", "save", "unsave", "cooked", "thumbs_up", "thumbs_down", "swap", "regenerate", "dismiss"]
    item_type: Literal["recipe", "restaurant"]   # restaurant reserved
    item_id: str
    item_features: dict      # snapshot: cuisine_id, ingredient_ids, minutes, spice, difficulty
    context: dict            # request text, time of day, (later) location bucket
    request_id: str
    source: str              # "llm_v1", "heuristic_v1"…
    position: int | None     # rank shown
```
- **Log impressions** (else "didn't like" ≡ "never saw").
- **Snapshot `item_features`**: recipes are one-offs, so learning is over attributes.
- **`source` + `position` from day one** (model comparison, position bias).

### Derived features (layer 3)
`features.rebuild(uid)` recomputes `user_features/{uid}` from events: time-decayed counts/scores per cuisine and ingredient + rejected-ingredients list. Deterministic, no LLM; always rebuildable, so logic or model can change and be recomputed.

### Recipe documents
Store `Recipe.model_dump()` + generation metadata: user prompt, model, prompt/pipeline version, research notes, grounding sources, token counts, latency, allergen check result, `schema_version`; `parent_recipe_id` for tweaks. Doubles as debug, eval and training data.

## 6. Recipe agent

### Behaviour
- Input: the user's text + `build_profile_context(uid)` (loaded server-side, never from the client).
- Researches ideas/technique via Search grounding, writes an **original** recipe (no copying), links the sources.
- Output: a `Recipe` (**structured core + flexible text slots**) + a conversational `message`; rendered as a card.

### Recipe schema
The core is what code relies on (allergen check, filters, scaling, features); the slots carry tone, nuance and per-user formatting. **The LLM never invents fields** (couldn't be rendered, typed or evaluated); its catch-all is `notes`.
```python
class Ingredient(BaseModel):
    name: str; ingredient_id: IngredientId | None; quantity: float | None; unit: str | None; notes: str | None
class Step(BaseModel):                    # flexible slot
    text: str                             # markdown
    tip: str | None = None
    timer_minutes: int | None = None      # later: tap-to-start timer
class RecipeNote(BaseModel):              # catch-all slot
    title: str; body: str                 # e.g. "Why this works", "No oven?"; body is markdown
class Recipe(BaseModel):
    # structured core
    schema_version: int = 1
    title: str; summary: str; cuisine_id: CuisineId; servings: int
    prep_minutes: int; cook_minutes: int
    difficulty: Literal["easy", "medium", "hard"]
    spice_level: Literal["none", "mild", "medium", "hot"]
    ingredients: list[Ingredient]         # EVERY ingredient used anywhere
    main_ingredient_ids: list[IngredientId]
    equipment: list[str]
    dietary_tags: list[DietId]
    allergens_present: list[AllergenId]   # model's declaration, re-checked in code
    sources: list[SourceLink]             # {title, url}: system-owned, filled by code from grounding (LLM leaves empty)
    # flexible slots
    steps: list[Step]
    notes: list[RecipeNote] = []
    substitutions: list[str]
    suggested_tweaks: list[str]           # short chips under the card
# Agent RecipeReply and API RecipeContent add `message: str` (markdown, shown above the card;
# also explains what changed in a tweak).
```
| Need | Goes in |
|---|---|
| Allergen check, filters, scaling, features | structured core |
| Tone, nuance, clarifications | `Step.text`, `Step.tip` |
| Extra LLM-chosen sections | `notes` |
| What changed in a tweak | `message` |
| Per-user formatting ("grams", "short steps") | memory → prompt → applied in core (units) and slots (wording) |

### Agent design: one agent with skills
1. `food_agent` = one ADK `Agent`: `tools=[GoogleSearchTool(bypass_multi_tools_limit=True), SkillToolset(...), memory tools]`, `output_schema` = wrapper around a **plain** union `RecipeReply | TextContent` (Gemini rejects `oneOf` + discriminator). It chooses text vs recipe.
2. **Thin core, every capability a skill**, so features are added as folders:
   - **Core instruction** (`prompts.py`): identity; the profile is always given and hard constraints are never broken; when to ask vs act; "pick the skill that fits, else answer briefly in text"; memory rules (what's worth remembering; never allergies/diets). No recipe content. The profile is injected by the instruction function on every call, **never as a skill**.
   - **Skills** (`skills/<name>/SKILL.md`): one per **user intent**, not workflow step (research is a step inside `recipe-creation`). Description says when to use it *and when not*; procedure in the body; rare detail in `references/`; tools unlocked via `adk_additional_tools`. MVP: `recipe-creation`, `recipe-tweaks`.
   - **Tool pool** (`tools.py`) → `SkillToolset(additional_tools=...)`: a tool is visible only once its skill loads. Always-on: Google Search, and the memory tools `remember(content, section)` / `forget(memory_id)` / `update_memory(memory_id, content)` (any conversation can reveal a preference; uid comes from the request, never the model).
   - Discovery: `SkillDiscoveryMode.EAGER` (catalog in the prompt).
   - **Adding a feature:** (1) skill folder; (2) new tools in `tools.py`; (3) new reply type in the `models/chat.py` union + frontend card; (4) post-check in `Main`; (5) routing evals. Only (1) and (5) are always needed.
   - **Safe-extension rules:** post-checks keyed on **reply kind**, not skill (allergen check runs on every `RecipeContent`); a test checks every `adk_additional_tools` name exists in the pool (wrong names are skipped **silently**); anything mandatory lives in code.
   - **Known costs:** (a) ~1 extra model call per message for `load_skill` (ADK 2.15 can't pre-load); if too slow, move the main skill's procedure into the core. (b) Routing degrades silently as skills compete; routing evals guard it. (c) One model/config/schema for all skills; (d) every skill sees the whole profile and all unlocked tools. (c)/(d) signal a sub-agent (step 7).
3. **VERIFY:** Search grounding + structured output is preview on Gemini 3; `grounding_metadata` may be empty. If sources are missing, call search via `AgentTool(search_agent, propagate_grounding_metadata=True)`. (Seen so far: with `bypass_multi_tools_limit`, ADK wraps Search as a `google_search_agent` call; queries come through, chunks/URLs not yet checked.)
4. **Safety is never a skill**; checks run in code in `Main`.
5. **Post-generation (plain Python):** `safety/allergens.py` checks ingredients and `allergens_present` against hard constraints via the synonym map, and scans free text (`message`, step text/tips, `notes`, `substitutions`) as a backstop. Fail → regenerate once with an explicit correction; fail again → error. **Never show a recipe that fails.** (Thinking text is not covered.)
6. Fill `sources` from grounding metadata. **VERIFY** Google's Search grounding display requirements (suggestions/attribution) and comply in the UI.
7. **Extension path (not MVP):**

   | New feature is… | Build as | Who decides it's used | Who replies |
   |---|---|---|---|
   | food intent, same model/output/profile needs | **skill** in `food_agent` | model, from description | `food_agent` |
   | other domain whose result feeds a food answer | **sub-agent via `AgentTool`** (own model/tools/schema, smaller context) | model, as a tool | `food_agent` |
   | other domain with its own UI entry point | **separate agent, own endpoint** | code (UI choice) | that agent |

   With several top-level agents add a **router**: plain code when the UI says the intent, LLM router only for truly ambiguous free text. Avoid ADK `sub_agents=` transfer (clashes with fixed schema, per-request sessions, one SSE stream). Sub-agent costs: added latency, routing problem moves up, child only knows what it's passed (**VERIFY** what `AgentTool` forwards), plumbing for progress, sources and output mapping.

### ADK sessions
`InMemorySessionService` per request; Firestore is the only source of truth (not ADK's `FirestoreSessionService`, which copies conversations outside `users/{uid}`). Use `run_async`, not `Runner.run()`, in FastAPI. **VERIFY** session service options when revisiting.

### Recommendation pipeline
```
candidates = source.retrieve(user, context)    # MVP: the LLM recipe pipeline
candidates = hard_filter(candidates, profile)  # deterministic, always runs
ranked     = ranker.rank(user, candidates)     # MVP: pass-through / weighted heuristic
final      = llm_rerank_and_explain(ranked, extra_vars)   # later
```
`CandidateSource` and `Ranker` are Protocols in `app/recommend/`; a model-backed `Ranker` later replaces the heuristic with nothing else changing. Firestore vector search can later hold embeddings.

### Chat sessions
Users work in chats. Each assistant reply's content is a discriminated union on `kind` (`"recipe"`, `"text"`; `"restaurants"` later). A tweak is the next message: the backend loads the last few messages from Firestore and passes them with `build_profile_context()`.
- **Altering a recipe** → a **complete new recipe** (`StoredRecipe` with `parent_recipe_id`) + `message` explaining the change; never a patch (fragile; the allergen check must see the whole recipe).
- **Guidance without a new recipe** ("my sauce split") → `text` reply (markdown).
- **Clear session** empties messages + unsaved recipes; keeps saved recipes, events, profile.

### Endpoints
Defined in `backend/app/routers/` (browse at `/docs`); shapes in `backend/app/models/`; behaviour notes + screen → field mapping in [docs/api-contract.md](docs/api-contract.md). SSE via FastAPI's `fastapi.sse.EventSourceResponse` (≥ 0.135). `GET /me`, `PUT /profile`, `GET /profile/export`, `DELETE /profile/activity`, `DELETE /profile`, `GET /vocab`, `POST|GET /chats`, `GET /chats/{id}`, `POST /chats/{id}/messages` (SSE), `POST /chats/{id}/clear`, `GET /recipes`, `GET /recipes/{id}`, `PUT|DELETE /recipes/{id}/save`, `POST /feedback`. Errors checkable up front (404/429) go in dependencies before the stream; failures mid-generation are an in-stream `ErrorEvent`.
If pilots see generations that never finish (mobile browsers drop backgrounded SSE), switch to status updates in a `generations/{id}` doc the client listens to.

### Feedback loop
- `POST /feedback` `{item_id, type: thumbs_up|thumbs_down|cooked|swap, detail?}` writes an event and updates the recipe's `user_state`.
- Events are append-only **except** the user's own "Clear activity history" / "Delete profile".
- The backend logs `impression`, `view`, `save`, `regenerate` itself.
- `features.rebuild(uid)` after feedback or lazily before generation; a compact summary goes into `build_profile_context()`. No LLM for this.

### Mock mode
`MOCK_LLM=true` → `POST /chats/{id}/messages` returns a fixed recipe (still streaming status events). For frontend work and tests.

## 7. Restaurant recommendations (deferred)
Prepared for: `item_type: "restaurant"`, the `CandidateSource`/`Ranker` interface, a `users/{uid}/places` collection. When picked up:
- `POST /restaurants/recommend` `{lat, lng, occasion?, max_distance_km?, price?}`.
- One Gemini call with **Google Maps grounding** (`lat_lng`) + profile. **VERIFY** regions and response shape (`groundingChunks` maps entries: `uri`, `placeId`, `title`). Fallback: Places API (New) Text Search, then Gemini ranks and explains.
- Optional coarse `home_location` (with permission) on the profile.
- Where it lives (§6 step 7): in chat → `restaurant-recs` skill unlocking a Maps tool + `"restaurants"` reply kind; own screen → separate agent routed by code. **VERIFY** Maps + Search grounding in one agent.

## 8. Frontend
- **Mockups = wireframes:** `frontend-design/Food App Mockups-png/` (9 screens + user flow), mapped field-by-field in `docs/api-contract.md`. The sign-in mockup's email/password is out of scope.
- Mobile-first (good at 375px); desktop uses a sidebar layout.
- Screens:
  - **Sign-in** (Google only).
  - **Onboarding:** < 90 s, ~6 screens of chips/toggles, all skippable except allergens and diets, ending with optional "Anything else we should know?" (`about_me`). Fallback: single-page form.
  - **App shell:** sidebar (drawer on mobile): New session, Chat / Saved / Profile, sessions list, "Recipes left today", user name.
  - **Home / new session:** "What do you want to cook?" box, Recipe/Restaurants (soon) toggle, serves + max-time controls, suggestion cards, recent recipes.
  - **Session (chat):** user messages and recipe cards (`message` above; ingredients; method with tips; `notes`; sources; allergen badges; save, "cooked it", thumbs), tweak chips, "Clear session" confirm. Free text renders as **sanitised markdown (no raw HTML)**.
  - **Saved:** cards with client-side search and filters.
  - **Profile:** personal details, food rules, preferences, "About me", "What the assistant remembers" (each note deletable), data and privacy (download, clear history, delete).
- Progress UX while generating (live thinking + status chips); skeleton states everywhere.
- PWA: manifest + icons only, no service worker.
- `lib/api.ts`: typed client from generated OpenAPI types, attaches the Firebase ID token. The frontend never talks to Firestore directly (except possibly a `generations/{id}` listener).

## 9. Security, cost and ops
- Every route except health checks needs a valid Firebase ID token; `uid` only from the token.
- Firestore rules: users read/write only `users/{their uid}/**`; everything else denied to clients. Backend uses the Admin SDK with a service account.
- Memory notes and `about_me` are personal data: in export, deleted with the profile, kept out of spans and logs (like prompts).
- Rate limit: 30 generations/user/day; increment `usage/{uid}_{yyyymmdd}` in a transaction **before** calling Gemini (failed/abandoned requests count).
- GCP billing budget alert in infra setup.
- Structured JSON logs: `uid`, `request_id`, latency, token counts, grounding usage (no user content).
- Secrets beyond ADC in Secret Manager; no keys in the frontend except the public Firebase config.
- Cloud Run SA roles: Vertex AI User, Datastore User, Secret Manager accessor, Logs Writer (+ Cloud Trace via `telemetry.googleapis.com`).

## 10. Evals (do not skip; run before every deploy)
- **Recipe evals** (`backend/evals/recipe_prompts.yaml`, 15–20 prompts + profiles): allergy edge cases (nut allergy + "pad thai", coeliac + "pasta", dairy-free + "carbonara"), vegetarian/vegan, time limits, beginner, limited equipment. Checks: schema valid, allergen check passes, time within limit, cuisine/ingredient IDs in vocab, every ingredient mentioned in `steps`/`notes`/`message` is in `ingredients`. Prints pass/fail + **latency and token cost per prompt**.
- **Routing evals:** ~5 prompts per skill with the expected skill (or "none"), including near-misses ("make it spicier" → `recipe-tweaks`, not `recipe-creation`); read activated skills from session state. Each new skill adds prompts.
- **Memory evals:** stated preference ("I always cook in grams") is remembered; small talk isn't; an allergy/diet is **never** stored as a memory (agent proposes a profile update); a remembered preference visibly changes a later recipe.

## 11. Build order
Principles: **reduce the biggest risk first** (agent quality + latency), **deploy early and keep deploying**, then **thin vertical slices** (UI + endpoint + data, then deploy). Steps 1 and 2 run as one sequence: minimal agent → deploy skeleton → vocab/safety/profile/evals before pilots. Detailed order and status: `docs/progress.md`.

- **Step 0: Screens + API contract** (done): mockups, `docs/api-contract.md`, models, stub routers (501 until implemented; routers reference models by name only until then). Done when every screen action maps to an endpoint and every field to a model field.
- **Step 1: Recipe agent** (local): `infra/setup.sh`; `app/vocab/` + `safety/allergens.py` **tests first**; grounding + structured-output check (§6.3); `food_agent` in `adk web` + pytest; eval set + runner passing; **record latency and cost per recipe**. Done when "quick vegetarian dinner for 2 under 30 minutes" with a peanut-allergy profile returns a valid `Recipe` and evals pass.
- **Step 2: Walking skeleton, deployed:** FastAPI + auth, `POST /chats`, `POST /chats/{id}/messages` on Cloud Run with ADK traces in Cloud Trace (content off; check whether it appears in Agent Platform dashboards, don't move to Agent Runtime for them); Next.js on App Hosting with Google sign-in. Done when signing in on a phone returns a recipe from production. **Every later slice ends with a deploy.**
- **Step 3: Slices**

  | Slice | Content | Target |
  |---|---|---|
  | 1. Chat + recipe card | App shell + sidebar, `GET/POST /chats`, `GET /chats/{id}`, SSE progress (`stream_agent` yields status events then the result), recipe card (core + slots as markdown), recipe stored with metadata, `MOCK_LLM`, generated TS types | 8 Dec |
  | 2. Profile | Onboarding (incl. `about_me`), `GET /me`, `PUT /profile`, `GET /vocab`, `build_profile_context()` visibly changes output; memory tools + notes in context + memory evals | 8 Dec |
  | 3. Feedback & events | Event logger, impressions/views/saves, `POST /feedback` + save buttons + `user_state`, `features.rebuild()`, `recommend/` protocols + heuristics | 15 Dec |
  | 4. Library | Saved page, profile edit (About me, view/delete memories), tweaks as new versions (`parent_recipe_id`; chat history as context moved earlier, see progress.md), clear session, export / clear history / delete profile (all cover memories) | 15 Dec |
  | 5. Pilot-ready | Rate limit + "Recipes left today", budget alert, structured logging, PWA manifest, error page, **onboard pilots** | 18 Dec |

- **Step 4: Pilot + freeze from ~18 Dec:** only critical fixes while away; feedback fixes, latency and cost review after the holiday.
- **If time slips:** keep ~18 Dec; cut onboarding polish first (single-page form), then profile edit. **Never cut** the allergen checker, evals or event logging. If the pilot can't happen before the break, move it to January rather than ship something rushed.
- **After the pilot (low priority): Agent Platform.** Agent Registry + Agent Identity, monitoring, Agent Gateway / Model Armor. Monitoring builds on the Step 2 Cloud Trace setup. Registry/identity on Cloud Run = `gcloud beta run deploy … --functional-type=agent --identity-type=agent-identity` (Preview): both flags are **permanent**; the agent principal doesn't inherit the SA's roles (re-grant first, deploy `--no-traffic`); it's org-scoped (likely needs a GCP organisation); it registers the whole service, so it fits once the agent is its own service. Gateway/Model Armor matter once there are MCP tools or agent-to-agent calls; paid, ask first.

## 12. Out of scope for MVP
Restaurants (§7), the trained recommender (designed for, not built), email-link sign-in, offline/service worker, third-party LLM tracing, BigQuery agent-analytics plugin, Memory Bank / managed memory, native app store builds, meal planning, shopping lists, social/sharing, image generation, nutrition, payments, admin dashboards.

## 13. Working agreements for Claude Code
- Check current official docs before code touching ADK, Gemini grounding, Firebase App Hosting or Cloud Run deploy (names and syntax change, e.g. Agent Engine → Agent Runtime). Latest stable Flash-tier model unless quality needs Pro; model name in config.
- Small, working, deployable increments over big scaffolds.
- Pydantic is the source of truth; TS types are generated.
- Allergen checker tests first (safety-critical).
- Agents read profile and memories only via `build_profile_context()`.
- Structured fields for what code relies on; free text only for what the LLM alone reads. Memory never holds allergies/diets. The LLM never invents schema fields; flexibility goes in `notes`, `Step.tip`, `message`.
- New agent functionality = a skill folder first; safety and anything mandatory in code; sub-agent only per §6 step 7.
- Events append-only; derived features always rebuildable from events.
- Ask before adding any new paid GCP service (incl. BigQuery) or third-party dependency outside this stack.

## 14. Current task
See [docs/progress.md](docs/progress.md).
