# uv cheat sheet

Personal reference for `uv`, the Python package and project manager used by `backend/`. Run every command from `backend/`, the folder that contains `pyproject.toml`.

## The files

| File | Who writes it | What it says |
|---|---|---|
| `pyproject.toml` | You, via `uv add` / `uv remove` | Loose requirements: "I need fastapi >=0.135". |
| `uv.lock` | uv, never edit it by hand | The exact version and hash of every package, including indirect ones, for every OS. **Always commit it together with `pyproject.toml`.** |
| `.python-version` | You, or `uv python pin 3.13` | The Python version to use. uv downloads it if it isn't installed. Must match the Docker or Cloud Run image. |
| `.venv/` | uv | A disposable copy of what `uv.lock` describes. Safe to delete; `uv sync` rebuilds it. Never commit it. |

## pip → uv

| You used to do | With uv |
|---|---|
| `python -m venv .venv` + `activate` | Nothing: uv creates `.venv` automatically |
| `pip install fastapi` + edit requirements.txt | `uv add fastapi` |
| `pip install "fastapi>=0.135"` | `uv add "fastapi>=0.135"` |
| `pip install pytest` (dev only) | `uv add --dev pytest` (goes into `[dependency-groups] dev`) |
| `pip uninstall x` | `uv remove x` |
| `pip install -r requirements.txt` | `uv sync` |
| `pip install --upgrade x` | `uv lock --upgrade-package x`, then `uv sync` |
| Upgrade everything | `uv lock --upgrade`, then `uv sync` |
| `python script.py` (venv active) | `uv run python script.py` |
| `pytest` | `uv run pytest` |
| `pip list` | `uv pip list` (or `uv tree`, below) |
| `pyenv install 3.13` | `uv python install 3.13` (usually automatic) |
| One-off install to experiment, not recorded | `uv pip install x` (escape hatch; the next `uv sync` removes it) |

## What each command touches

| Command | Edits `pyproject.toml` | Updates `uv.lock` | Installs into `.venv` |
|---|---|---|---|
| `uv add x` / `uv remove x` | ✅ | ✅ | ✅ |
| `uv add x --no-sync` | ✅ | ✅ | ❌ |
| `uv lock` | ❌ | ✅ | ❌ |
| `uv sync` | ❌ | ❌ (only checks it) | ✅ |
| `uv run <cmd>` | ❌ | ❌ | ✅ only if `.venv` is out of date, then runs the command |

When to use `uv sync` on its own: after a fresh `git clone`, after pulling someone's change to `uv.lock`, and in the Dockerfile. Day to day, `uv run` syncs for you.

## Inspecting dependencies: `uv tree`

`uv tree` prints the dependency graph from `uv.lock`: what you asked for, and what each of those pulled in.

| Command | What it shows |
|---|---|
| `uv tree` | The full tree, starting from your direct dependencies |
| `uv tree --depth 1` | Only your direct dependencies and their locked versions (a quick "what did I actually get?" check) |
| `uv tree --package google-adk` | Only the subtree under one package |
| `uv tree --invert --package google-genai` | **Why is this installed?** Lists every package that depends on it, up to your direct dependencies |
| `uv tree --outdated` | Marks packages that have a newer version available |
| `uv tree --no-dev` | The production tree only (what the Docker image gets) |
| `uv tree --only-dev` | Only the dev group (pytest, httpx, …) |
| `uv tree --prune pydantic` | The tree with one package (and its subtree) hidden, to cut noise |

**Habit:** run `uv tree --depth 1` after every `uv add` to check the versions you actually got.

To debug a surprise version:

1. `uv tree --depth 1` shows the version you got.
2. `uv tree --invert --package <suspect>` shows who constrains the suspect.
3. `uv add "pkg>=X"` forces the version you want. uv then either fixes the lock file or prints the exact conflict.

Real example (2026-11-29): `uv add google-adk` installed **v0.0.1**, an empty placeholder. Every ADK 2.x requires `google-genai<3`, but `pyproject.toml` pinned `google-genai>=3.6.1`. The only ADK release that fit was the one with no requirements, so uv "succeeded" with it. Fix: `google-genai>=2.34,<3` and `google-adk>=2.15`. Lesson: give important packages a lower bound, and let the framework own the versions of its own sub-dependencies.

## Windows gotcha

`uv sync` failing with **"Access is denied" (os error 5)** usually means VS Code, a running Python process or OneDrive has files in `.venv` open. Close what you can, then delete `.venv` (`rm -rf .venv`, or `Remove-Item -Recurse -Force .venv` in PowerShell) and run `uv sync`. Deleting `.venv` is always safe because it is rebuilt from `uv.lock`.

## Deployment (Docker / Cloud Run)

```dockerfile
FROM python:3.13-slim                      # must match .python-version
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./             # dependency files first (Docker layer cache)
RUN uv sync --frozen --no-dev --no-install-project

COPY app ./app                             # code last: code changes don't re-install deps
CMD ["uv", "run", "--no-sync", "fastapi", "run", "app/main.py", "--port", "8080"]
```

| Flag | Meaning |
|---|---|
| `--frozen` | Install exactly what `uv.lock` says and don't re-resolve, even if `pyproject.toml` changed |
| `--locked` | Stricter: fail if `uv.lock` doesn't match `pyproject.toml` (good for CI) |
| `--no-dev` | Leave out the dev group (pytest, etc.) |
| `--no-install-project` | Install the dependencies but not your own project (its code isn't copied in yet) |
| `--no-sync` (on `uv run`) | Don't check or modify `.venv`, just run |

## Daily loop

1. `uv add <thing>` (or `uv add --dev <thing>`)
2. `uv run pytest`
3. Commit `pyproject.toml` **and** `uv.lock` together
