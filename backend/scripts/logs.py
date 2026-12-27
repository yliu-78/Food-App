"""Load the app's logs into plain Python objects (dicts, lists, datetimes).

Two sources:
  1. Saved runs: Firestore `users/{uid}/runs/{request_id}`, one `AgentTrace` per message.
     This is the full detail (holds user text: keep the output on your machine).
  2. Cloud Logging: the one-line `agent_run` summaries and every other log line from
     Cloud Run. No user content.

What gets converted (everything else is left as it is):
  - strings that hold JSON (`AgentTrace.events`, the model's reply inside each event,
    a `textPayload` that is JSON) → dicts / lists, recursively
  - ISO timestamps ("2026-12-24T10:00:00.123Z") → timezone-aware `datetime`
  - ADK's `timestamp` (Unix seconds as a float) → `datetime`
  - Cloud Logging `httpRequest` numbers sent as strings ("1234", "0.52s") → int / float
Prose like `final_state["user_profile"]` is not JSON, so it stays a string.

Use from the repo root, in `# %%` cells (VS Code "Run Cell") or a REPL:

    from backend.scripts.logs import load_runs, fetch_logs, run_steps, pretty

    runs = load_runs(limit=20)                  # newest first, all users
    runs[0]["final_state"]["reply"]["content"]  # a dict, not a string
    for step in run_steps(runs[0]): print(step)
    pretty(runs[0]["events"][-1])

    logs = fetch_logs('jsonPayload.message="agent_run"', freshness="2d")
    [(r["timestamp"], r["latency_ms"], r["cost_usd"]) for r in logs]

Or from the terminal (prints a short table of recent runs, no user text):
    uv run --project backend python -m backend.scripts.logs
"""

import json
import os
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")  # GOOGLE_CLOUD_PROJECT for Firestore + gcloud

# A full ISO-8601 date-time, nothing before or after it. Plain dates and other strings
# that merely contain a date are left alone.
_ISO_DATETIME = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?$")
_UNIX_TIME_KEYS = {"timestamp"}  # ADK Event.timestamp is Unix seconds


# --- the converter ------------------------------------------------------------------

