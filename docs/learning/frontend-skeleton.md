# The frontend skeleton, from zero

What the `frontend/` folder is, how it works, and how it talks to the backend. Written for a backend/Python person who has never used React, Node.js or TypeScript and has only light REST experience. Read it top to bottom once, then use it as a reference.

The code it explains: [frontend/](../../frontend/) (written 2026-12-05) plus two backend pieces that the frontend needs: [backend/app/auth.py](../../backend/app/auth.py) (real sign-in) and the CORS block in [backend/app/main.py](../../backend/app/main.py).

---

## 1. The big picture: two programs on two machines

With Streamlit, **one** Python program does everything. It runs on the server, and Streamlit turns your `st.button(...)` calls into a web page for you. The browser is just a screen.

This app splits that into **two separate programs** that only talk over HTTP:

```
 USER'S PHONE / LAPTOP                                 GOOGLE CLOUD (locally: your PC)
┌─────────────────────────────┐                       ┌──────────────────────────────┐
│ Browser                     │   HTTP requests       │ FastAPI backend (Python)     │
│  runs the frontend code     │ ───────────────────►  │  auth.py: who is this?       │
│  (JavaScript, from Next.js) │   JSON / SSE back     │  routers → Main → agent      │
│  - shows the page           │ ◄───────────────────  │  Firestore, Gemini           │
│  - Google sign-in           │                       └──────────────────────────────┘
└─────────────────────────────┘
          ▲  first visit: downloads HTML + JS files
          │
┌─────────┴───────────────────┐
│ Next.js server (Node.js)    │  locally: `pnpm dev` on :3000
│  serves the page's files    │  production: Firebase App Hosting
└─────────────────────────────┘
```

Three things to take from this:
1. **The frontend's code runs on the user's device**, not on your server. Next.js's server mostly just *hands out* the page and its JavaScript. After that, the browser runs it.
2. **The frontend never touches Firestore or Gemini.** It only calls your API. All the trusted logic (allergen checks, rate limits, who owns what) stays in Python, where users can't tamper with it.
3. Because the code runs on the user's machine, **anything in the frontend is public**. Anyone can read it with the browser's dev tools. So there are no secrets in it (§7).

---

## 2. Vocabulary, with Python equivalents

| Term | What it is | Python equivalent |
|---|---|---|
| **HTML** | The page structure: `<button>`, `<textarea>`, `<pre>`… | What `st.button` / `st.text_area` generate for you |
| **CSS** | How it looks: colours, spacing, layout | Streamlit's theme |
| **JavaScript (JS)** | The only language browsers run | — |
| **TypeScript (TS)** | JS plus type hints, checked before running. `.ts` / `.tsx` files | Python + type hints + mypy, except a type error **fails the build** |
| **Node.js** | Runs JS *outside* a browser: dev server, build tools | The `python` interpreter |
| **npm / pnpm** | Package managers. We use **pnpm** (faster, stricter) | `pip` / **`uv`** |
| `package.json` | Dependencies + named scripts (`dev`, `build`) | `pyproject.toml` |
| `pnpm-lock.yaml` | Exact pinned versions | `uv.lock` |
| `node_modules/` | Installed packages (huge, gitignored) | `.venv/` |
| **React** | Library for building UIs from **components**: functions that return what to show, re-run when data changes | Streamlit's "rerun the script on every interaction", but per component |
| **JSX / `.tsx`** | HTML-like syntax written *inside* TS: `<button onClick={f}>Send</button>` | — |
| **Next.js** | Framework around React: file-based routing, dev server, build, server rendering | FastAPI is to Starlette roughly what Next.js is to React |
| **Tailwind** | CSS via short class names in the markup: `className="p-4 rounded"` | — |
| **Firebase JS SDK** | Google's browser library for sign-in | `firebase-admin` is its server-side sibling |

---

## 3. HTTP and REST in five minutes

Everything between the two programs is HTTP. One **request** goes out, one **response** comes back.

```
REQUEST                                          RESPONSE
POST /chats/abc123/messages   ← method + path    200 OK                      ← status code
Authorization: Bearer eyJhb…  ← headers          Content-Type: text/event-stream
Content-Type: application/json                   
                                                 data: {"type":"message",…}  ← body
{"text": "quick dinner"}      ← body (JSON)
```

