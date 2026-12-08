# Step 2 guide, part C: deploying the walking skeleton

This guide takes the app that works on your laptop and runs it on Google Cloud: the backend on **Cloud Run**, the frontend on **Firebase App Hosting**. Work through it top to bottom. Every step ends with a check.

**Done when** (HANDOFF §11, Step 2): you sign in **on your phone** at the production URL, submit a prompt, and get a recipe back.

**Before you start:** the local round trip works (sign in → prompt → recipe, chat in Firestore). That's done.

**Status (2026-12-08):** Parts A and B are done. The backend is live at `https://food-app-backend-277585231666.europe-west2.run.app` (revision `00002`). Still to do: the B4 follow-up (rename `/healthz`), then Parts C and D. The checklist at the bottom is kept up to date.

Commands are for **Git Bash**, run from the **repo root**, unless a step says otherwise. In PowerShell, multi-line commands need a backtick `` ` `` at each line end instead of `\` (B2 shows both), and `curl` must be typed `curl.exe`. In Windows PowerShell, `curl` is an alias for a different command, `Invoke-WebRequest`. Checked against the official docs on 2026-12-06 (Cloud Run source deploys, the uv Docker guide, Firebase App Hosting, ADK Cloud Trace).

---

## Part 0: the mental model

### What "deploying" means here

Locally you run two programs in two terminals: `uv run fastapi dev` (backend, port 8000) and `pnpm dev` (frontend, port 3000). Deploying means running **the same two programs on Google's machines** instead, each at a public HTTPS URL.

```
           Phone / laptop browser
                   │  1. loads the page (HTML + JS)
                   ▼
   ┌───────────────────────────────┐
   │ Firebase App Hosting          │  Next.js server, built from GitHub
   │ https://food-app-web--…hosted.app │
   └───────────────────────────────┘
                   │  2. the JS in the browser then calls the API directly,
                   │     with the Firebase ID token in the Authorization header
                   ▼
   ┌───────────────────────────────┐
   │ Cloud Run: food-app-backend   │  your FastAPI container
   │ https://food-app-backend-….run.app │  runs as the food-app-backend service account
   └───────────────────────────────┘
          │              │              │
     Vertex AI       Firestore      Cloud Trace / Logging
     (Gemini)        (chats)        (observability)
```

The browser calls the backend directly, not through the App Hosting server. That's why CORS matters here, just like locally (`localhost:3000` → `localhost:8000`).

### Four new ideas

| Idea | What it is | Python / local analogy |
|---|---|---|
| **Container image** | A frozen snapshot of a small Linux machine: Python, your `.venv`, your code and the command to start it. Built from a recipe file called a **Dockerfile**. | A fully installed `.venv` plus the code plus the `uv run ...` command, zipped up so it runs identically anywhere. |
| **Cloud Run** | Runs your container whenever HTTP requests arrive. It starts copies ("instances") under load and scales to zero when idle (no cost). Each deploy creates a new **revision**. | Someone else running `uvicorn` for you, on as many machines as needed. |
| **Service account** | The identity the container runs as. Locally, Vertex and Firestore calls use **your** login (ADC). On Cloud Run they use `food-app-backend@…`, which `infra/setup.sh` created with only the roles it needs (five, after A4). | A dedicated "robot user" instead of your own account. |
| **Firebase App Hosting** | Builds the Next.js app from your GitHub repo on every push to `main`, then runs it (on Cloud Run under the hood). | A CI job that runs `pnpm install && pnpm build && pnpm start` for you on each push. |

### Where config lives, local vs production

| Setting | Local | Production |
|---|---|---|
| Backend env vars | `backend/.env` (loaded by `load_dotenv`) | `infra/cloudrun-env.yaml`, passed to `gcloud run deploy`. There is no `.env` in the image. |
| Backend credentials | your ADC login | the service account, automatically (no key files) |
| Frontend env vars | `frontend/.env.local` | `frontend/apphosting.yaml` (committed to git) |
| `DEV_AUTH` | `true` | **never set.** No token means a 401. |

### The chicken-and-egg order

The frontend needs the backend's URL (`NEXT_PUBLIC_API_URL`, baked in at build time). The backend needs the frontend's URL (CORS). So:

1. Deploy the backend first (CORS allows only localhost for now). That gives you its URL.
2. Deploy the frontend with that URL. That gives you the frontend's URL.
3. Add the frontend URL to the backend's CORS list and to Firebase's authorized domains.

---

## Part A: prepare the backend

### A1. Ignore files: keep `.env` out of the image ⚠️

`gcloud run deploy --source backend` uploads the `backend/` folder, and the Dockerfile's `COPY . .` copies it into the image. Your `.gitignore` is at the repo root, so it doesn't apply to an upload of `backend/` alone. Without ignore files, **`backend/.env` would ship inside the image**. `load_dotenv` would then load `DEV_AUTH=true` in production, and anyone could use the API as `dev-user` without signing in.

Two ignore files are needed, one for each step that copies files:
- **`.gcloudignore`**: what `gcloud` leaves out of the **upload** to Cloud Build.
- **`.dockerignore`**: what Docker leaves out of **`COPY`** during the build.

Create both, with the same content: `backend/.gcloudignore` and `backend/.dockerignore`.

```gitignore
# Never ship local config or secrets
.env
.env.*
!.env.example

