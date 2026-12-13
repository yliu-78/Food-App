# Project Hand-off: AI Food App (MVP)

> Context for Claude Code. This file describes the product, the decisions already made, the architecture, and the build order. Treat the **Decisions** section as settled unless I say otherwise. Treat anything marked **VERIFY** as something to check against current docs before writing code, because the Google Cloud and Gemini APIs change quickly.

---

## About me, and why this app exists

**Background.** I'm an AI engineer. Most of my work has been backend and Python, and mostly local builds: models, pipelines and scripts that run on my own machine. I have little experience deploying things to the cloud. My only frontend experience is Streamlit apps, so I've never built a separate frontend that talks to a backend over HTTP, and I haven't used TypeScript, React, Next.js or CSS frameworks.

**Why I'm building this.** It's a real product with real pilot users, but **primarily** it's how I'm **learning fullstack development, with a particular focus on deployment**: Cloud Run, Firebase, IAM, secrets, CI/CD, and running a frontend and backend as separate services. Understanding how the pieces fit together matters as much as shipping them.

**How to work with me:** see "About me and how to work with me" in [CLAUDE.md](CLAUDE.md), the single source for this. In short: learning is the main goal; I write most of the code and Claude explains and reviews.

## 1. Product summary

An AI food app. Each user has a **profile** (preferences, constraints and behaviour data), and that profile drives recipe creation.

**Recipe creation (the MVP).** The user asks for something ("quick high-protein dinner with what's in my fridge"). An LLM agent researches the web and returns an original, structured recipe tailored to the user's profile.

**Restaurant recommendations are deferred until after the MVP** (see §7). The data model and recommendation pipeline are designed so they can be added later without rework.

The profile and the behaviour data behind it are the core asset. The long-term goal is a **recommender system working alongside an LLM agent**: the recommender ranks candidates, and the agent filters and explains them using extra context. The MVP uses simple heuristics, but it is structured so that swapping in a trained model doesn't require new infrastructure (see §5 and §6).

## 2. Constraints

