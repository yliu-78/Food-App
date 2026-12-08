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