# Rebuilt inside the image / not needed at runtime
.venv/
__pycache__/
*.py[cod]
.pytest_cache/
tests/
scratch/
```

**Check:** after the first deploy (B3), the build log lists the uploaded files. `.env` must not appear. The 401 check in B4 confirms it too.

### A2. The Dockerfile

Create `backend/Dockerfile`:

```dockerfile
# 1. Start from an official slim Python image (Debian Linux + Python 3.13, matching
#    backend/.python-version).
FROM python:3.13-slim

# 2. Copy the uv binary in from uv's own image. Pinned to the version you use locally.
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /uvx /bin/

# 3. uv settings for a build:
#    UV_COMPILE_BYTECODE  precompile .pyc files now, so the container starts faster
#    UV_LINK_MODE=copy    no hardlinks (same reason as your OneDrive setting)
#    UV_NO_DEV            skip the [dependency-groups] dev group (pytest, ipykernel...)
#    UV_PYTHON_DOWNLOADS  use the image's Python, never download another
#    PYTHONUNBUFFERED     print/log lines appear in Cloud Logging immediately
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 UV_PYTHON_DOWNLOADS=0 \
    PYTHONUNBUFFERED=1

# 4. Install dependencies BEFORE copying the code. Docker caches each step: if only
#    your code changed, the slow install step is reused on the next build.
#    --locked: fail if uv.lock is out of date with pyproject.toml (run `uv lock` locally).
WORKDIR /srv/backend
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-install-project

# 5. Now the code.
COPY . .

# 6. Run from /srv, the PARENT of backend/, because the code imports itself as
#    `backend.app...` (the same reason you run scripts from the repo root locally).
WORKDIR /srv
ENV PATH="/srv/backend/.venv/bin:$PATH"

# 7. Start the server. Cloud Run sends requests to the port in $PORT (8080 by
#    default), and the server must listen on 0.0.0.0 (all interfaces), not 127.0.0.1.
#    The shell form (no [...]) lets ${PORT} expand; `exec` makes uvicorn the main
#    process, so it receives Cloud Run's shutdown signal and `lifespan` cleanup runs.
CMD exec uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8080}
```

How this maps to what you do locally: steps 2–4 are `uv sync`, step 5 is having the code on disk, and step 7 is `uv run fastapi dev` (but `uvicorn` directly, without auto-reload).

**Check (optional, needs Docker Desktop):** `docker build -t food-backend backend` and then `docker run -p 8080:8080 food-backend`. Without credentials it can't reach Vertex, but `curl localhost:8080/health` (`/healthz` until you do the B4 follow-up) should return `{"status":"ok"}`. Skipping this is fine: Cloud Build builds the image in B3 anyway.

### A3. Cloud Trace: switch on ADK's trace export

ADK already creates OpenTelemetry **spans** (timed steps: `invoke_agent`, `call_llm`, `execute_tool`…) for every run. You only have to tell it where to send them. The ADK docs give this for a custom runtime like ours (checked against your installed ADK: `google.adk.telemetry.google_cloud.get_gcp_exporters`). It sends spans to Google's `telemetry.googleapis.com` endpoint, and they show up in Cloud Trace.

In `backend/app/main.py`, at the start of `lifespan` (before `Main(...)` is created):

```python
    # Cloud Trace: export ADK's spans to Google Cloud. Off locally; on in production
    # via ENABLE_CLOUD_TRACE in infra/cloudrun-env.yaml. Message content in spans is
    # controlled separately by ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS (false in prod).
    if os.environ.get("ENABLE_CLOUD_TRACE", "").lower() == "true":
        from google.adk.telemetry import google_cloud
        from google.adk.telemetry.setup import maybe_set_otel_providers

        maybe_set_otel_providers([google_cloud.get_gcp_exporters(enable_cloud_tracing=True)])