- **Method** says what kind of action it is: `GET` reads, `POST` creates or acts, `PUT` replaces, `DELETE` deletes. "REST" just means organising an API around **resources** (`/chats`, `/chats/{id}`) and using these methods on them. Our full list of endpoints is in `/docs` and [docs/api-contract.md](../api-contract.md).
- **Headers** are metadata as key/value pairs. Two matter here: `Authorization` carries the sign-in token (§5), and `Content-Type` says the body is JSON.
- **Status codes:** `2xx` worked, `4xx` the client did something wrong (`401` not signed in, `404` not found), `5xx` the server failed (`501` not implemented yet).
- **`fetch`** is the browser's built-in HTTP client, the equivalent of `httpx`. One difference catches everyone out: **`fetch` doesn't raise on 4xx/5xx**. You check `res.ok` yourself, which is what `failIfNotOk` in [lib/api.ts](../../frontend/lib/api.ts) does.

This is the same thing `/docs` does when you click "Try it out". The frontend is a nicer client for the same API.

---

## 4. The files

```
frontend/
├── package.json         dependencies + scripts (`pnpm dev`, `pnpm build`)
├── pnpm-lock.yaml       pinned versions (commit it)
├── pnpm-workspace.yaml  pnpm settings: which packages may run install scripts (none)
├── next.config.ts       Next.js settings (generated defaults + Tailwind loader)
├── tsconfig.json        TypeScript settings; `@/` means "frontend/" in imports
├── AGENTS.md            notes for AI coding tools, (re)written by `next dev`
├── .env.example         template for .env.local (Firebase config + API URL)
├── .gitignore
├── app/                 ROUTES: each folder = a URL, page.tsx = what it shows
│   ├── layout.tsx       the <html>/<body> wrapped around every page
│   ├── page.tsx         the "/" page: sign-in, text box, raw events  ← the main file
│   ├── globals.css      loads Tailwind
│   └── favicon.ico
└── lib/                 plain helper modules (no UI)
    ├── firebase.ts      creates the Firebase Auth client
    └── api.ts           every call to the backend (the only file that knows URLs)
```

**File-based routing.** In FastAPI you write `@router.get("/saved")`. In Next.js the **folder path is the URL**: `app/page.tsx` is `/`, and `app/saved/page.tsx` would be `/saved`. Slice 1 and later add folders here (see HANDOFF §4).

### `app/layout.tsx`: the shell
Next.js wraps every page in this. It gets the page as `children`, puts it inside `<html><body>`, and sets the tab title through `metadata`. It has no `"use client"`, so it runs only on the server and just produces HTML.

### `lib/firebase.ts`: the sign-in client
Builds the Firebase app from the public config (`NEXT_PUBLIC_*` variables) and returns its `Auth` object. It's created **lazily**, inside `getFirebaseAuth()`, rather than at import. Next.js also runs page code once on its own server to pre-render the HTML, and sign-in only makes sense in a browser.

### `lib/api.ts`: the backend client
- `authHeader()` gets the current user's ID token (`user.getIdToken()` refreshes it automatically before its 1-hour expiry) and returns `{Authorization: "Bearer <token>"}`.
- `createChat()` sends `POST /chats` and returns the new chat.
- `sendMessage(chatId, text, onEvent)` sends `POST /chats/{id}/messages`, then reads the **stream** (§6) and calls `onEvent` for each event as it arrives.
- `Chat` / `StreamEvent` are hand-written, deliberately loose types. Slice 1 generates exact types from the backend's `/openapi.json` (that's what makes the Pydantic models the source of truth for the frontend too).

### `app/page.tsx`: the page (read this one closely)
It's one **React component**: a function `Home()` that returns what to show. The key ideas, all of which appear in it:

- **`"use client"`** (first line): run this in the browser. It's needed for anything with clicks, typing or sign-in.
- **`useState`**: `const [text, setText] = useState("...")` gives you a value plus a setter. Calling `setText(x)` stores `x` **and makes React run `Home()` again**, and the screen updates to match the new return value. You never edit the screen directly. You change state, and the screen follows. This is like `st.session_state` + automatic rerun.
- **`useEffect(() => {...}, [])`**: run some code once, after the component first appears. Here it subscribes to sign-in changes (`onAuthStateChanged`). Firebase remembers the signed-in user across reloads and calls back with the user, or `null`.
- **Event handlers:** `onClick={handleSend}` passes a *function* for the browser to call on click, like a callback. `handleSend` is `async`: it creates the chat on the first send, then streams the message and appends each event to `events`.
- **Rendering:** the `return (...)` at the bottom is JSX. `{error && <pre>…</pre>}` means "show this only if `error` is set". `events.map(...)` turns the list into one `<pre>` box per event (`key` lets React keep track of which box is which).
- **Three screens from one function:** "Loading…" until Firebase answers, a sign-in button if `user === null`, otherwise the chat box.

