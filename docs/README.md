# docs/

| Where | What goes there |
|---|---|
| `progress.md` | **Project state**: what's done, decisions, next steps, session log. Loaded every session via `CLAUDE.md`. |
| `api-contract.md` | **The API contract**: conventions, behaviour notes, screen → field mapping. (The Pydantic models are the source of truth.) |
| `guides/` | **Work**: step-by-step build guides to follow, one per chunk of work. Each ends with a checklist. |
| `handovers/` | **Session handovers**: one dated note per big session (what changed, what's verified, exact next steps, gotchas). The newest is linked from `progress.md`. |
| `archive/` | **Old state**: past versions of `progress.md` (full log, older decisions) and `HANDOFF.md` (with dated change notes). Not loaded each session; read when you need history. |
| `learning/` | **Learning**: explainers and cheat sheets for my own reference, kept after the work is done. |

## guides/
- [step2-api-wiring.md](guides/step2-api-wiring.md): connecting the agent to the API with Firestore (Step 2, parts A–F).
- [step2c-deploy.md](guides/step2c-deploy.md): deploying the walking skeleton: backend on Cloud Run (Dockerfile, ignore files, env vars, Cloud Trace), frontend on Firebase App Hosting, connecting them (CORS, authorized domains), the phone test. Progress items 9–11.
- [step2b-memory-and-flexible-recipe.md](guides/step2b-memory-and-flexible-recipe.md): the memory layer (`about_me`, memory notes, `remember`/`forget` tools, `build_profile_context`) and the flexible recipe (`Step`, `notes`, `message`, code-generated markdown). Progress item 13b.
- [slice2-profile.md](guides/slice2-profile.md): Slice 2: `GET /me` → onboarding form or chat, `PUT /profile`, `GET /vocab`, and checking the profile changes the recipe.
- [slice4-library.md](guides/slice4-library.md): Slice 4: Saved list + count, memory notes routes, Clear session, clear history / delete profile (`recursive_delete`, subcollections, Auth delete + IAM), export, chat history as agent context + the `recipe-tweaks` skill (`parent_recipe_id` set by code).
- [slice3-feedback-and-events.md](guides/slice3-feedback-and-events.md): Slice 3: how event sourcing works here (event log → `user_state` → `user_features` → prompt), the `RecipeUserState.apply` reducer, `EventRepo`, save/feedback/view routes, impressions, `features.rebuild()`, `recommend/` protocols + heuristics, the frontend buttons.
- [slice5-pilot-ready.md](guides/slice5-pilot-ready.md): Slice 5: JSON logs, the daily limit (Firestore transaction, 429 before the stream, error handlers), `runs/` with cost per request, frontend counter / error pages / manifest, budget + error alerts, and the gate to pass before inviting pilots.
- [monitoring-plan.md](guides/monitoring-plan.md): background for monitoring: the three layers, how Firestore / logs / Cloud Trace split the work, privacy, GCP built-ins, decisions.
- [monitoring.md](guides/monitoring.md): **the monitoring guide**: metrics table (what, source, code vs LLM judge), `reply_kind` + `message_handled` log line, weekly report script, eval checks + runner + JSONL trend rows, hand labels, LLM judge outline.
- [guardrails.md](guides/guardrails.md): **plan, not started (low priority)**: a Flash-Lite guard before the agent (`ok` / `off_topic` / `crisis` / `disordered_eating` → fixed replies written in code), explicit Gemini safety settings + friendly text when a reply is blocked, a scope section in the prompt, guard evals with near-misses.
- [events-per-user.md](guides/events-per-user.md): moving the event log from top-level `events/` to `users/{uid}/events/`: why (per-user reads/deletes, pooled export via `collection_group`), the `EventRepo` change, docs to update, checks, and notes for clear-history / delete-profile / security rules.

## handovers/
- [2026-12-05-step2-wiring-and-frontend-skeleton.md](handovers/2026-12-05-step2-wiring-and-frontend-skeleton.md): Step 2 wiring done, real auth + CORS, the Next.js frontend skeleton, and how to run it.

## learning/
- [frontend-skeleton.md](learning/frontend-skeleton.md): the `frontend/` code from zero (React, Next.js, Node, HTTP/REST, sign-in tokens, SSE, CORS), how to run it locally and how to debug it in the browser.
- [onboarding-form.md](learning/onboarding-form.md): Slice 2's frontend: the `GET /me` redirect, file-based pages, `Link`/`useRouter`, form state (one object, never mutated, controlled inputs), required food rules, how to check and debug it.
- [fastapi-request-flow.md](learning/fastapi-request-flow.md): how FastAPI starts, what `/docs` is, how a request's parameters get filled, the `send_message` → `handle_message` → agent flow, SSE streaming, and debugging.
- [feedback-flow.md](learning/feedback-flow.md): one 👍 tap end to end (Slice 3): every function and Firestore read/write from the button to the redraw, and how it reaches the agent's prompt.
- [recipe-buttons.md](learning/recipe-buttons.md): Slice 3's frontend: the Save / cooked / 👍 👎 buttons, from tap to `lib/api.ts` to redraw from the server's `RecipeUserState`; why no optimistic update; checking it in DevTools.
- [library-pages.md](learning/library-pages.md): Slice 4's frontend: Saved (client-side search + filters), the `/recipes/[id]` dynamic route and why it needs `<Suspense>`, Profile (memory notes, download via Blob, clear history, delete profile + sign out), Clear session; how to check each in the browser.
- [pilot-polish.md](learning/pilot-polish.md): Slice 5's frontend: the "Recipes left today" counter (`GET /me` + `done` event), `ApiError` and friendly error text (429 with reset time), the 1000-character cap, `error.tsx` / `global-error.tsx` / `not-found.tsx`, the manifest + icons for Add to Home Screen; how to check each.
- [tracing-and-cloud-trace.md](learning/tracing-and-cloud-trace.md): OpenTelemetry vocabulary (span, trace, provider, exporter), what ADK already traces, what the Cloud Trace setup in the deploy guide does, viewing traces in the console, trying it locally, debugging.
- [firebase-crash-course.md](learning/firebase-crash-course.md): Firebase vs Firestore, client vs admin SDK, ADC, the data model (paths, subcollections, indexes, cost), then the methods: references, `set`/`update`/`create`, sentinels, snapshots, queries (filters, ordering, pagination, aggregations, collection groups), deletes + `recursive_delete`, batches and transactions, `firebase_admin` Auth, a REPL for trying things, common errors, cheat sheet.
- [guardrails-and-gateways.md](learning/guardrails-and-gateways.md): guardrails in general: who judges (rules, classifiers, LLM as judge) vs where the check sits (prompt, app code, gateway); how an AI / agent gateway is built (reverse proxy + IAM); fail-open vs fail-closed, the judge's own filters, streaming, latency.
- [coding-tips.md](learning/coding-tips.md): lessons from bugs in this repo: know every shape your data can take (branch on `kind`); when a value is missing, is that valid (default) or a bug (fail fast)?
- [uv-cheatsheet.md](learning/uv-cheatsheet.md): `uv` commands, the files it manages, gotchas.
- [gcp-setup-cheatsheet.md](learning/gcp-setup-cheatsheet.md): how the Google Cloud setup was done, and the commands for checking it.