```

Why behind a flag: locally you don't want every test run sending traces to the cloud.

Why `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false`: when it's on, prompts and replies (which include allergy data) are copied into the spans. HANDOFF says that content lives only in Firestore, where "Delete profile" can remove it. When it's `false`, ADK replaces them with placeholders such as `{}`.

The exporter package (`opentelemetry-exporter-otlp-proto-http`) is already installed, but only because `fastapi[standard]` pulls it in. If it ever goes missing, ADK doesn't crash: it logs *"opentelemetry-exporter-otlp-proto-http is not installed; cloud trace export is disabled"*. Look for that line in the logs if traces don't appear.

**Check:** `cd backend; uv run pytest` and run locally as usual. Nothing changes, because the flag is off. For how this works and where to see the traces: [learning/tracing-and-cloud-trace.md](../learning/tracing-and-cloud-trace.md). Section 6 there shows how to try it locally before deploying.

### A4. Cloud permissions for tracing

Spans are written by the backend's service account, so it needs:
- two more **APIs**: `cloudtrace.googleapis.com` (Cloud Trace) and `telemetry.googleapis.com` (the endpoint ADK sends to), and
- one more **role**: `roles/telemetry.tracesWriter` (write traces through that endpoint).

Add them to `infra/setup.sh`: the two APIs to the `gcloud services enable` list, and the role to `ROLES=(...)`, each with a comment like the others. Then re-run it. It's safe to re-run, because every step skips work that's already done:

```bash
bash infra/setup.sh
```

**Check:** the script's final `get-iam-policy` command (printed at the end) lists five roles, including `roles/telemetry.tracesWriter`.

---

## Part B: deploy the backend to Cloud Run

### B1. Production env vars

Create `infra/cloudrun-env.yaml`. This is the production version of `backend/.env`. It contains no secrets, so commit it.

```yaml
# Env vars for the Cloud Run service. Passed with --env-vars-file, which REPLACES
# the full set on every deploy, so this file is the single source of truth.
# NEVER add DEV_AUTH here.

# Vertex AI (same as backend/.env)
GOOGLE_GENAI_USE_VERTEXAI: "True"
GOOGLE_CLOUD_PROJECT: numeric-drummer-515122-g4   # Cloud Run does NOT set this for you
GOOGLE_CLOUD_LOCATION: global                      # same as backend/.env

# Browser origins allowed to call the API. Comma-separated; the App Hosting URL is
# added in Part C.
CORS_ORIGINS: http://localhost:3000

# Observability (HANDOFF §2)
ENABLE_CLOUD_TRACE: "true"
ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS: "false"
OTEL_SERVICE_NAME: food-app-backend
```

Why `GOOGLE_CLOUD_PROJECT` matters: both `google-genai` (Vertex) and `firebase_admin` (token checks) read it. Cloud Run sets only `PORT`, `K_SERVICE`, `K_REVISION` and `K_CONFIGURATION`. The docstring in `auth.py` says Cloud Run sets the project, which is wrong. Fix that comment while you're there.

Values are quoted (`"True"`, `"true"`) because env vars are always strings, and YAML would otherwise turn them into booleans.

### B2. The deploy command

Run this from the **repo root**. The command is written twice below, once for each terminal. Use the one that matches the terminal you're in. VS Code's default terminal on Windows is PowerShell; its prompt starts with `PS C:\...`.

**Bash version** (Git Bash, macOS or Linux). Each line ends in `\`, bash's "the command carries on" marker. ⚠️ **This doesn't work in PowerShell**: PowerShell runs only the first line, then fails on every `--flag` line with "Missing expression after unary operator '--'".

```bash
# BASH ONLY (Git Bash / macOS / Linux)
gcloud run deploy food-app-backend \
  --source backend \
  --region europe-west2 \
  --project numeric-drummer-515122-g4 \
  --service-account food-app-backend@numeric-drummer-515122-g4.iam.gserviceaccount.com \
  --env-vars-file infra/cloudrun-env.yaml \
  --allow-unauthenticated \
  --memory 1Gi \
  --max-instances 2 \
  --timeout 300
