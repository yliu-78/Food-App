# docs/

| Where | What goes there |
|---|---|
| `progress.md` | **Project state**: what's done, decisions, next steps, session log. Loaded every session via `CLAUDE.md`. |
| `api-contract.md` | **The API contract**: conventions, behaviour notes, screen → field mapping. (The Pydantic models are the source of truth.) |
| `guides/` | **Work**: step-by-step build guides to follow, one per chunk of work. Each ends with a checklist. |
| `learning/` | **Learning**: explainers and cheat sheets for my own reference, kept after the work is done. |

## guides/
- [step2-api-wiring.md](guides/step2-api-wiring.md): connecting the agent to the API with Firestore (Step 2, parts A–F).
- [step2b-memory-and-flexible-recipe.md](guides/step2b-memory-and-flexible-recipe.md): the memory layer (`about_me`, memory notes, `remember`/`forget` tools, `build_profile_context`) and the flexible recipe (`Step`, `notes`, `message`, code-generated markdown). Progress item 13b.

## learning/
- [frontend-skeleton.md](learning/frontend-skeleton.md): the `frontend/` code from zero (React, Next.js, Node, HTTP/REST, sign-in tokens, SSE, CORS), how to run it locally and how to debug it in the browser.
- [fastapi-request-flow.md](learning/fastapi-request-flow.md): how FastAPI starts, what `/docs` is, how a request's parameters get filled, the `send_message` → `handle_message` → agent flow, SSE streaming, and debugging.
- [uv-cheatsheet.md](learning/uv-cheatsheet.md): `uv` commands, the files it manages, gotchas.
- [gcp-setup-cheatsheet.md](learning/gcp-setup-cheatsheet.md): how the Google Cloud setup was done, and the commands for checking it.
