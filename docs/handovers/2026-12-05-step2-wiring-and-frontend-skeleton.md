# Handover 2026-12-05: Step 2 wiring finished, auth + CORS, frontend skeleton

Session summary for the next Claude Code session (or me). The running state lives in [progress.md](../progress.md). This note is the detail behind that day's work: what changed, what's verified, what isn't, and exactly what to do next. Committed in `1758e67`.

## TL;DR
- Backend Step 2 wiring is **done**: Firestore `ChatRepo`, `POST /chats`, `GET /chats/{id}`, streaming `POST /chats/{id}/messages`.
- **Real sign-in** (`auth.py`) and **CORS** (`main.py`) were added so a browser frontend can call the API.
- A **Next.js frontend skeleton** exists in `frontend/` (written by Claude): Google sign-in, a text box, and raw streamed events. It builds and serves, but **hasn't been tried end to end yet**. That needs the Firebase web config, which only the user can get.
- **Next action:** the user follows [learning/frontend-skeleton.md §8](../learning/frontend-skeleton.md) to run it locally. Then deploy (progress items 9–11).

## What changed

### Backend
| File | Change |
|---|---|
| `app/databases/firebase.py` | `ChatRepo` (moved from `app/firebase/db.py`) |
| `app/main.py` | `run_agent` returns a **dict** `{"reply", "session", "trace"}` (the user's choice, now documented); `CORSMiddleware` with origins from `CORS_ORIGINS` (default `http://localhost:3000`) |
| `app/auth.py` | `current_user()` verifies Firebase ID tokens (`firebase_admin.auth.verify_id_token`, lazy `initialize_app()` using ADC + `GOOGLE_CLOUD_PROJECT`). With **no** `Authorization` header: `"dev-user"` if `DEV_AUTH=true`, otherwise 401 |
| `backend/.env` (gitignored) | `DEV_AUTH=true` added. **Never set this on Cloud Run** |

Checked with `TestClient`: no header → dev-user or 401 depending on `DEV_AUTH`; bad token → 401; CORS preflight allowed from `:3000` and refused from other origins.

### Frontend (new: `frontend/`)
Next.js 16.5 (App Router), React 19, TypeScript, Tailwind 4, Firebase JS SDK 13, **pnpm 12**. Scaffolded with `create-next-app`, then trimmed:
- `app/page.tsx`: the only page (client component): sign-in → text box → one `<pre>` per streamed event.
- `lib/api.ts`: `createChat()`, `sendMessage()` (reads SSE by hand with `fetch`, because `EventSource` can't POST or send headers; skips FastAPI's `: ping` keep-alives).
- `lib/firebase.ts`: lazy `getFirebaseAuth()`; shows a readable error if `.env.local` is missing.
- `.env.example` → copy to `.env.local` (gitignored): `NEXT_PUBLIC_API_URL`, Firebase `apiKey`/`authDomain`/`projectId`/`appId`.
- `pnpm-workspace.yaml`: blocks dependency install scripts (pnpm 12 default; none are needed).

Verified: `pnpm build` (incl. TypeScript) passes; `pnpm install` works inside OneDrive (~25 s); `pnpm dev` serves `/`.

### Docs
- New [learning/frontend-skeleton.md](../learning/frontend-skeleton.md): the whole frontend from zero (React/Node/HTTP/sign-in/SSE/CORS), Windows setup, debugging.
- `guides/step2-api-wiring.md` A1/A2/D2 and `learning/fastapi-request-flow.md` updated for the dict return.

## Not verified yet
- Sign-in and a full send from the browser (needs the Firebase web config).
- `verify_id_token` against a **real** token (only rejection paths were tested).
- Anything deployed (nothing is on Cloud Run or App Hosting yet).

## Next steps, in order
1. **User, local run** (doc §8): restart VS Code (PATH), `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, `npm install -g pnpm`; in the Firebase console enable the **Google** provider and register a **Web app**; fill in `frontend/.env.local`; run the two terminals; sign in; send.
   *Done when:* three event boxes appear, and `users/<real uid>/chats/...` shows up in Firestore.
2. **Deploy the backend** (progress item 9): Dockerfile + `gcloud run deploy` as the service account. Env: `GOOGLE_CLOUD_PROJECT`, Vertex settings, `CORS_ORIGINS=<App Hosting URL>`, `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false`, **no** `DEV_AUTH`.
3. **Deploy the frontend** (item 10): Firebase App Hosting from GitHub; `NEXT_PUBLIC_*` must be set **at build time** (`apphosting.yaml`), with `NEXT_PUBLIC_API_URL` = the Cloud Run URL. Add the App Hosting domain to Firebase Auth → Authorized domains.
4. **Phone test** (item 11). That completes Step 2.
5. Then part D (vocab, allergen safety, profile context, evals) and 13b (memory + flexible recipe; the user is following the step2b guide, and `databases/memory/` is in progress).

## Gotchas found this session
- **Firebase project vs GCP project:** typing the GCP project *ID* into Firebase's "project name" box creates a *new* project. Attach Firebase to the existing project by **choosing** it (or `firebase projects:addfirebase <id>`). Tokens from another project fail `verify_id_token` (401).
- **Windows + Node:** VS Code must be fully restarted after installing Node (its terminals inherit the old PATH); PowerShell blocks `npm.ps1` unless the policy is `RemoteSigned` (or use `npm.cmd`).
- **OneDrive:** `pnpm dev` may say "waiting for the filesystem to settle". That's OneDrive syncing `node_modules`, and it's harmless.
- `load_dotenv(...)` never raises on a missing file, so the `except:` fallback in `main.py` is dead code (harmless; the `SyntaxWarning` comes from it).
- 3 tests in `tests/unit/test_main.py` fail because `Main()` now needs `repo`; `test_stub_stream_returns_501` is stale. **Deferred on purpose:** the user will do tests in bulk later.

## Working agreements confirmed this session
- **Reviews: only flag things that actually break or endanger something.** No style nits, no `backend/scratch/` reviews, no test nagging (the user is behind schedule).
- **Frontend: Claude writes the code**, then explains it in `docs/learning/`. The user asks questions afterwards. The backend stays user-written from guides, with Claude reviewing.
- When the user deliberately deviates from a guide (e.g. the dict return), update the docs to match. Don't re-flag it.