def deep_parse(value: Any, key: str | None = None) -> Any:
    """Return `value` with JSON strings, timestamps and nested containers converted.

    In → out:
        '{"a": "[1, 2]"}'               → {"a": [1, 2]}
        "2026-12-24T10:00:00Z"          → datetime(2026, 12, 24, 10, 0, tzinfo=UTC)
        1766570400.5 (key="timestamp")  → datetime(...)
        "Hello {name}"                  → "Hello {name}"   (not valid JSON: unchanged)
    Never raises on odd input: anything it can't convert is returned unchanged.
    """
    if isinstance(value, dict):
        return {k: deep_parse(v, k) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [deep_parse(v) for v in value]
    if isinstance(value, str):
        return _parse_string(value)
    if key in _UNIX_TIME_KEYS and isinstance(value, int | float) and value > 1e9:
        return datetime.fromtimestamp(value, UTC)
    return value  # int, float, bool, None, datetime (Firestore already gives datetimes)


def _parse_string(text: str) -> Any:
    stripped = text.strip()
    if stripped[:1] in ("{", "[") and stripped[-1:] in ("}", "]"):
        try:
            return deep_parse(json.loads(stripped))  # recurse: JSON inside JSON
        except json.JSONDecodeError:
            return text
    if _ISO_DATETIME.match(stripped):
        try:
            return datetime.fromisoformat(stripped.replace("Z", "+00:00"))
        except ValueError:
            return text
    return text


def pretty(value: Any) -> None:
    """Print anything from this module as indented JSON (datetimes as ISO strings)."""
    print(json.dumps(value, indent=2, default=str, ensure_ascii=False))


# --- source 1: saved runs in Firestore ----------------------------------------------

def load_runs(uid: str | None = None, limit: int | None = 50,
              since: datetime | None = None) -> list[dict]:
    """Saved runs (`AgentTrace` docs) as fully parsed dicts, newest first.

    uid=None reads every user's runs (`collection_group("runs")`); give a uid for one
    user. `since` keeps runs with created_at >= since (give a timezone-aware datetime).
    Each dict also gets `_path`, the Firestore document path, for finding it in the console.

    Reads every matching doc, then filters and sorts in Python: ordering a collection
    group in Firestore needs an extra index, and the pilot has only hundreds of runs.
    """
    from google.cloud import firestore  # imported here so log-file helpers work without it

    db = firestore.Client()
    query = (db.collection("users").document(uid).collection("runs") if uid
             else db.collection_group("runs"))
    runs = []
    for doc in query.stream():
        data = doc.to_dict()
        runs.append({**deep_parse(data), "_path": doc.reference.path,
                     "_events_raw": data.get("events", [])})  # for adk_events()
    if since:
        runs = [r for r in runs if r["created_at"] >= since]
    runs.sort(key=lambda r: r["created_at"], reverse=True)
    return runs[:limit] if limit else runs


def run_steps(run: dict) -> list[dict]:
    """One short row per ADK event in a run: who acted and what they did.

    Out, e.g.:
        {"time": datetime, "author": "food_agent", "did": "call load_skill",
         "detail": {"skill_name": "recipe-creation"}, "tokens_in": 4210, "tokens_out": 35}
        {"time": ..., "author": "food_agent", "did": "reply", "detail": {"kind": "recipe", ...}}
    """
    rows = []
    for event in run.get("events", []):
        usage = event.get("usage_metadata") or {}
        base = {"time": event.get("timestamp"), "author": event.get("author"),
                "tokens_in": usage.get("prompt_token_count"),
                "tokens_out": usage.get("candidates_token_count"),
                "tokens_thinking": usage.get("thoughts_token_count")}
        parts = (event.get("content") or {}).get("parts") or []
        for part in parts:
            if part.get("thought"):
                continue  # thought summaries, if any: skip
            if "function_call" in part:
                call = part["function_call"]
                rows.append({**base, "did": f"call {call.get('name')}", "detail": call.get("args")})
            elif "function_response" in part:
                resp = part["function_response"]
                rows.append({**base, "did": f"result {resp.get('name')}",
                             "detail": resp.get("response")})
            elif "text" in part and part["text"] != "":
                text = part["text"]
                rows.append({**base, "did": "reply" if isinstance(text, dict | list) else "text",
                             "detail": text})
        queries = (event.get("grounding_metadata") or {}).get("web_search_queries")
        if queries:
            rows.append({**base, "did": "google search", "detail": queries})
        if not parts and not queries:
            rows.append({**base, "did": "(no content)", "detail": None})
    return rows


def adk_events(run: dict) -> list:
    """The run's events as real ADK `Event` objects (attribute access, ADK's helpers).

    Built from the original strings `load_runs` keeps in `_events_raw`, because ADK
    wants the reply as a string again. Events saved by an older ADK may fail to load:
    check `run["adk_version"]`.
    """
    from google.adk.events import Event

    return [Event.model_validate_json(raw) for raw in run["_events_raw"]]


# --- source 2: Cloud Logging ----------------------------------------------------------

def fetch_logs(log_filter: str = "", limit: int = 200, freshness: str = "1d",
               service: str = "food-app-backend") -> list[dict]:
    """Recent Cloud Run log lines via `gcloud logging read`, flattened and parsed, newest first.

    log_filter: Logging query language, the same text as in Logs Explorer, e.g.
        'jsonPayload.message="agent_run"'   or   'severity>=WARNING'
    freshness: how far back, e.g. "1h", "2d".
    Needs `gcloud auth login` done once (you have it from the deploys).
    """
    gcloud = shutil.which("gcloud") or shutil.which("gcloud.cmd")
    if not gcloud:
        raise RuntimeError("gcloud not found on PATH")
    parts = ['resource.type="cloud_run_revision"', f'resource.labels.service_name="{service}"']
    if log_filter:
        parts.append(f"({log_filter})")
    cmd = [gcloud, "logging", "read", " AND ".join(parts), f"--limit={limit}",
           f"--freshness={freshness}", "--format=json"]
    if project := os.environ.get("GOOGLE_CLOUD_PROJECT"):
        cmd.append(f"--project={project}")
    out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=True)
    return [flatten_entry(e) for e in json.loads(out.stdout or "[]")]