```

**PowerShell version** (the default VS Code terminal on Windows). Each line ends in a backtick `` ` `` instead of `\`, with nothing after it, not even a space:

```powershell
# POWERSHELL ONLY
gcloud run deploy food-app-backend `
  --source backend `
  --region europe-west2 `
  --project numeric-drummer-515122-g4 `
  --service-account food-app-backend@numeric-drummer-515122-g4.iam.gserviceaccount.com `
  --env-vars-file infra/cloudrun-env.yaml `
  --allow-unauthenticated `
  --memory 1Gi `
  --max-instances 2 `
  --timeout 300
```

What each part does:

| Flag | Why |
|---|---|
| `food-app-backend` | The **service** name. The first deploy creates it; later deploys add new revisions to it. |
| `--source backend` | Upload `backend/` to **Cloud Build**, which finds the `Dockerfile`, builds the image in the cloud (no Docker needed on your laptop) and stores it in **Artifact Registry** (a repo called `cloud-run-source-deploy`, created automatically). |
| `--region europe-west2` | London, next to Firestore. (Gemini itself runs at `global`, from the env var.) |
| `--service-account …` | Run as the least-privilege robot user from `infra/setup.sh`, not the default compute account (which has Editor on the whole project). |
| `--env-vars-file` | The env vars from B1. |
| `--allow-unauthenticated` | Cloud Run has its **own** IAM gate in front of the service, separate from your app's auth. Browsers can't pass that gate, so it's opened. Your `current_user` dependency still rejects requests without a valid Firebase token: the URL is public, the data isn't. |
| `--memory 1Gi` | The default 512 MiB is tight for ADK + google-genai + firebase-admin. |
| `--max-instances 2` | Cost cap: at most two copies running, whatever happens. |
| `--timeout 300` | A request (including an SSE stream) can last up to 5 minutes. The agent takes about 30 s. |

### B3. Run it

1. `gcloud auth login` if gcloud complains about credentials. This is **your** login, used for deploying. It's separate from ADC.
2. Run the command from B2. The first time, it may ask to enable APIs or create the Artifact Registry repo: answer `y`.
3. Wait 3–6 minutes. You'll see *Uploading sources → Building Container → Creating Revision → Routing traffic*. It ends with a line like:
   ```
   Service URL: https://food-app-backend-277585231666.europe-west2.run.app
   ```
   **Copy that URL.** It's your production API.