---

## 5. Sign-in: what actually happens

1. You click **Sign in with Google**. `signInWithPopup` opens Google's login. Your code never sees your password.
2. Google/Firebase gives the browser an **ID token**: a JWT, a signed JSON blob that says "uid `abc123`, project `numeric-drummer-515122-g4`, expires in 1 h". The SDK stores it, so you stay signed in after a reload.
3. Every API call adds `Authorization: Bearer <token>` (`authHeader()` in `api.ts`).
4. In the backend, `current_user()` in [auth.py](../../backend/app/auth.py) runs before every route (it's a dependency). `verify_id_token()` checks Google's signature, the expiry and that the token was issued for **our** project, then returns the uid. Firestore paths are `users/{uid}/...`, so every user only ever sees their own data.

**`DEV_AUTH=true`** (only in your local `backend/.env`): a request with **no** `Authorization` header is treated as `dev-user`. That keeps `/docs` and curl working without signing in. Requests that do carry a token (everything from the frontend) are always really verified. **Never set it on Cloud Run.** Without it, a request with no token gets a 401.

So locally there are now two users in Firestore: `dev-user` (from `/docs`/curl) and your real Google uid (from the frontend).

---

## 6. Streaming: reading Server-Sent Events

`POST /chats/{id}/messages` doesn't return one JSON body. It keeps the connection open and sends events as they happen, the way [fastapi-request-flow.md](fastapi-request-flow.md) describes from the server side:

```
data: {"type":"message","message":{...your message...}}

: ping                                   ← keep-alive every 15 s while the agent thinks

data: {"type":"message","message":{...assistant reply / recipe...}}

data: {"type":"done","latency_ms":31800,"usage_remaining":30}

```

`sendMessage` reads the response body chunk by chunk (like `httpx.stream(...).iter_text()`). It splits on the blank line (`\n\n`) between events, `JSON.parse`s each `data:` line and ignores everything else, such as `: ping`. A chunk can stop halfway through an event, so it keeps the unfinished part in `buffer` until the rest arrives.

The browser has a built-in `EventSource` for SSE, but it only supports `GET` and can't send an `Authorization` header. We need `POST` + a token, so we read the stream by hand.

### Thinking and progress events (added 2026-12-12)

What happens between Send and the recipe:

1. [agent.py](../../backend/app/agents/food_agent/agent.py): `include_thoughts=True` asks Gemini to return a **summary of its reasoning** next to the answer.
2. [main.py](../../backend/app/main.py) `stream_agent`: ADK's "SSE streaming mode" hands us the model's output in small **partial** events, then one complete copy. `progress_events` takes thinking text from the partials and tool calls (web search) from the complete ones.
3. `handle_message` yields each one straight away, so it becomes a `data:` line on the open response.
4. [page.tsx](../../frontend/app/page.tsx) `handleEvent` switches on `type`: `thinking` is appended to a string, `status` changes the box's label, `message` adds a bubble or a [RecipeCard](../../frontend/components/RecipeCard.tsx). Each state change redraws the page, like `st.empty()` being rewritten.

Python analogy: `stream_agent` is a generator that yields progress and finally the result, like LangGraph's `.astream` with several stream modes.

**When it breaks halfway:** the `200` status goes out with the first event, so a later failure can't be a 4xx/5xx. If the backend catches it, it sends an `error` event. If the connection itself dies, the stream just stops, which looks the same as a normal end, so `sendMessage` checks that the last event was `done` or `error` and throws if not.

The thinking is kept only in the browser, so it's gone after a reload. To check it: DevTools → Network → the `messages` request → Response / EventStream shows every event.

---

## 7. CORS: why the browser blocked nothing (yet)

An **origin** is scheme + host + port. `http://localhost:3000` (frontend) and `http://localhost:8000` (backend) are **different origins**. For safety, browsers won't let a page read a response from another origin unless that server explicitly allows it. Otherwise any website you visit could call your bank's API using your logged-in cookies.

For requests with an `Authorization` header or a JSON body, the browser first sends a **preflight**: an `OPTIONS` request asking "may `localhost:3000` POST here with these headers?" The backend's `CORSMiddleware` (in [main.py](../../backend/app/main.py)) answers yes for the origins in `CORS_ORIGINS` (default `http://localhost:3000`). Only then does the real request go out.

- curl and `/docs` never hit this. curl isn't a browser, and `/docs` is served by the backend itself (same origin).
- When deploying, set `CORS_ORIGINS` on Cloud Run to the App Hosting URL.
- The classic symptom of getting this wrong: the browser console shows *"blocked by CORS policy"*, while the backend logs show the request succeeding (or only an `OPTIONS`).

**On "public" config:** `NEXT_PUBLIC_*` values are pasted into the JavaScript at build time, so anyone can read them. The Firebase `apiKey` is fine to expose: it only identifies the project. Security comes from the backend verifying tokens and from CORS. Never put a real secret in a `NEXT_PUBLIC_` variable.

---

## 8. Run it locally

### One-time setup
1. **Install Node.js (LTS)** from https://nodejs.org (Windows installer). Already done: v26.14.0 in `C:\Program Files\nodejs`.
   *What:* the JS runtime. *Why:* Next.js's dev server and build tools are JS programs. *Fit:* local only. App Hosting has its own Node.

2. **Make the terminal find it: restart VS Code completely** (close every window, then reopen it). Opening a new terminal tab isn't enough.
   *Why:* the installer added `C:\Program Files\nodejs` to the Windows `PATH`, the list of folders searched when you type a command name. A program only reads `PATH` when it starts, and VS Code's terminals inherit VS Code's copy. So until VS Code restarts, `node` is "not recognized". This is the same as installing `uv` and the old terminal not finding it.
   **Check** (in a fresh VS Code terminal): `node -v` should print `v26.14.0`.

3. **Allow PowerShell to run npm** (once per Windows user):
   ```powershell
   Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
   ```
   *Why:* in PowerShell, `npm` and `pnpm` are small PowerShell scripts (`npm.ps1`). Windows' default policy (*Restricted*) blocks all scripts, so you get *"npm.ps1 cannot be loaded because running scripts is disabled on this system"*. `RemoteSigned` allows scripts created on your own machine and only requires a signature on downloaded ones. It's the usual developer setting and only affects your user account.
   *Alternative without changing the policy:* type `npm.cmd` instead of `npm` (the `.cmd` version isn't a PowerShell script), or use the Git Bash terminal.
   **Check:** `npm -v` should print a version (11.x).

4. **Install pnpm:** `npm install -g pnpm`, then `pnpm -v`.
   *What:* the package manager we use, our `uv`. npm comes with Node; pnpm is faster and stricter about dependencies. `-g` means "install as a global command" (into `%APPDATA%\npm`, which the Node installer already put on `PATH`), not into this project.
   **Check:** `pnpm -v` should print `12.x`. If it says "not recognized", restart VS Code again (same `PATH` reason as step 2).

5. **Firebase console** (project `numeric-drummer-515122-g4`):
   - Authentication → Get started → Sign-in method → **Google** → Enable → Save. The console menu has been reorganised and there may be no "Build" group: open `https://console.firebase.google.com/project/numeric-drummer-515122-g4/authentication` directly (console URLs are `/project/<id>/<product>`), or use **All products** / the search box. Make sure you're signed in as the Google account that owns the project.
   - ⚙ Project settings → General → Your apps → **Add app → Web (`</>`)** → any nickname, no hosting → Register. It shows a `firebaseConfig` with `apiKey`, `authDomain`, `projectId`, `appId`, … (you can find it again later on the same page).
   - Authentication → Settings → Authorized domains: `localhost` should already be listed.
6. **Config:** create `frontend/.env.local` from the template, then paste in `apiKey` and `appId` from the console (the other values are already filled in):
   ```powershell
   Copy-Item frontend\.env.example frontend\.env.local
   code frontend\.env.local
   ```
   The values go in **without quotes**, e.g. `NEXT_PUBLIC_FIREBASE_API_KEY=AIzaSy...`. If you skip this step, the page shows a "Firebase config missing" message telling you what to do.

7. **Install packages:** `cd frontend; pnpm install`. This reads `package.json` + `pnpm-lock.yaml` and creates `node_modules/`, like `uv sync` reads `pyproject.toml` + `uv.lock` and creates `.venv/`.
   - Already run once (2026-12-05, about 25 s), so it should report "up to date". Run it again whenever `package.json` changes, e.g. after a `git pull`.
   - pnpm may warn about "ignored build scripts". That's expected: `pnpm-workspace.yaml` deliberately doesn't let packages run install scripts, and none are needed.

8. `backend/.env` now has `DEV_AUTH=true` (added for you).

### Every time: two terminals
```
# terminal 1: backend on :8000
cd backend; uv run fastapi dev app/main.py

# terminal 2: frontend on :3000
cd frontend; pnpm dev
```
(In VS Code, the **+** in the terminal panel opens a second terminal. The terminal panel's split button shows both side by side.)

What you should see:
- Terminal 1: `Uvicorn running on http://127.0.0.1:8000`.
- Terminal 2: `✓ Ready in ...` and `Local: http://localhost:3000`.
- Open http://localhost:3000. The page briefly shows "Loading…", then a **Sign in with Google** button. Sign in through the popup.
- Click **Send**. The button says "Waiting for the agent…" for about 30 s, then three boxes appear: your message, the assistant's message (with a recipe), and `done`. Terminal 1 logs `OPTIONS /chats` (the CORS preflight, §7), then `POST /chats 200`, then `POST /chats/.../messages 200`.

Stop either server with **Ctrl+C** in its terminal.

`pnpm dev` **hot-reloads**: save a `.tsx` file and the browser updates without a restart, like `fastapi dev` reloading on `.py` changes. Environment files are the exception: after editing `.env.local`, stop and restart `pnpm dev`.

**OneDrive note:** the repo lives in OneDrive, which syncs `node_modules/` (thousands of files) in the background. `pnpm dev` may print *"Turbopack has seen frequent file updates and is waiting for the filesystem to settle"*. That's harmless, just OneDrive touching files. If it gets slow, pause OneDrive sync while you develop.

---

## 9. Debugging

**Browser DevTools** (F12, or right-click → Inspect) is where frontend debugging happens:
- **Console** tab: JS errors and `console.log(...)` output (the frontend's `print`). CORS errors show up here.
- **Network** tab: every HTTP request. Click `messages` to see **Headers** (is `Authorization: Bearer …` there?), **Payload** (the JSON you sent), and **EventStream/Response** (the events arriving). You'll also see the `OPTIONS` preflight before each `POST`.
- **Application** tab → IndexedDB: where Firebase keeps the signed-in user.

**Backend terminal:** every request is logged with its status (`POST /chats/.../messages 200`). Exceptions and the agent's `agent_run` summary appear here too.

**Firestore console:** `users/<your real uid>/chats/...` should appear after a send.

| You see | Likely cause |
|---|---|
| `node` / `npm` / `pnpm` "is not recognized…" | VS Code was open during the install. Restart VS Code fully (setup step 2) |
| "running scripts is disabled on this system" | PowerShell policy (setup step 3); or use `npm.cmd` |
| "Firebase config missing" on the page | `.env.local` missing or incomplete (setup step 6); restart `pnpm dev` after editing it |
| `Firebase: Error (auth/invalid-api-key)` | `apiKey` in `.env.local` wrong (typo, quotes, extra space). Restart `pnpm dev` after editing it |
| `auth/configuration-not-found` | Authentication was never switched on for the project ("Get started" not clicked, setup step 5). Check from a terminal: `curl -X POST "https://identitytoolkit.googleapis.com/v1/accounts:createAuthUri?key=<apiKey>" -H "Content-Type: application/json" -d '{"providerId":"google.com","continueUri":"http://localhost:3000"}'` returns `CONFIGURATION_NOT_FOUND` until it is, then an `authUri` |
| `auth/operation-not-allowed` | Google provider not enabled in the Firebase console |
| `auth/unauthorized-domain` | The page's host isn't in Authentication → Authorized domains |
| Popup closes and nothing happens | Popup blocked by the browser; allow popups for localhost |
| Console: *blocked by CORS policy* | Frontend origin not in `CORS_ORIGINS`, or the backend isn't running |
| `TypeError: Failed to fetch` | Backend not running, wrong `NEXT_PUBLIC_API_URL`, or CORS |
| `401: {"detail":"unauthenticated"}` | Token rejected: usually a different Firebase project, or `GOOGLE_CLOUD_PROJECT` in `backend/.env` isn't `numeric-drummer-515122-g4` |
| Send spins about 30 s, then events appear | Normal: the agent takes that long. The thinking box fills after about 10 s |

---

## 10. What's deliberately missing (comes later)

- **Generated types** from `/openapi.json` (Slice 1), replacing the hand-written `Chat` / `StreamEvent`.
- **Components** (`components/`): recipe card, chat bubbles, sidebar, following the mockups in `frontend-design/`. Plus styling with shadcn/ui.
- **Deploying:** backend to Cloud Run, frontend to Firebase App Hosting, then `CORS_ORIGINS` + authorized domains for the real URLs. That's progress items 9–11.
- `next.config.ts` turns on `cacheComponents` / `partialPrefetching` (current `create-next-app` defaults). They control caching of **server-rendered** content. Our page is all client-side, so they don't affect it yet.