def load_log_file(path: str | Path) -> list[dict]:
    """A saved log export, flattened and parsed. Accepts both shapes:
       - a JSON array (`gcloud logging read --format=json > logs.json`, or
         Logs Explorer → Download → JSON)
       - JSON Lines, one entry per line (e.g. our own local JSON output)
    """
    text = Path(path).read_text(encoding="utf-8").strip()
    if text.startswith("["):
        entries = json.loads(text)
    else:
        entries = [json.loads(line) for line in text.splitlines() if line.strip()]
    return [flatten_entry(e) if "jsonPayload" in e or "textPayload" in e or "httpRequest" in e
            else deep_parse(e) for e in entries]


def flatten_entry(entry: dict) -> dict:
    """One Cloud Logging entry → one flat dict, ready for a table.

    In:  {"timestamp": "2026-12-24T10:00:00Z", "severity": "INFO",
          "jsonPayload": {"message": "agent_run", "latency_ms": 41000, ...},
          "resource": {"labels": {"revision_name": "food-app-backend-00002-abc"}}, ...}
    Out: {"timestamp": datetime, "severity": "INFO", "message": "agent_run",
          "latency_ms": 41000, ..., "revision": "food-app-backend-00002-abc",
          "trace": "...", "_raw": <the whole parsed entry>}
    Our own fields (jsonPayload) go to the top level; a field that clashes with an
    entry-level name keeps the entry's value (the payload copy stays in `_raw`).
    """
    entry = deep_parse(entry)
    row = {"timestamp": entry.get("timestamp"), "severity": entry.get("severity"),
           "revision": entry.get("resource", {}).get("labels", {}).get("revision_name"),
           "trace": entry.get("trace"), "log": unquote(entry.get("logName", "").rsplit("/", 1)[-1])}

    payload = entry.get("jsonPayload")
    text = entry.get("textPayload")
    if isinstance(text, dict):  # a JSON line Cloud Logging didn't parse: deep_parse did
        payload = text
    elif text is not None:
        row["message"] = text
    if isinstance(payload, dict):
        row = {**payload, **{k: v for k, v in row.items() if v is not None}}

    if http := entry.get("httpRequest"):  # request lines Cloud Run writes itself
        row.update(method=http.get("requestMethod"), url=http.get("requestUrl"),
                   status=http.get("status"),
                   latency_s=_seconds(http.get("latency")),
                   response_bytes=_to_int(http.get("responseSize")))
    row["_raw"] = entry
    return row


def _seconds(value: Any) -> float | None:
    """Cloud Logging durations: "0.523412s" → 0.523412."""
    if isinstance(value, str) and value.endswith("s"):
        try:
            return float(value[:-1])
        except ValueError:
            return None
    return value if isinstance(value, int | float) else None


def _to_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


# --- quick look from the terminal ----------------------------------------------------

if __name__ == "__main__":
    # Summary columns only, so nothing personal is printed.
    for run in load_runs(limit=15):
        print(f"{run['created_at']:%Y-%m-%d %H:%M}  {run['latency_ms'] / 1000:6.1f}s  "
              f"${run.get('cost_usd') or 0:.4f}  {','.join(run['skills_loaded']) or '-':<16}  "
              f"{run.get('error') or 'ok'}")