**If the build fails with a permission error** (for example, `…-compute@developer.gserviceaccount.com does not have permission…`): source deploys build as the **Compute Engine default service account**, and newer projects no longer give it broad permissions automatically. The documented fix is to grant it the builder role, wait about 2 minutes and re-run. **Run this in Git Bash**: it uses bash syntax (`\` line endings, `$(...)`, `${...}`).
```bash
PROJECT_NUMBER=$(gcloud projects describe numeric-drummer-515122-g4 --format='value(projectNumber)')
gcloud projects add-iam-policy-binding numeric-drummer-515122-g4 \
  --member="serviceAccount:${PROJECT_NUMBER}-compute@developer.gserviceaccount.com" \
  --role=roles/run.builder --condition=None --format=none
```
Add this to `infra/setup.sh` too, so the script stays a full record of the setup.

**Running it from PowerShell:** the B2 command uses bash's `\` line continuation. In PowerShell, use a backtick `` ` `` at the end of each line instead (with nothing after it), or run it in a Git Bash terminal. Either way, run it from the repo root, because `backend` and `infra/...` are relative paths.

**If gcloud says `SSL: CERTIFICATE_VERIFY_FAILED … unable to get local issuer certificate`** (followed by a misleading "run gcloud auth login"): Norton Antivirus intercepts HTTPS to scan it and re-signs it with its own root certificate. Windows trusts that root, but gcloud's bundled Python has its own CA list and doesn't. Fix (already done on this machine): build a bundle = gcloud's `lib/third_party/certifi/cacert.pem` + the Norton root exported from `Cert:\LocalMachine\Root`, save it to `%USERPROFILE%\.gcloud-ca\ca-bundle.pem`, then `gcloud config set core/custom_ca_certs_file <that path>`. Undo with `gcloud config unset core/custom_ca_certs_file`. If Norton regenerates its root, rebuild the bundle.

**If the build fails in `uv sync --locked`:** `uv.lock` is out of date. Run `cd backend; uv lock`, commit and re-deploy.

### B4. Check the deployed backend

Run these in Git Bash, with your URL from B3:

```bash
URL=https://food-app-backend-….run.app        # paste yours

curl -s -o /dev/null -w "%{http_code}\n" $URL/openapi.json
# → 200                           the container is up and FastAPI is serving

curl -i -X POST -H "Content-Type: application/json" -d '{}' $URL/chats
# → HTTP/1.1 401 … {"detail":"unauthenticated"}   auth is on and DEV_AUTH is NOT set (proves .env didn't ship)
```

Two Cloud Run gotchas, both answered by **Google's front end** (you get Google's HTML error page, not FastAPI's JSON):
- **`/healthz` returns 404 on Cloud Run.** Cloud Run reserves URL paths ending in `z`, so the request never reaches your container. Rename the route to `/health` in `main.py` (it still works locally either way).
- **A POST with no body returns 411 Length Required.** Google's front end requires a `Content-Length` header, so send `-d '{}'`.

**B4 follow-up: rename `/healthz` → `/health`** (you write this; it's 5 minutes):
1. `backend/app/main.py`: the route path and the function name.
2. `backend/app/auth.py`: the module docstring mentions `/healthz`. While you're in that file, fix the other docstring line that says Cloud Run sets `GOOGLE_CLOUD_PROJECT`. It doesn't; `infra/cloudrun-env.yaml` sets it (B1).
3. `backend/tests/test_api.py`: the path list and `test_healthz`.
4. `docs/api-contract.md`: the Auth bullet ("every endpoint except `GET /healthz`").
5. `cd backend; uv run pytest` (the tests already failing in `test_main.py` are known and deferred), then redeploy with B2.

**Check:** `curl.exe https://food-app-backend-277585231666.europe-west2.run.app/health` → `{"status":"ok"}`. From now on that's your one-line "is it up?" check.

Then open `$URL/docs` in a browser. It's the same Swagger page as locally. Calls from there will return 401 because there's no token, which is correct.

**Where to look when it misbehaves:**
- **Cloud Run logs**: Console → Cloud Run → `food-app-backend` → **Logs**, or `gcloud run services logs read food-app-backend --region europe-west2 --limit 50`. Python tracebacks and your `agent_run` log lines appear here.
- **Revisions** tab: each deploy creates a revision. If a revision fails to start (crash at import, wrong port), the error is on the revision page.
- **Build logs**: Console → Cloud Build → History, for failed builds.

---

## Part C: deploy the frontend to App Hosting

### C1. Point the frontend at the backend

`frontend/apphosting.yaml` already exists (I wrote it, since frontend files are mine to write; read its comments). It holds the same values as your `.env.local`, because App Hosting builds from GitHub and never sees the gitignored `.env.local`. Replace the placeholder with your Cloud Run URL from B3 (no trailing slash):

```yaml
  - variable: NEXT_PUBLIC_API_URL
    value: https://food-app-backend-….run.app
```

**Why it says `availability: [BUILD, RUNTIME]`:** Next.js copies `NEXT_PUBLIC_*` values into the JavaScript during `next build`. A value that exists only at runtime would arrive too late.

**Is it safe to commit the API key?** Yes. The Firebase web API key only identifies the project, and every visitor's browser downloads it anyway. What protects the data is the backend checking tokens. (`.env.example` says the same.)

Commit and push **everything** so far (Dockerfile, ignore files, `main.py`, `infra/` changes, `apphosting.yaml`): App Hosting builds from what's on GitHub `main`, not from your laptop.

### C2. Create the App Hosting backend (console)

("Backend" is App Hosting's name for a deployed web app. It's unrelated to your FastAPI backend.)

1. Open **https://console.firebase.google.com/project/numeric-drummer-515122-g4/apphosting** (in the menu: **Hosting & Serverless → App Hosting**, or search "App Hosting"). Click **Get started**.
2. If it asks you to upgrade to the **Blaze** (pay-as-you-go) plan, do it. App Hosting requires it, and your project already has billing for Cloud Run and Vertex.
3. **Region:** pick a European region from the list (the closest one on offer).
4. **Connect GitHub:** authorise the Firebase GitHub app for `yliu-78/Food-App`. This lets App Hosting read the repo and receive push notifications.
5. **Deployment settings:**
   - **Root directory: `frontend`**. This is the folder with `package.json`. The default `/` would fail.
   - **Live branch: `main`**.
   - **Automatic rollouts: on**. Every push to `main` rebuilds and redeploys the frontend.
6. **Name:** `food-app-web`.
7. **Web app:** choose your **existing** web app (the one whose `appId` is in `apphosting.yaml`), not a new one.
8. **Finish and deploy.** The first rollout takes about 5–10 minutes.

**What happens during a rollout:** Cloud Build clones the repo, goes into `frontend/`, sees `pnpm-lock.yaml` and runs `pnpm install` (with the pnpm version from `packageManager` in `package.json`), then `pnpm build` with the `apphosting.yaml` env vars set. The result runs on a managed Cloud Run service.

**Check:** the App Hosting dashboard shows the rollout as succeeded, plus the URL, in the form `https://food-app-web--numeric-drummer-515122-g4.<region>.hosted.app`. Open it: you should see the "Food App" page. **Copy the URL.**

**If the build fails:** click the rollout → **View logs** (Cloud Build). Two things that might break, because the official docs don't list them as supported yet: **Next.js 16** (their table stops at 15.x) and **pnpm 12** (their pnpm notes mention v10). Send me the error lines and we'll pin versions.

### C3. Connect the two halves

1. **Firebase Auth authorized domains.** Firebase only lets listed sites open the Google sign-in popup. Open https://console.firebase.google.com/project/numeric-drummer-515122-g4/authentication/settings → **Authorized domains** → **Add domain** → paste the host **without** `https://` (`food-app-web--numeric-drummer-515122-g4.<region>.hosted.app`). If it's already listed, skip this step.
2. **Backend CORS.** In `infra/cloudrun-env.yaml`, add the URL (with `https://`, no trailing slash) to the list:
   ```yaml
   CORS_ORIGINS: https://food-app-web--numeric-drummer-515122-g4.<region>.hosted.app,http://localhost:3000
   ```
   Apply only the env change, without rebuilding the image. Run this in **PowerShell**, from the repo root (each line ends in a backtick, with nothing after it):
   ```powershell
   gcloud run services update food-app-backend `
     --region europe-west2 `
     --project numeric-drummer-515122-g4 `
     --env-vars-file infra/cloudrun-env.yaml
   ```
   This creates a new revision with the same image and new env vars, in about 30 seconds. (`gcloud run deploy` would also work, but it rebuilds.) Commit the file.
3. **Check that the backend picked it up** (PowerShell):
   ```powershell
   # Which env vars is the live revision running with? Look for CORS_ORIGINS.
   gcloud run services describe food-app-backend --region europe-west2 `
     --format="yaml(spec.template.spec.containers[0].env)"

   # Ask the backend what the browser will ask: "may this origin POST to you?"
   $URL = "https://food-app-backend-277585231666.europe-west2.run.app"
   $WEB = "https://food-app-web--numeric-drummer-515122-g4.europe-west4.hosted.app"   # your App Hosting URL
   curl.exe -i -X OPTIONS -H "Origin: $WEB" -H "Access-Control-Request-Method: POST" "$URL/chats"
   ```
   The second command sends the browser's CORS "preflight" request by hand. You want `HTTP/1.1 200` and an `access-control-allow-origin:` header with your App Hosting URL. `400` with `Disallowed CORS origin` means the origin isn't in the list or doesn't match it exactly. (Type `curl.exe`, not `curl`: in Windows PowerShell, `curl` is an alias for `Invoke-WebRequest`.)

**Check:** on the production site, sign in, then open DevTools → Network and send a prompt. The `messages` request goes to `…run.app` with status 200, and events arrive. If the Console tab says *blocked by CORS policy*, the origin in `CORS_ORIGINS` doesn't exactly match the address bar (`https`, no trailing slash, exact host).

---

## Part D: the real test, on your phone

1. Open the `hosted.app` URL on your phone.
2. **Sign in with Google.** A popup or new tab opens; choose your account. (If you opened the link inside another app's built-in browser, such as WhatsApp or Gmail, open it in Safari or Chrome instead. In-app browsers often block sign-in popups.)
3. Type: *quick vegetarian dinner for 2 under 30 minutes*, then send.
4. After about 30 s, the raw JSON recipe appears. **Step 2 is done.** 🎉

### Check every layer (this is the point of a walking skeleton)

| Where | What you should see |
|---|---|
| **Firestore console** → `users/<your real uid>/chats/…` | The chat and both messages. The uid is your Google account's Firebase uid now, not `dev-user`. |
| **Cloud Run → Logs** | `POST /chats/…/messages 200` and an `agent_run {…}` summary line. |
| **Cloud Trace** → Trace explorer (https://console.cloud.google.com/traces/explorer?project=numeric-drummer-515122-g4) | A trace for the request, with `invoke_agent` → `call_llm` spans and their timings. Open a `call_llm` span: the request/response attributes should be placeholders (`{}`), **not** your prompt. That confirms the content redaction works. Traces can take a minute or two to appear. |
| **Agent Platform observability dashboards** (HANDOFF asks you to check) | See whether `food-app-backend` shows up there. Just note the result in `progress.md`. Don't move to Agent Runtime to get it. |

**If no traces appear:** search the Cloud Run logs for `telemetry`, `PERMISSION_DENIED` or `otlp`. A 403 names the missing permission, which means A4 wasn't applied (or `roles/telemetry.tracesWriter` isn't enough; if so, add `roles/cloudtrace.agent`). The "is not installed" warning means the exporter package is missing (see A3).

---

## Part E: the deploy loop from now on

| You changed | What to do |
|---|---|
| Frontend code | `git push` to `main`. App Hosting rebuilds automatically. Watch it in the App Hosting dashboard. |
| Backend code | Run the B2 `gcloud run deploy` command again. (CI/CD that deploys on push comes later.) |
| A backend env var only | Edit `infra/cloudrun-env.yaml`, then `gcloud run services update … --env-vars-file …` (C3). |
| Something broke after a backend deploy | Console → Cloud Run → Revisions → send 100% of traffic to the previous revision. An instant rollback with no rebuild. |

**Costs:** both services scale to zero when idle. `--max-instances 2` and `maxInstances: 2` cap the worst case. The real cost is Gemini calls. The billing budget alert (Slice 5) is the safety net. Set it up soon if you haven't.

---

## Checklist

- [x] A1 `backend/.gcloudignore` + `backend/.dockerignore` (exclude `.env`)
- [x] A2 `backend/Dockerfile`
- [x] A3 Cloud Trace setup in `lifespan`, behind `ENABLE_CLOUD_TRACE`
- [x] A4 `infra/setup.sh`: `cloudtrace` + `telemetry` APIs, `roles/telemetry.tracesWriter`; re-run
- [x] B1 `infra/cloudrun-env.yaml` (no `DEV_AUTH`)
- [x] B3 `gcloud run deploy` succeeds (2026-12-07): `https://food-app-backend-277585231666.europe-west2.run.app`
- [x] B4 `/openapi.json` → 200, `POST /chats -d '{}'` → 401
- [ ] B4 follow-up: `/healthz` → `/health` (+ `auth.py` docstrings, `test_api.py`, `api-contract.md`); redeploy; `/health` → ok
- [ ] C1 `NEXT_PUBLIC_API_URL` in `frontend/apphosting.yaml`; everything committed and pushed
- [ ] C2 App Hosting backend `food-app-web` (root `frontend`, branch `main`); rollout succeeds
- [ ] C3 hosted.app domain authorised in Firebase Auth; added to `CORS_ORIGINS`; service updated
- [ ] D Sign in on the phone → prompt → recipe; Firestore, logs and trace all checked; Agent Platform dashboard result noted
