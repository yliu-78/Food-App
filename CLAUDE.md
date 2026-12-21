# Food App: Claude Code instructions

This file is loaded automatically at the start of every Claude Code session.

- **Spec:** @HANDOFF.md. Product, settled decisions, architecture and build order.
- **State:** @docs/progress.md. What's done, the decisions made since the handoff, and the next steps. **Read it before starting work.**
- **API contract:** `docs/api-contract.md`. The Pydantic models in `backend/app/models/` are the source of truth.

## About me and how to work with me
**Who I am.** An AI engineer: strong in Python, backend work and LLM agents (mainly LangChain/LangGraph; Google ADK is new to me). My work has mostly been local builds: models, pipelines and scripts on my own machine. My only frontend experience is Streamlit. I haven't used TypeScript, React, Next.js or CSS frameworks, I've deployed very little to the cloud, and I'm not yet practised with FastAPI or Firebase.

**Why this project exists.** It's a real app with real pilot users (deadline in HANDOFF §2), but **I'm building it primarily to learn** fullstack development, especially deployment: FastAPI, Firestore/Firebase, Cloud Run, IAM, secrets, CI/CD, and a frontend and backend running as separate services. Understanding how the pieces fit matters as much as shipping them.

**How to work with me:**
- **I write most of the code myself**, usually by following a step-by-step guide in `docs/guides/` (e.g. `docs/guides/step2-api-wiring.md`). Your default role is to explain, answer questions and review what I've written. Don't take over and write the step for me unless I ask. When I say which step I'm on, help with that step and don't run ahead.
- **Give me each coding task as a short requirements list**, not a long docstring. I can't see design decisions you've already made, so state them:
  - **Job:** one sentence, including any side effect ("adds 1 to the counter").
  - **Use this:** if a method already does the work, name it first and say what's left ("wrap `usage.use_one(uid)`; turn `None` into a 429"). Wrapping should stay a 3-line task.
  - **In → out:** one or two concrete examples, including the failure case.
  - **Changes data?** yes/no, and what.
  - **Not included:** e.g. connecting it to a route. That's its own task.
  - **Done when:** what I can check.
  - For a new pattern, paste a similar finished example into the message, not just a link.
- **Review my code only against that list.** If a requirement was missing or unclear, say so; don't report it as my mistake. Don't make stubs for tiny private helpers: write those yourself.
- **Explain the code as we go.** Walk through what actually happens when it runs (e.g. a request's path through FastAPI → dependencies → route → Firestore), and link to the exact files and lines. Explain the framework "magic" in particular: what runs where, when, and why.
- **Explain from first principles**, using Python, Streamlit, LangGraph or backend analogies. Don't assume frontend, web or cloud vocabulary.
- **Every new tool, pattern or command gets a short what, why and how it fits** (local vs Cloud Run, etc.), never a bare list of commands.
- **Keep the explanations.** When an explanation turns out useful, summarise it into `docs/learning/` (new file, or extend an existing one) and list it in `docs/README.md`. Build guides go in `docs/guides/`. See `docs/README.md` for the layout.
- **Show me how to check and debug things myself**: what to run, where to look (terminal, `/docs`, the Firestore console, the debugger) and what I should see.
- Prefer approaches I can understand and debug over clever ones I'd have to take on trust.
- On pure Python and backend logic, you can be terser. That's my home ground.

## Session rules
- At the end of each piece of work, **update `docs/progress.md`**: add a dated log entry (newest first), refresh "Current status" and "Next steps", and add any new decisions to the Decisions table.
- If a decision changes the spec, update HANDOFF.md too, so the two never disagree.
- Run the backend tests with `cd backend; uv run pytest`.