- **Deadline:** deployed with real pilot users by **~18 Dec 2026**, then a code freeze (I'm away on holiday from 18 Dec; *changed 2026-12-06*, was ~22 Dec with time away 28 Dec–5 Jan). A few pilot users are already signed up. The schedule is **fluid**: the timeline in §11 is the target, not a hard commitment.
- **Solo developer, spare time only** (assume about 12 hours a week). I'm an AI engineer, strong in Python, new to frontend and deployment (see "About me" above).
- **Everything runs on Google Cloud Platform**, using Google's SDKs for the agents (ADK + Gemini).
- **Web first.** Build a mobile-first, installable PWA. A native app (Expo/Capacitor wrapper) may come later and must be able to reuse the backend unchanged, so keep a clean API boundary.

## 3. Decisions (settled)

| Layer | Choice |
|---|---|
| Frontend | Next.js (App Router, TypeScript), Tailwind + shadcn/ui, mobile-first, PWA manifest (no offline caching in the MVP) |
| Frontend hosting | Firebase App Hosting (fallback: Cloud Run) |
| Auth | Firebase Auth, **Google sign-in only** for the MVP. The backend verifies Firebase ID tokens. |
| Database | Firestore (Native mode). See §5 for why. |
| Backend / agents | Python, FastAPI + Google **ADK** 2.x (Agent Development Kit), one service on **Cloud Run**. **One agent with skills** (ADK `SkillToolset`): a thin core where each capability is a skill, so features are added as folders. Sub-agents and a router are a planned extension, not in the MVP (see §6). |
| LLM | Gemini via Vertex AI (`GOOGLE_GENAI_USE_VERTEXAI=True`) |
| Web research | Gemini **Grounding with Google Search** |
| API types | TS types generated from FastAPI's OpenAPI schema with `openapi-typescript`. Pydantic is the source of truth. |
| Secrets | Secret Manager |
| Observability | **Google Cloud only:** structured JSON logs in Cloud Logging, agent traces in **Cloud Trace** via ADK's built-in OpenTelemetry export (from Step 2), plus a GCP billing budget alert. No Langfuse or other third-party tracing. `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false` on Cloud Run: prompts contain allergy/diet data, so full content lives only in Firestore (where "Delete profile" can remove it). |
| Package mgmt | `uv` (Python, pin 3.12 or 3.13 to match the Cloud Run image; the local machine has 3.15), `pnpm` (frontend) |
| Region | `europe-west2` (London) for Cloud Run and Firestore. **VERIFY** which region or `global` endpoint supports the chosen Gemini model, and set the Vertex location separately if needed. *Verified 2026-11-25: `gemini-3.5-flash` is served in `europe-west2`.* |

Why Cloud Run rather than Agent Runtime (formerly Vertex AI Agent Engine): the agents and the app's REST API can live in one service, which keeps deployment and debugging simple. We can revisit this later if we need managed sessions or memory.

## 4. Repository layout

Use a monorepo:

```
food-app/
├── CLAUDE.md                 # auto-loaded by Claude Code; imports this file + docs/progress.md
├── HANDOFF.md                # this file: the spec
├── frontend-design/          # Step 0: mockups (PNG/PDF/HTML) + user flow (these are the wireframes)
├── docs/
│   ├── README.md             # index of the docs folder
│   ├── progress.md           # session log: what's done, decisions, next steps
│   ├── api-contract.md       # Step 0: conventions, behaviour notes, screen → field mapping
│   ├── guides/               # step-by-step build guides (work), e.g. step2-api-wiring.md
│   └── learning/             # explainers + cheat sheets (my reference), e.g. fastapi-request-flow.md
├── backend/
│   ├── pyproject.toml
│   ├── Dockerfile
│   ├── app/
│   │   ├── main.py           # FastAPI app, routers, CORS, auth dependency + `Main` (owns the ADK Runner: run_agent(), AgentTrace, pre/post-processing: profile, allergen check, sources, metadata); routers reach it via `request.app.state.main`
│   │   ├── auth.py           # Firebase ID token verification (`CurrentUser` dependency)
│   │   ├── errors.py         # ErrorResponse docs helper (+ exception handlers in Step 2)
│   │   ├── config.py         # pydantic-settings (model name, MOCK_LLM, limits)
│   │   ├── db.py             # Firestore client + repositories
│   │   ├── vocab/            # fixed vocabularies: allergens, diets, cuisines, ingredients + synonyms
│   │   ├── models/           # Pydantic: common, profile, memory, recipe, chat, event, export (+ features later)
│   │   ├── routers/          # me.py, profile.py, vocab.py, chats.py, recipes.py, feedback.py
│   │   ├── events.py         # event logger (append-only)
│   │   ├── features.py       # rebuild user_features from events
│   │   ├── recommend/        # CandidateSource / Ranker protocols + heuristic implementations
│   │   ├── profile_context.py # build_profile_context(): the only way agents see the profile
│   │   ├── agents/
│   │   │   └── food_agent/   # the one ADK agent (adk web needs a folder with agent.py → root_agent)
│   │   │       ├── agent.py  # assembles core + tools + skills; rarely changes
│   │   │       ├── prompts.py # thin core instruction (identity, universal rules); no feature content
│   │   │       ├── tools.py  # tool pool: every tool a skill may unlock by name
│   │   │       └── skills/   # one folder per capability: recipe-creation, recipe-tweaks, (later) restaurant-recs
│   │   └── safety/
│   │       └── allergens.py  # deterministic allergen + diet check
│   ├── evals/                # prompt sets + scripts
│   └── tests/
├── frontend/
│   ├── package.json
│   ├── app/                  # routes: / (new session), /onboarding, /chats/[id], /saved, /recipes/[id], /profile
│   ├── components/
│   ├── lib/                  # firebase client, generated api types + client, auth context
│   └── public/manifest.json
├── infra/
│   ├── setup.sh              # gcloud commands: enable APIs, service accounts, IAM, secrets
│   └── firestore.rules
└── .github/workflows/        # optional: deploy on push to main
```

## 5. Data model (Firestore)

### Why Firestore
The app's data is mostly small, structured records that are updated often. Firestore gives us queries ("last 20 recipes, newest first"), partial updates, transactions (for the rate-limit counter), security rules tied to Firebase Auth, a free tier, and zero cost when idle. Cloud Storage only stores whole files, so it's used only for things like eval outputs, exports and future model files. Firestore is weak at analytics, so when the recommender arrives, events are exported to BigQuery (a new paid service, so ask me first).

### Design principle: layers
| Layer | Holds | MVP | Later |
|---|---|---|---|
| 1. Stated profile | What the user told us, **structured** | `users/{uid}` with `schema_version` | Same document, new optional fields |
| 1b. Memory *(added 2026-12-05)* | What the user or agent wrote down, **free text** | `about_me` on `users/{uid}` + `users/{uid}/memories/{id}` | Same; retrieval/summarising only if it outgrows the prompt |
| 2. Event log | Everything the user did | Append-only `events` collection | Exported to BigQuery for training |
| 3. Derived features | What we inferred | `user_features/{uid}`, **rebuilt from events** | Embeddings or model outputs, same slot |
| 4. Profile view | What the agents see | `build_profile_context(uid)` | Same function, richer inputs |

Agents never read raw profile fields or memories. They only call `build_profile_context()`.

**Structured vs free text, the rule:** anything code must rely on (enforcing allergies and diets, filtering, recommender features) is a structured field. Everything else that makes the agent feel personal (tastes, household quirks, formatting wishes, past reactions) can be free text, because only the LLM reads it.

### Collections
```
users/{uid}                        # stated profile (layer 1) + about_me (layer 1b)
users/{uid}/memories/{memoryId}    # agent/user-written memory notes (layer 1b)
user_features/{uid}                # derived features (layer 3), rebuildable
users/{uid}/recipes/{recipeId}     # generated recipes (saved or not) + generation metadata + user_state; chat_id points back; parent_recipe_id links tweak versions
users/{uid}/chats/{chatId}         # chat sessions (see §6 "Chat sessions")
users/{uid}/chats/{chatId}/messages/{messageId}
events/{eventId}                   # top-level, append-only (layer 2); top-level so export is one collection
usage/{uid}_{yyyymmdd}             # daily generation counter (rate limit)
```
Events are kept out of the user document because Firestore documents are capped at 1 MiB.

### Vocabularies (`app/vocab/`)
Every preference and recipe attribute refers to an ID from a fixed vocabulary, so it can be used as a feature later:
- Allergens: the UK 14, plus `other`
- Dietary rules: vegetarian, vegan, pescatarian, halal, kosher, gluten_free, dairy_free…
- Cuisines: about 40
- Canonical ingredients: start with about 300, each with a synonym map. The allergen checker shares this map.

Unknown values map to `other` and get logged, so the vocabularies can grow.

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
    about_me: str | None = None       # layer 1b: user-written free text (onboarding "Anything else?", profile page)
    created_at: datetime
    updated_at: datetime
```
New fields are always optional with defaults, so old documents keep loading. Soft weights act as **cold-start priors** that a future model blends with what it learns.

### Memory (layer 1b, added 2026-12-05)
Free-text knowledge about the user, for the LLM only. Two sources:
- **`about_me`** (on `UserProfile`): written by the user, in their own words.
- **Memory notes** (`users/{uid}/memories/{id}`): short notes the **agent** saves during chat through `remember` / `forget` tools ("prefers grams over cups", "has a wok, no oven", "found the last curry too salty").

```python
class MemoryEntry(BaseModel):          # one note = one doc at users/{uid}/memories/{id} (field names as implemented 2026-12-05)
    id: str
    order_num: int                     # position within its section, set by the writer
    section: str                       # wiki-style heading, e.g. "Kitchen & equipment"
    content: str                       # one fact per note, a sentence or two
    created_at: datetime
    last_updated: datetime
    source: Literal["agent", "user"]   # who wrote it

# Built at read time only, never stored: entries grouped by section, then one doc per user.
class MemorySection(BaseModel):  id: str; section: str; entries: list[MemoryEntry]
class MemoryDoc(BaseModel):      id: str; sections: list[MemorySection]   # id = uid
```
Rules:
- **One note per fact, never one blob the LLM rewrites.** Adding a note never touches the others, so nothing is silently lost or distorted, and the user can see and delete each one.
- **Sections, wiki-style** *(added 2026-12-05)*: each note has a `section`. There's a seed list ("Tastes", "Kitchen & equipment", "Household", "Formatting", "Past recipes"), and the agent may start a new section when none fits. The prompt always shows the existing section names so the agent reuses them instead of creating near-duplicates. Sections exist only as a field on notes (no section documents), so there's still nothing for the LLM to rewrite. `build_profile_context()` groups the notes by section and renders them as markdown (`## Section` + bullets with note ids), via `MemoryOperations.build_memory_doc` / `convert_to_markdown` in `app/agents/memory/utils.py`. Storage is structured; the presentation is markdown.
- **Memory never holds hard constraints.** If an allergy or diet comes up in chat, the agent proposes adding it to `hard` (which the user confirms; exact UI decided in Slice 2) and never stores it only as a note, because the allergen checker only enforces structured fields.
- **Visible and deletable:** the profile page lists the notes ("What the assistant remembers"); they're included in "Download my data" and removed by "Delete profile".
- Small enough to go whole into the prompt via `build_profile_context()`: no vector search. Cap the count (`MAX_MEMORIES`, currently 100) and revisit if it grows.
- Not chosen for the MVP: ADK memory services / **Vertex AI Memory Bank** (managed extraction). A new paid service, data outside `users/{uid}` (harder deletion), built around Agent Runtime. Revisit later; ask first.

### Event (layer 2)
```python
class Event(BaseModel):
    event_id: str
    uid: str
    ts: datetime
    type: Literal["impression", "view", "save", "cooked", "thumbs_up",
                  "thumbs_down", "swap", "regenerate", "dismiss"]
    item_type: Literal["recipe", "restaurant"]   # restaurant reserved for later
    item_id: str
    item_features: dict      # snapshot: cuisine_id, ingredient_ids, minutes, spice, difficulty
    context: dict            # request text, time of day, (later) location bucket
    request_id: str
    source: str              # "llm_v1", "heuristic_v1"... which system produced the item
    position: int | None     # rank in the list shown
```
Rules:
- **Log impressions.** Without them, "didn't like it" can't be told apart from "never saw it".
- **Snapshot `item_features` into each event.** Generated recipes are one-offs, so learning happens over attributes, not recipe IDs.
- **Record `source` and `position` from day one** for comparing model versions and correcting for position bias later.

### Derived features (layer 3)
`features.rebuild(uid)` recomputes `user_features/{uid}` from the event log. For the MVP it uses time-decayed counts and scores per cuisine and ingredient, plus a rejected-ingredients list. It's deterministic with no LLM. Because the features can always be rebuilt from events, we can change the logic or swap in a model and recompute everyone's features.

### Recipe documents
Store `Recipe.model_dump()` together with generation metadata: the user's prompt, model name, prompt and pipeline version, research notes, grounding sources, token counts, latency, allergen check result and `schema_version`. This doubles as debugging, eval and training data. A recipe produced by tweaking another one stores `parent_recipe_id`, so versions are linked.

## 6. Recipe agent

### Behaviour
- Input: the user's free-text request, plus `build_profile_context(uid)` (loaded server-side, never trusted from the client).
- It researches the web for ideas and technique through Google Search grounding, then writes an **original** recipe. It must not copy recipe text from websites. It includes links to the sources that inspired it.
- Output: a `Recipe` with a **structured core plus flexible text slots** (*changed 2026-12-05*, replaces "structured only, no free-form markdown"), together with a conversational `message`. The frontend renders it as a card.

### Recipe schema
**Structured core + flexible slots** (*changed 2026-12-05*). The core is what code relies on: the allergen check, filters, scaling and recommender features. The slots are where the LLM's tone, nuance, clarifications and the user's own formatting wishes go. The LLM never invents new fields (the frontend couldn't render them, the TS types couldn't describe them, and evals couldn't check them). Its "catch-all" is `notes`: a list of titled markdown sections it can add freely, which the frontend renders generically.
```python
class Ingredient(BaseModel):
    name: str
    ingredient_id: IngredientId | None   # mapped to the vocabulary
    quantity: float | None
    unit: str | None
    notes: str | None

class Step(BaseModel):                    # flexible slot
    text: str                             # markdown allowed: tone, nuance, "you'll know it's ready when…"
    tip: str | None = None                # optional aside for this step
    timer_minutes: int | None = None      # later: a tap-to-start timer

class RecipeNote(BaseModel):              # flexible slot: the catch-all
    title: str                            # the LLM's choice: "Why this works", "Make ahead", "No oven?"
    body: str                             # markdown

class Recipe(BaseModel):
    # --- structured core ---
    schema_version: int = 1
    title: str
    summary: str
    cuisine_id: CuisineId
    servings: int
    prep_minutes: int
    cook_minutes: int
    difficulty: Literal["easy", "medium", "hard"]
    spice_level: Literal["none", "mild", "medium", "hot"]
    ingredients: list[Ingredient]         # EVERY ingredient used anywhere must be listed here
    main_ingredient_ids: list[IngredientId]
    equipment: list[str]
    dietary_tags: list[DietId]
    allergens_present: list[AllergenId]   # model's declaration, double-checked by code
    sources: list[SourceLink]             # {title, url} from grounding metadata, filled by code
    # --- flexible slots ---
    steps: list[Step]
    notes: list[RecipeNote] = []
    substitutions: list[str]
    suggested_tweaks: list[str]           # short chips under the card

# The agent's reply for a recipe (agent side), and RecipeContent (API side), carry
# a `message: str` (markdown) shown above the card: the conversational part, e.g.
# "I swapped the cream for cashew because you mentioned…". It's also how the agent
# explains what it changed in a tweak.
```

| Need | Goes in |
|---|---|
| Allergen check, filters, scaling, recommender features | the structured core |
| Tone, nuance, clarifications | `Step.text`, `Step.tip` |
| Extra sections the LLM decides on | `notes` |
| Guidance when altering a recipe | `message` |
| Per-user formatting ("always grams", "short steps") | memory (§5) → prompt → applied in the core (units) and the slots (wording) |

### Agent design
**Decided 2026-11-27: a single agent with skills, not a multi-agent system.** (This replaces the earlier research→writer `SequentialAgent` design.) Checked against the ADK docs on 2026-11-27: Python ADK now allows `output_schema` together with tools (Gemini on Vertex supports this natively), and `GoogleSearchTool(bypass_multi_tools_limit=True)` (ADK ≥ 1.16) lets Search share an agent with other tools.

1. `food_agent` is one ADK `Agent` with `tools=[GoogleSearchTool(bypass_multi_tools_limit=True), SkillToolset(...)]` and `output_schema` set to a wrapper around the chat reply union (`RecipeContent | TextContent`). It decides whether to answer in text or produce a recipe.
2. *Changed 2026-11-30:* **a thin core, with every capability as a skill**, so new functionality is added as a folder rather than by editing the agent. (This replaces "core recipe-writing rules go in the main instruction".)
   - **Core instruction** (`prompts.py`): only what's true for every feature: who the agent is, that the profile is always given and hard constraints are never broken, when to ask a question instead of acting, and "pick the skill that fits; if none does, answer briefly in text". No recipe content. The profile is added by the instruction function on every call (never a skill).
   - **Skills** (`skills/<name>/SKILL.md`): one per **user intent**, not per workflow step. "Research" and "read preferences" are steps *inside* `recipe-creation`, not skills. Each has a description saying when to use it *and when not to*, the procedure in the body, rarely needed detail in `references/` (read on demand), and the tools it unlocks in `adk_additional_tools`. MVP skills: `recipe-creation`, `recipe-tweaks`.
   - **Tool pool** (`tools.py`): passed to `SkillToolset(additional_tools=...)`. Skills unlock tools by name, so a tool is only visible once its skill is loaded. Google Search stays always-on because most skills use it. *Added 2026-12-05:* the memory tools `remember(content, section)` / `forget(memory_id)` / `update_memory(memory_id, content)` (*added 2026-12-11*) are also **always-on** (on the agent, not in the pool), because any conversation can reveal a preference. They write to `users/{uid}/memories` (§5); `forget` can only touch the caller's own notes (uid comes from the request, never from the model). The core instruction says what's worth remembering, and that allergies and diets are never stored as memories.
   - **Discovery:** `SkillDiscoveryMode.EAGER`, so the skill catalog is in the prompt and there's no `list_skills` round trip.
   - **Adding a feature:** (1) a skill folder; (2) its tools in `tools.py`, if new; (3) a new reply type in the `models/chat.py` union plus a frontend card, if it returns a new kind of output; (4) a post-check in `Main` (`main.py`), if it needs code-level validation; (5) routing evals (§10). Only (1) and (5) are always needed.
   - **Rules that keep it safe to extend:** post-checks are keyed on the **reply kind**, not the skill (the allergen check runs on every `RecipeContent`, whichever skill made it); a test checks that every `adk_additional_tools` name exists in the tool pool, because a wrong name is skipped **silently**; anything that must always happen lives in code, never in a skill.
   - **Known costs:** (a) latency: ADK sessions last one request, so nearly every message pays one extra model call for `load_skill`. Measure it in the Step 1 evals; if it's too slow, move the most-used skill's procedure into the core instruction (a text move, not a redesign). Installed ADK 2.15 has no supported way to pre-load a skill. (b) Routing gets less reliable as skills are added, because descriptions start to compete, and failures are silent (a worse answer, not an error). Routing evals are the guard. (c) One model, one config and one output schema for every skill; the reply union grows with each feature. (d) Every skill sees the full profile and every unlocked tool. (c) and (d) are the signals that a feature should be a sub-agent instead (step 7).
3. **VERIFY first (Step 1):** Search grounding combined with structured output is a *preview* feature on Gemini 3, and forum reports say `grounding_metadata` can come back empty. Test `gemini-3.5-flash` in `europe-west2`. If the sources are missing, keep the single agent but call search through `AgentTool(search_agent, propagate_grounding_metadata=True)`.
4. Safety is never a skill. A skill is a prompt the LLM may or may not load, so the checks below run in code in `Main` (`app/main.py`).
5. **After generation, in plain Python:** run `safety/allergens.py`, which checks the ingredients (and the model's `allergens_present`) against the user's hard constraints using the vocabulary synonym map. *Added 2026-12-05:* because the flexible slots are free text, it also scans `message`, `steps` (text + tip), `notes` and `substitutions` for allergen synonyms as a backstop (e.g. "garnish with crushed peanuts" in a note when peanuts aren't in `ingredients`). If anything fails, regenerate once with an explicit correction. If it fails again, return an error to the user. Never show a recipe that fails the check.
6. Extract source URLs from the grounding metadata into `sources`. Also check Google's display requirements for Search grounding (search suggestions or attribution) and comply in the UI. **VERIFY.**
7. **Extension path (not in the MVP): sub-agents and a router.** When a domain is further removed from food, choose by this rule:

   | The new feature is… | Build it as | Who decides it's used | Who replies |
   |---|---|---|---|
   | a food intent with the same model, output and profile needs | a **skill** in `food_agent` | the model, from the description | `food_agent` |
   | a different domain whose result *feeds into* a food answer | a **sub-agent via `AgentTool`** (its own model, tools, schema and a smaller context, e.g. only the profile fields it needs) | the model calls it like a tool | `food_agent`, using the result |
   | a different domain with its own entry point in the UI | a **separate agent behind its own endpoint** | **code** (the user chose it in the UI) | that agent |

   Once there are several top-level agents, add a **router** in front of them: plain code when the UI already says what the user wants, an LLM router only for free-text requests whose intent really is ambiguous. Deferred for the MVP, since there is only one agent. Avoid ADK `sub_agents=` with transfer (the child takes over the conversation): it fits badly with the fixed reply schema, per-request sessions and one SSE stream. Costs to plan for with sub-agents: latency adds up (parent + child calls), the parent can still pick wrongly (the routing problem moves up a level), the child only knows what it's passed (**VERIFY** what `AgentTool` forwards: state, history), and streaming progress, grounding sources (`propagate_grounding_metadata=True`) and output mapping into the reply union need plumbing.

### ADK sessions
Use `InMemorySessionService` for the length of a single request. Firestore is the only source of truth. "Regenerate with a tweak" loads the previous recipe from Firestore and passes it in as context, so no persistent ADK sessions are needed. **VERIFY** the current session service options.

### Recommendation pipeline (the shape the recommender will slot into)
```
candidates = source.retrieve(user, context)    # MVP: the LLM recipe pipeline
candidates = hard_filter(candidates, profile)  # deterministic allergen/diet check, always runs
ranked     = ranker.rank(user, candidates)     # MVP: pass-through / weighted-preference heuristic
final      = llm_rerank_and_explain(ranked, extra_vars)   # later
```
`CandidateSource` and `Ranker` are small Python Protocols in `app/recommend/`. When the recommender arrives, a model-backed `Ranker` (and possibly a retrieval source) replaces the heuristic and nothing else changes. Later, Firestore's built-in vector search can hold recipe and user embeddings without adding a new service.

### Chat sessions (decided after the mockups, replaces "single prompt + regenerate")
The user works in **chat sessions**. Each user message gets an assistant reply whose content is a discriminated union on `kind` (`"recipe"` or `"text"`, with `"restaurants"` added later). A tweak ("make it vegetarian") is just the next message: the backend loads the last few messages from Firestore and passes them to the agent with `build_profile_context()`. ADK sessions are still per-request.

*Added 2026-12-05:* **altering a recipe** = the agent returns a **complete new recipe** (new `StoredRecipe` with `parent_recipe_id` set) plus a `message` explaining what changed. Not a patch/diff against the old one: patches are fragile, and a complete recipe means the allergen check always runs on the whole thing. **Guidance without a new recipe** ("my sauce split, help") is a `text` reply; `TextContent.text` allows markdown. "Clear session" empties a chat's messages and unsaved recipes but keeps saved recipes, events and the profile.

### Endpoints
**The endpoints are defined (as stubs) in `backend/app/routers/` and browsable at `/docs`; the shapes are in `backend/app/models/`; behaviour notes and the screen → field mapping are in [docs/api-contract.md](docs/api-contract.md).** SSE uses FastAPI's native `fastapi.sse.EventSourceResponse` (FastAPI ≥ 0.135). In summary: `GET /me`, `PUT /profile`, `GET /profile/export`, `DELETE /profile/activity`, `DELETE /profile`, `GET /vocab`, `POST|GET /chats`, `GET /chats/{id}`, `POST /chats/{id}/messages` (SSE stream), `POST /chats/{id}/clear`, `GET /recipes`, `GET /recipes/{id}`, `PUT|DELETE /recipes/{id}/save`, `POST /feedback`.
If pilots report generations that never finish (mobile browsers drop SSE connections when backgrounded), switch to writing status updates to a `generations/{id}` document that the client listens to.

### Feedback loop
- `POST /feedback` with `{item_id, type: "thumbs_up"|"thumbs_down"|"cooked"|"swap", detail?}` writes an event and updates the recipe's `user_state`.
- Events are append-only **except** for the user's own data-and-privacy actions ("Clear activity history", "Delete profile"), which delete that user's events.
- The backend also logs `impression`, `view`, `save` and `regenerate` events itself.
- `features.rebuild(uid)` updates `user_features/{uid}`, either after feedback or lazily before generation. A compact summary goes into the agent prompt through `build_profile_context()`. Don't use an LLM for this in the MVP.

### Mock mode
`MOCK_LLM=true` in config makes `POST /chats/{id}/messages` return a fixed recipe (still streaming the status events). Use it for frontend work and tests so they don't cost Gemini calls.

## 7. Restaurant recommendations (deferred until after the MVP)

Not part of the MVP. Already prepared for: `item_type: "restaurant"` in events, the `CandidateSource`/`Ranker` interface, and the `users/{uid}/places` collection. When it's picked up:
- `POST /restaurants/recommend` with `{lat, lng, occasion?, max_distance_km?, price?}`.
- One Gemini call using **Google Maps grounding** with `lat_lng` set, with the profile in the prompt. **VERIFY** regional availability and response shape (`groundingChunks` maps entries carry `uri`, `placeId` and `title`).
- Fallback: Places API (New) Text Search, then have Gemini rank and explain the results.
- Add `home_location` (coarse, with permission) to the profile as an optional field.
- Where it lives (decide when picked up, using the rule in §6 step 7): asked for in chat → a `restaurant-recs` skill in `food_agent` that unlocks a Maps tool, plus a `"restaurants"` reply kind; its own screen/endpoint → a separate agent routed by code. **VERIFY** whether Maps grounding can be combined with Search grounding (and unlocked via a skill) in one agent.

## 8. Frontend requirements

- **Mockups (the wireframes) are in `frontend-design/Food App Mockups-png/`**: 9 screens, plus the user flow. Every field and button is mapped to the API in [docs/api-contract.md](docs/api-contract.md). The sign-in mockup still shows email/password, which is out of scope (Google only).
- Mobile-first, so it must look good at 375px width. Desktop uses a sidebar layout (see the mockups).
- Screens:
  - Landing / sign-in (Google only)
  - Onboarding (multi-step, under 90 seconds: about 6 screens, mostly chips and toggles, everything except allergens and dietary rules skippable), ending with an optional free-text "Anything else we should know?" (`about_me`). **Fallback if time is short:** a single-page form.
  - App shell: a sidebar (a drawer on mobile) with New session, Chat / Saved / Profile, the sessions list, "Recipes left today" and the user's name
  - Home / new session: a "What do you want to cook?" prompt box with a Recipe/Restaurants (soon) toggle, serves and max-time controls, suggestion cards and recent recipes
  - Session (chat): user messages and recipe cards (the agent's `message` above the card; ingredients; method with per-step tips; `notes` sections; sources; allergen badges; save, "cooked it", thumbs), tweak chips, a "Clear session" confirm dialog. Free-text slots render as **markdown with a sanitising renderer (no raw HTML)**.
  - Saved: recipe cards with client-side search and filters
  - Profile edit: personal details, food rules, preferences, "About me" (free text), "What the assistant remembers" (memory notes, each deletable), and data and privacy (download, clear history, delete)
- Progress UX while a recipe generates. Its design depends on the latency measured in Step 1. Skeleton states everywhere.
- PWA: manifest and icons for installability only. No service worker caching in the MVP.
- `lib/api.ts`: a typed client using the generated OpenAPI types that attaches the Firebase ID token to every request. The client talks to the backend API only, never Firestore directly (except possibly a `generations/{id}` status listener, see §6).

## 9. Security, cost and ops

- Every backend route except health checks requires a valid Firebase ID token. The `uid` comes from the token only.
- Firestore rules: a user can only read and write `users/{their uid}/**`. Everything else is denied to clients. The backend uses the Admin SDK with a service account.
- Memory notes and `about_me` are personal data: included in "Download my data", deleted by "Delete profile", and (like prompts) kept out of trace spans and logs.
- Rate limit: 30 recipe generations per user per day. Increment `usage/{uid}_{yyyymmdd}` in a transaction **before** calling Gemini, so failed or abandoned requests still count.
- Set a GCP billing budget alert during infra setup (`infra/setup.sh` should print a reminder or create it).
- Structured JSON logging with `uid`, `request_id`, latency, token counts and grounding usage.
- Keep secrets (if any beyond ADC) in Secret Manager. No API keys in the frontend apart from the public Firebase config.
- Cloud Run service account roles needed: Vertex AI User, Datastore User, Secret Manager accessor, Logs Writer.

## 10. Evals (lightweight, do not skip)

`backend/evals/recipe_prompts.yaml` holds 15–20 prompts paired with profiles. They must include:
- Allergy edge cases (nut allergy plus "pad thai", coeliac plus "pasta", dairy-free plus "carbonara")
- Vegetarian or vegan requests, time limits, beginner skill level and limited equipment

A script runs them all and checks: schema validity, allergen check passes, time within the limit, that cuisine and ingredient IDs map to the vocabulary, and that every ingredient mentioned in the free-text slots (`steps`, `notes`, `message`) appears in `ingredients`. It prints a pass/fail table along with **latency and token cost per prompt**. Run it before every deploy.

**Routing evals** (from the skills design, §6 step 2): about 5 prompts per skill, each with the skill that should load (or "none"), including near-misses (e.g. "make it spicier" must load `recipe-tweaks`, not `recipe-creation`). The check reads which skills were activated from session state. Every new skill adds its prompts here, because adding a skill can break routing for the existing ones.

**Memory evals** (added 2026-12-05): a few chat turns per case, checking the memory tools are used sensibly: a stated preference ("I always cook in grams") gets remembered; small talk doesn't; an allergy or diet mentioned in chat is **never** stored as a memory and the agent proposes adding it to the profile instead; a remembered preference visibly changes a later recipe.

## 11. Build order and milestones

Principles: **reduce the biggest risk first** (the recipe agent's quality and latency), **deploy early and keep deploying** (so GCP issues show up one at a time), then build in **thin vertical slices** (UI + endpoint + data for one feature, then deploy).

*Changed 2026-11-29:* Steps 1 and 2 run as one sequence. First a minimal agent (grounding test, bare `food_agent`, `Main` in `main.py`), then the Step 2 skeleton is deployed, then the rest of Step 1 (vocab, allergen safety, profile context, evals) is done before pilot users arrive. The detailed order is in `docs/progress.md`.

Timeline assumes about 12 hours a week and is fluid.

### Step 0: Screen sketches and API contract (~2–3h), to 1 Dec. Models + stub routers drafted 21 Nov; awaiting review
Status: mockups are in `frontend-design/`, the contract is in `docs/api-contract.md`, the models are in `backend/app/models/` and the stub routers in `backend/app/routers/` (tests: `backend/tests/`).
Gets the benefit of designing frontend-first without building the frontend first.
- Wireframes: the mockups in `frontend-design/`, showing what data each screen shows and which actions it has (no separate `docs/wireframes.md`).
- The Pydantic models in `app/models/` plus stub routers in `app/routers/`: every endpoint's path and request/response shapes, browsable at `/docs`, with nothing implemented (each returns 501). Until a route is implemented it uses models by name only, so the models can still change. `docs/api-contract.md` holds the conventions and the screen → field mapping.
- Done when: every screen action maps to an endpoint and every displayed field maps to a model field.

### Step 1: Recipe agent spike (backend, local only), to 1 Dec
1. `infra/setup.sh`: project config, enable APIs (Vertex AI, Cloud Run, Cloud Build, Artifact Registry, Firestore, Secret Manager, Firebase), service account and IAM.
2. `app/vocab/` and `safety/allergens.py` **with tests written first**.
3. Grounding + structured-output test (§6 step 3), then the single `food_agent` running in `adk web`, plus a pytest.
4. Eval set and runner, passing.
5. **Write down the measured latency and cost per recipe.** These decide the progress UX in Slice 1.
- Done when: "quick vegetarian dinner for 2 under 30 minutes" with a peanut-allergy profile returns a valid `Recipe`, and the evals pass.

### Step 2: Walking skeleton, deployed, to 1 Dec (slipped; in progress)
*Status 2026-12-08:* backend live on Cloud Run; frontend deploy to App Hosting and the phone test remain. Guide: `docs/guides/step2c-deploy.md`.
Deliberately tiny, but every connection in the stack runs in production.
- Backend: FastAPI with the auth dependency, `POST /chats` and `POST /chats/{id}/messages` (non-streaming JSON is fine here; SSE comes in Slice 1), on Cloud Run, with ADK's OpenTelemetry export to Cloud Trace switched on (message content off). Afterwards, check whether a Cloud Run agent appears in the Agent Platform observability dashboards. Don't move to Agent Runtime just to get them.
- Frontend: Next.js on Firebase App Hosting with Google sign-in, a text box, and the raw JSON response on screen.
- Done when: signing in on a phone and submitting a prompt returns a recipe from production. **From here on, every slice ends with a deploy.**

### Step 3: Vertical slices
| Slice | Content | Target |
|---|---|---|
| 1. Chat + recipe card | App shell and sidebar, `GET/POST /chats`, `GET /chats/{id}`, SSE progress chips (`run_agent` becomes an async generator that yields status events from ADK's event loop and ends with a final result event; `handle_message` passes the status events through and handles the result; replaces the dict return), recipe card UI (structured core + flexible slots: `message`, step tips, `notes`, as markdown), recipe stored with generation metadata, `MOCK_LLM` mode, generated TS types | to 8 Dec |
| 2. Profile | Onboarding (incl. `about_me`), `GET /me`, `PUT /profile`, `GET /vocab`, `build_profile_context()` feeding the agent, so the profile visibly changes the output; **memory**: `remember`/`forget` tools, `users/{uid}/memories`, notes in the profile context, memory evals | to 8 Dec |
| 3. Feedback & events | Event logger, impressions/views/saves, `POST /feedback` + save buttons with `user_state`, `features.rebuild()`, `recommend/` protocols with heuristic implementations | to 15 Dec |
| 4. Library | Saved page (`GET /recipes`), profile edit (incl. "About me" and viewing/deleting memories), tweaks as follow-up messages (chat history as context; new version with `parent_recipe_id`), clear session, data and privacy (export, clear history, delete profile; all three cover memories) | to 15 Dec |
| 5. Pilot-ready | Rate limit + "Recipes left today", budget alert, structured logging, PWA manifest, error page, then **onboard pilot users (by ~18 Dec)** | to 18 Dec |

### Step 4: Pilot and freeze, from 18 Dec
*Changed 2026-12-06:* the pilot starts as I leave on holiday, so there's no fix window before the break. Code freeze from launch; only critical fixes while away. Fixing pilot feedback, improving latency and reviewing costs move to after the holiday.

**If time slips:** keep the pilot launch at around 18 Dec and cut onboarding polish first (use the single-page form fallback), then profile edit. Never cut the allergen checker, the evals or event logging. If the pilot can't happen before the break, move it to January rather than shipping something rushed.

### After the pilot (low priority): Gemini Enterprise Agent Platform integration
*Added 2026-12-06.* Goal: the agent registered in **Agent Registry** with its own **Agent Identity**, Agent Platform **monitoring**, and **Agent Gateway / Model Armor** protections. Not before the pilot. Details and sources: `docs/progress.md` → Later.
- **Monitoring** is already started: Step 2 exports ADK traces to Cloud Trace, which the Agent Platform views read. Step 2 checks whether a Cloud Run agent appears in the dashboards.
- **Registry + identity** on Cloud Run is `gcloud beta run deploy … --functional-type=agent --identity-type=agent-identity` (Preview as of Dec 2026). Before doing it: both flags are permanent once set; the new agent principal doesn't inherit the service account's roles (re-grant them first, deploy with `--no-traffic`); the principal is org-scoped, so the project likely needs a Google Cloud organisation; the flag registers the whole service, so it fits best once the agent runs as its own service (e.g. A2A, the §6 step 7 extension path).
- **Agent Gateway + Model Armor** become worthwhile when the agent gets MCP tools or talks to other agents. New paid services: ask first (§13).

## 12. Out of scope for MVP
Restaurant recommendations (deferred, see §7), the trained recommender model (designed for, not built), email-link sign-in, offline support / service worker caching, third-party LLM tracing (Langfuse etc.), the BigQuery agent-analytics plugin, Vertex AI Memory Bank / managed memory services (memory is our own Firestore notes, §5), native app store builds, meal planning, shopping lists, social and sharing, image generation, nutrition calculation, payments, admin dashboards.

## 13. Working agreements for Claude Code
- Before writing code that touches ADK, Gemini grounding, Firebase App Hosting or Cloud Run deploy commands, **check the current official docs**. Model names, SDK syntax and product names (for example "Agent Engine" becoming "Agent Runtime") have changed recently. Use the latest stable Gemini Flash-tier model for generation unless quality requires Pro, and keep the model name in config.
- Prefer small, working, deployable increments over big scaffolds.
- Pydantic models are the source of truth. TS types are generated from the OpenAPI schema.
- Write tests for the allergen checker first, because it's the safety-critical piece.
- Agents read the profile (and memories) only through `build_profile_context()`.
- Structured fields for anything code relies on; free text (memory, recipe slots) only for what the LLM alone reads. Memory never holds allergies or diets. The LLM never invents new schema fields; new flexibility goes into the existing slots (`notes`, `Step.tip`, `message`).
- New agent functionality is a skill folder first (§6 step 2). Safety and anything mandatory stay in code. A sub-agent only when §6 step 7 says so.
- Events are append-only. Derived features must always be rebuildable from events.
- Ask me before adding any new paid GCP service (including BigQuery) or third-party dependency outside this stack.

## 14. Current task
See **[docs/progress.md](docs/progress.md)** for what's done and what's next. (Step 0, the models and stub routers, has been drafted and is awaiting review.)
