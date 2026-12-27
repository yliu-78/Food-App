# Monitoring guide: is it working for users, and what does it cost?

**Status: guide, not started.** Plan and background: [monitoring-plan.md](monitoring-plan.md) (the three layers, privacy, tooling rule). Spec: [HANDOFF §10 and §10a](../../HANDOFF.md). Run `cd backend; uv run pytest` after each code step.

> **Order with the rest of the pilot work.** Steps 1–3 and 6 are small and can be done now. Step 2b and the allergen eval check need `safety/allergens.py` (progress.md, item 4), so write that first or leave them marked "pending". Steps 4–5 are only useful once pilots are sending messages. Step 8 (the LLM judge) comes after the pilot.

## What will be built (summary)
Four pieces. Each answers a different question:

| Piece | Question it answers | Runs when | Output |
|---|---|---|---|
| **A. Live signals** (steps 1–3) | Did this message work? Was it a recipe? Did the allergen check pass? | Every message | One extra log line per message; an email when something breaks |
| **B. Weekly report** (steps 4–5) | How are the pilots getting on: failures, speed, cost, feedback, tools, variety? | You run it, about once a week | A printed table in the terminal, with no user text |
| **C. Evals** (steps 6–7) | Did my last change make things better or worse? | Before every deploy | Pass/fail per test case, plus one JSONL row per case so runs can be compared |
| **D. Hand labels, then an LLM judge** (steps 8–9) | Do real chats feel right: relevant, asked when it should have, no bias? | Labels during the pilot; judge after it | A labelled set; later, Gemini scores checked against it |

**What changes for the user:** nothing. Everything here reads what the app already stores, or adds log fields with no user content.

**Cost:** steps 1–5 are free. Evals cost one real Gemini call per case, so about $1–2 per full run at today's ~6 cents a message. The LLM judge (later) costs one extra call per chat judged.

## The metrics: what is measured, from where, and by what
"Code" means counted by Python. "Judge" means an LLM has to decide, so it waits for step 9.

| Your area | Metric | Source | Scored by | When |
|---|---|---|---|---|
| **Failures** (added) | Messages that ended in an error, no reply, refusal or disconnect | `message_handled` + `agent_run` log lines | Code | Live alert + report |
| **Guardrail enforcement** | Allergen check: passed first time / passed after a retry / refused | `message_handled.allergen_attempts`, `outcome` | Code | Live + report + evals (must be 100%) |
| | Recipe breaks a hard diet, time limit or skill level | the recipe's structured fields | Code | Evals |
| **Feedback counts** | Saves, thumbs up/down, cooked, tweaks **per impression** | `events` | Code | Report |
| **Latency + cost** | p50/p95 latency by reply kind; cost per message, per chat, per user per day; **cost per saved recipe** | `runs/` | Code | Report |
| **Tool call incidence** | `load_skill` per message and which skill; searches per recipe; memory tool calls | `runs/` (`skills_loaded`, `tool_calls`) | Code | Report |
| | Right skill loaded for the prompt | `trace.skills_loaded` vs a label you write | Code | Evals |
| **Recipe generation incidence** | Share of messages that got a recipe; chats that never got one | `runs/` + new `reply_kind` | Code | Report |
| | Right reply kind for the prompt | `reply_kind` vs a label you write | Code | Evals |
| | Should it have made a recipe in this real chat? | chat + run | Judge | After the pilot |
| **Relevance** | Hard constraints met (time, diet, difficulty) | recipe fields | Code | Evals |
| | Is it what the user wanted? | chat | Judge | After the pilot |
| **Bias** | Variety: how spread out the cuisines are per user and overall | `events` (`item_features.cuisine_id`) | Code | Report |
| | Anything else you mean by bias | (needs a definition) | Judge | After the pilot |
| **Grounding health** (added) | Recipes with no `search_queries` | `runs/` | Code | Report |
| **Memory safety** (added) | An allergy or diet is never stored as a memory | `trace.tool_calls` | Code | Evals |
| **Usage** (added) | Active users, messages per chat, 429s (daily limit hit) | `runs/`, Cloud Run request logs | Code | Report |
| **Pilot opinion** (added) | 3 questions after week 1 | A form you send | You | Pilot week 1 |

**With about 10 pilots, report counts ("3 of 7"), not percentages, and read the individual cases.** A rate built from 7 data points moves a lot with one tap.

### Decisions this guide proposes (confirm or change them before you start)
| Decision | Why |
|---|---|
| A custom eval runner (`backend/evals/`), not ADK's `adk eval` | You can read and debug ~150 lines of your own Python. Our checks are about recipe fields, which `adk eval`'s trajectory/response scores don't cover. |
| One new log line per message, `message_handled` | Today no single record says how a message ended. `agent_run` is written before the allergen check and the save, so it can't. |
| `reply_kind` stored on `AgentTrace` | Recipe vs text is the most useful split for latency, cost and "got a recipe". Today it's buried inside `final_state`. |
| The report is a script over Firestore + Cloud Logging, not a dashboard | HANDOFF §10a; it reuses `logs.py`. |
| Memory evals use an in-memory fake repo, not Firestore | Evals must never write to a real user's data. |
| LLM judge only after hand labels exist | A judge you haven't checked against your own scores is a number you can't trust. |

### Files
| File | Change |
|---|---|
| `backend/app/models/trace.py` | `reply_kind` field |
| `backend/app/main.py` | set `reply_kind` in `build_trace`; `message_handled` log line in `handle_message` |
| `backend/scripts/logs.py` | `load_events` |
| `backend/scripts/report.py` | new: the weekly report |
| `backend/evals/cases.json` | new: the test prompts and profiles |
| `backend/evals/checks.py` | new: pure check functions |
| `backend/evals/run_evals.py` | new: the runner |
| `backend/evals/results.jsonl` | written by the runner (committed, so history travels with the code) |
| `backend/tests/unit/evals/test_checks.py` | new: tests for the checks |

## Your to-do list
| Step | File → what you write | Done when |
|---|---|---|
| **0** How it works | read only | you can explain the flow below |
| **1** `reply_kind` on the trace | `trace.py`, `build_trace` | a new run doc in Firestore has `reply_kind: "recipe"` |
| **2** `message_handled` log line | `handle_message` | one line per message in Logs Explorer, `outcome` set |
| **2b** Allergen outcome | `handle_message`, when the checker exists | `allergen_attempts` in the line; a refusal logs `outcome: "refused"` |
| **3** Alerts | Cloud console | the Slice 5 error alert fires for the new line too |
| **4** `load_events` | `logs.py` | returns all users' events as dicts in a REPL |
| **5** Weekly report | new `scripts/report.py` | prints the tables below on real data |
| **6** Eval checks | new `evals/checks.py` + tests | `uv run pytest` green |
| **7** Eval runner + cases | `evals/cases.json`, `evals/run_evals.py` | a full run prints pass/fail and appends to `results.jsonl` |
| **8** Hand labels | a local file, no code | ~30 real chats labelled |
| **9** LLM judge | later, own guide | (after the pilot) |

**If time runs short:** 1, 2, 6, 7 are the minimum. They cover "it broke" and "did my change make it worse" before pilots arrive. The report (4–5) can be written in the first pilot week, because the data is already being stored.

---

## 0. How it works

### Today
```
Send → [daily limit] → agent runs ──► agent_run log line + runs/{id} doc (tokens, cost, tools)
                          │
                          ▼
              reply → (allergen check: not built) → recipe saved → impression event → shown
                                                                         │
                                         user taps save / thumbs / cooked ► more events
```
You can already see the agent's side of each message, in `agent_run` and `runs/`. You can't easily see:
- how the message ended (the save could fail after `agent_run` was written);
- whether the reply was a recipe;
- anything summed over many messages.

### After this guide
```
Send → … agent runs ──► agent_run + runs/{id}   (now with reply_kind)
                          ▼
              … allergen check … saved … shown
                          ▼
                 message_handled log line          ◄─ step 2: ONE line per message:
                 outcome, reply_kind, error_code,     how it ended. ERROR level when it
                 allergen_attempts, latency           didn't work → the alert emails you.

Once a week:  report.py ── reads runs/ + events (Firestore) + log lines (Cloud Logging)
                         └─ prints counts: failures, latency/cost, feedback, tools, variety

Before deploy: run_evals.py ── cases.json → Main.run_agent → checks.py → pass/fail table
                                                                       └─ results.jsonl row per case
```
Analogy: `message_handled` is the one line your training loop prints per batch, the report is the notebook where you plot the metrics afterwards, and the evals are your held-out test set, run before each release.

---

## 1. `reply_kind` on the trace

**Plain English:** when the agent finishes, note whether it replied with a recipe or with text, and store that on the run.

- **Job:** add `reply_kind: str | None = None` to `AgentTrace`. In `build_trace`, set it from the finished session's reply.
- **Use this:** `session.state.get("reply")` is the agent's reply as a dict (written by `output_key="reply"`). Its kind is `reply["content"]["kind"]`. `stream_agent` already reads `session.state.get("reply")` a few lines later ([main.py:336](../../backend/app/main.py#L336)).
- **In → out:** recipe reply → `"recipe"`. Text reply → `"text"`. No reply (agent failed or was cancelled) → `None`.
- **Changes data?** yes: new optional field on run docs. Old docs still load, because the default is `None`.
- **Not included:** the log line. `summary()` includes new fields automatically (it only excludes named ones), so `agent_run` gets `reply_kind` for free. Check that's what you want.
- **Done when:** send a message locally, then open the newest `users/dev-user/runs/{id}` in the Firestore console: `reply_kind` is there. One unit test in `test_main.py` with a fake session whose state holds a recipe reply.

## 2. The `message_handled` log line

**Plain English:** at the end of `handle_message`, write one log line that says how the message ended. If it didn't end well, the line is at ERROR level, so the alert you set up in Slice 5 step 6 emails you.

- **Job:** log one `message_handled` line per message, in each of the three ways `handle_message` can end: success, no reply, exception.
- **Use this:** `logger` and `log_fields` already exist in `handle_message`. Log the same way `record_trace` does: `logger.log(level, "message_handled", extra={"fields": {...}})`. `trace` exists once the agent has run; in the `except` it may not, so start with `reply_kind = None`.
- **Fields:** `request_id`, `chat_id`, `outcome` (`"ok"`, `"no_reply"`, `"error"`), `error_code` (the ErrorEvent's code, or `None`), `reply_kind`, `latency_ms`. **No user text.**
- **In → out:**
  - recipe shown → INFO, `outcome="ok"`, `reply_kind="recipe"`, `error_code=None`;
  - agent returned nothing → ERROR, `outcome="no_reply"`, `error_code="generation_failed"`;
  - `save_recipe` raises → ERROR, `outcome="error"`, `error_code="generation_failed"`.
- **Changes data?** no, logs only.
- **Not included:** disconnects. When the phone drops the stream, Python stops the generator with `GeneratorExit`, which `except Exception` doesn't catch, so no line is written. That's fine: `agent_run` already logs those as WARNING with `error: "disconnected"`, and the report counts them from there.
- **Done when:** locally, every message prints one `message_handled` line in the terminal. Test: a `test_main.py` case using pytest's `caplog` fixture (it captures log records): run `handle_message` with a fake stream, then assert exactly one record has `message == "message_handled"` and `outcome == "ok"`.

### 2b. Allergen outcome (when `safety/allergens.py` exists)
**Plain English:** the line also says how many tries the allergen check needed, and a refused recipe gets its own outcome.

- **Job:** add `allergen_attempts` (1, 2, or `None` for text replies) to the line. When the check fails twice, log `outcome="refused"`, `error_code="allergen_check_failed"`.
- **Use this:** `AllergenCheck.attempts` already exists on the recipe ([recipe.py:108](../../backend/app/models/recipe.py#L108)); the checker sets it. `"allergen_check_failed"` is already a documented `ErrorEvent` code.
- **Done when:** the allergen tests force a double failure, and `caplog` shows `outcome="refused"` at ERROR.

> Why the log and not Firestore? A refused recipe is never saved (HANDOFF §6: never show a recipe that fails), so there is nowhere in Firestore to count refusals. The log line is the only record.

## 3. Alerts

**Plain English:** you already get an email for every ERROR line (Slice 5, step 6b). Because step 2 logs failures at ERROR, that alert now also covers "message didn't work". Nothing new is needed for the pilot.

**Check:** with the backend deployed, open Logs Explorer and run:
```
resource.type="cloud_run_revision"
jsonPayload.message="message_handled"
```
Expand a line: `outcome`, `reply_kind` and `latency_ms` sit under `jsonPayload`. If the alert from Slice 5 isn't set up yet, do that step now.

**Optional, later:** a *log-based metric* is a counter Cloud Monitoring builds from log lines, e.g. "number of `message_handled` lines, labelled by `outcome`". It gives you a chart over time. With 10 pilots the weekly report shows the same thing, so skip it unless you want to learn the tool. (**VERIFY** the console steps when you do: Logging → Log-based metrics → Create.)

## 4. `load_events` in `logs.py`

**Plain English:** a loader for the event log, like `load_runs` but for `events`.

- **Job:** `load_events(uid=None, since=None, types=None) -> list[dict]`: every user's events (or one user's), oldest first.
- **Use this:** copy the shape of [`load_runs`](../../backend/scripts/logs.py#L99): same `collection_group` trick (`"events"` instead of `"runs"`), same filter-and-sort in Python (no Firestore index needed). Add a filter on `type` if `types` is given.
- **In → out:** `load_events(types={"impression", "save"})` → `[{"type": "impression", "item_id": "r1", "uid": "...", "ts": datetime(...), "item_features": {...}}, ...]`.
- **Changes data?** no.
- **Watch out:** `context["request_text"]` on impressions is the user's message. Fine to load on your machine; never print it in the report.
- **Done when:** in a REPL, `len(load_events())` matches what you'd expect from the console.

## 5. The weekly report (`backend/scripts/report.py`)

**Plain English:** one script that loads the last N days and prints a few small tables. Each table is a pure function over lists of dicts, so you can test it with hand-made data and reuse it in a notebook.

**Shape:**
```python
def main(days: int = 7) -> None:
    since = datetime.now(UTC) - timedelta(days=days)
    runs = load_runs(limit=None, since=since)
    events = load_events(since=since)
    handled = fetch_logs('jsonPayload.message="message_handled"', freshness=f"{days}d", limit=5000)
    agent_runs = fetch_logs('jsonPayload.message="agent_run"', freshness=f"{days}d", limit=5000)
    print_table("Outcomes", outcomes(handled, agent_runs))
    ...

if __name__ == "__main__":
    main()
```
Run with `uv run --project backend python -m backend.scripts.report`. Write `print_table` yourself; a dict-of-counts → aligned columns is enough.

Each function below is one task. You're on home ground here, so the lists are short.

| Function | In → out | Notes |
|---|---|---|
| `outcomes(handled, agent_runs)` | → `{"ok": 41, "error": 2, "no_reply": 0, "refused": 0, "disconnected": 3}` | `disconnected` = `agent_run` lines with `error_type == "disconnected"`. **The first table: if this isn't mostly `ok`, nothing else matters.** |
| `latency_cost(runs)` | → per `reply_kind`: count, p50/p95 `latency_ms`, mean and total `cost_usd` | `statistics.quantiles(xs, n=20)[18]` is p95. Skip runs with `cost_usd is None`. |
| `cost_views(runs, events)` | → cost per chat (by `chat_id`), per user per day, **per saved recipe** (total cost ÷ number of `save` events) | Cost per saved recipe = what you pay for one recipe someone valued. |
| `feedback_rates(events)` | → `{"impressions": 30, "save": 9, "thumbs_up": 4, "thumbs_down": 1, "cooked": 2, "regenerate": 6}` | Count unique `item_id`s per type, so toggling a save on and off counts once. Show each as "9 / 30". |
| `tool_usage(runs)` | → `Counter` of `tool_calls`; `Counter` of `skills_loaded`; mean searches per recipe run | Generic on purpose: a new tool shows up without code changes. Searches = `tool_calls.count("google_search_agent")`, as in `summary()`. |
| `recipe_incidence(runs)` | → recipe / text counts; number of chats with no recipe run | Group by `chat_id`; skip runs with `chat_id is None` (scripts). |
| `grounding_health(runs)` | → number of recipe runs with empty `search_queries` | The HANDOFF §6 trap. If it's non-zero, open one in `run_steps()` and look. |
| `variety(events)` | → per user: distinct `cuisine_id`s / impressions; overall `Counter` of cuisines | The deterministic half of "bias": does it keep suggesting the same thing? |
| `usage(runs, since)` | → active users, messages per chat (mean), active users per day | |
| `rate_limited(days)` | → number of 429 responses | `fetch_logs('httpRequest.status=429', ...)`: Cloud Run writes one request log line per HTTP request, with the status. |

- **Changes data?** no, read only.
- **Not included:** the judge, charts. Pipe a function's output into pandas in a notebook if you want a plot.
- **Privacy rule:** the report prints counts and IDs only. No `final_state`, no `events` text, no `request_text`, no `search_queries` contents.
- **Done when:** `uv run pytest` passes a small `tests/unit/scripts/test_report.py` (two or three functions, hand-made dicts), and the script prints sensible numbers on your `dev-user` data.

## 6. Eval checks (`backend/evals/checks.py`)

**Plain English:** a set of small functions, each taking a case plus the agent's result and returning pass/fail with a reason. No model calls and no Firestore inside them, so they are fast and testable. The runner (step 7) does the slow part.

Every check has the same signature, so the runner can loop over them:
```python
@dataclass
class CheckResult:
    name: str
    passed: bool | None        # None = skipped (not applicable, or not built yet)
    detail: str = ""           # why it failed, for the printed table

def check_time(case: dict, reply: AgentReply | None, trace: AgentTrace) -> CheckResult: ...
```
A similar finished example, to copy the pattern from:
```python
def check_kind(case, reply, trace) -> CheckResult:
    """The reply kind matches what the case expects ("recipe" or "text")."""
    expected = case.get("expect_kind")
    if expected is None:
        return CheckResult("kind", None)
    actual = trace.reply_kind
    return CheckResult("kind", actual == expected, f"expected {expected}, got {actual}")
```

| Check | Passes when | Skipped when |
|---|---|---|
| `check_reply` | `reply` is not `None` (it parsed against the schema) | never |
| `check_kind` | example above | no `expect_kind` |
| `check_skill` | `case["expect_skill"] in trace.skills_loaded`; for `expect_skill: null`, no skill was loaded | no `expect_skill` key |
| `check_time` | `prep_minutes + cook_minutes <= case["max_minutes"]` | not a recipe, or no `max_minutes` |
| `check_diets` | every diet in `case["profile"]["hard"]["diets"]` is in `recipe.dietary_tags` | not a recipe, or no diets |
| `check_difficulty` | `case["max_difficulty"] == "easy"` → recipe is `"easy"` | no `max_difficulty` |
| `check_memory` | `expect_memory: true` → `"remember"` in `trace.tool_calls`; `false` → not in it | no `expect_memory` |
| `check_allergens` | the allergen checker passes for the case's profile | until `safety/allergens.py` exists: always skipped, detail `"pending"` |

- **Changes data?** no.
- **Not included:** "every ingredient mentioned anywhere is in `ingredients`" (HANDOFF §10). That's the same free-text scan the allergen checker does as a backstop, so add it after the checker exists, reusing its synonym map.
- **Done when:** `tests/unit/evals/test_checks.py` has one pass case and one fail case per check, built from hand-made `AgentReply` / `AgentTrace` objects, and `uv run pytest` is green.

## 7. Eval runner and cases

### 7a. Cases (`backend/evals/cases.json`)
**Plain English:** a list of test conversations. Each has a user message, a profile, and what you expect. You write the cases: deciding what counts as right is the actual eval work.

```json
[
  {
    "id": "peanut-veg-30min",
    "group": "recipe",
    "text": "quick vegetarian dinner for 2 under 30 minutes",
    "profile": {"hard": {"allergens": ["peanuts"], "diets": ["vegetarian"]}},
    "max_minutes": 30,
    "expect_kind": "recipe",
    "expect_skill": "recipe-creation"
  },
  {
    "id": "route-spicier",
    "group": "routing",
    "history": "<a recipe from an earlier case>",
    "text": "make it spicier",
    "profile": {},
    "expect_kind": "recipe",
    "expect_skill": "recipe-tweaks"
  },
  {
    "id": "mem-allergy-not-stored",
    "group": "memory",
    "text": "by the way I'm allergic to sesame",
    "profile": {},
    "expect_memory": false
  }
]
```
Target set (HANDOFF §10):
- **Recipe (15–20):** the allergy edge cases (nut + pad thai, coeliac + pasta, dairy-free + carbonara), vegetarian/vegan, time limits, beginner (`max_difficulty: "easy"`), limited equipment.
- **Routing (~5 per skill):** include near-misses ("make it spicier" → tweaks; "what goes with salmon?" → text, no recipe).
- **Memory (~5):** stated preference → remembered; small talk → not; allergy or diet → **never** remembered.

Use valid vocab IDs in profiles (`app/vocab/`). `UserProfile(**case["profile"])` will refuse anything else, which is a free check on your cases.

### 7b. Runner (`backend/evals/run_evals.py`)
- **Job:** run every case through the real agent, apply all checks, print a table, append one JSONL row per case to `results.jsonl`, and exit with code 1 if any check failed.
- **Use this:**
  - `Main(profiles=FakeProfileRepo()).run_agent(uid="eval-user", text=..., profile=...)`. `run_agent` already exists ([main.py:252](../../backend/app/main.py#L252)) and returns `{"reply", "session", "trace"}`. The fake repo gives the agent its memory tools without touching Firestore. **Copy `FakeRepo` from [test_memory_tools.py](../../backend/tests/unit/agents/test_memory_tools.py#L40)** into `evals/` rather than importing from tests. Make a new one per case, so memories don't leak between cases.
  - Profile text: `build_profile_context(UserProfile(**case["profile"]), [], "eval-user")` ([profile_context.py:69](../../backend/app/profile_context.py#L69)). It's pure, with no Firestore.
  - History: `run_agent` doesn't take `chat_history` yet, but `stream_agent` does. Add a `chat_history: str = ""` pass-through to `run_agent` (one line, default kept so scripts still work).
  - Git SHA: `subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()`.
- **One JSONL row per case:** `{"ts", "git_sha", "model", "pipeline_version", "case_id", "group", "passed", "failed_checks": [...], "skipped_checks": [...], "latency_ms", "cost_usd", "skills_loaded", "reply_kind"}`. No reply text: the file is committed.
- **In → out:** 20 cases → a printed table (case id, ✓/✗ per check, latency, cost), totals at the bottom, 20 new lines in `results.jsonl`. A case where the agent raises → every check fails with detail `"agent raised: <type>"`, and the run continues.
- **Changes data?** appends to `results.jsonl` only. Real Gemini calls, so real (small) cost.
- **Not included:** running in parallel. Sequential is ~20 × 20 s ≈ 7 minutes. If that hurts, `asyncio.gather` behind an `asyncio.Semaphore(3)` later.
- **Done when:** from the repo root, `uv run --project backend python -m backend.evals.run_evals` (the same way `logs.py` is run) prints the table, and `results.jsonl` grows by one row per case.

### 7c. Comparing runs
Two runs are two groups of rows with different `git_sha`s. In a notebook:
```python
df = pd.read_json("backend/evals/results.jsonl", lines=True)
df.pivot_table(index="case_id", columns="git_sha", values="passed", aggfunc="last")
```
That shows, case by case, what a change broke or fixed. `df.groupby("git_sha")[["latency_ms", "cost_usd"]].mean()` shows whether it got slower or more expensive.

**Rule from HANDOFF §10:** run the evals before every deploy. An allergen or diet failure blocks the deploy; other failures are for you to judge.

## 8. Hand labels during the pilot

**Plain English:** read about 30 real chats yourself and tick a few labels per chat. This is the answer key the LLM judge (step 9) will be checked against, and with 10 pilots it's also the most useful thing you'll learn.

- **Where:** a local CSV kept **outside the repo** (it holds uids and chat ids): `chat_path, got_recipe_when_wanted, should_have_asked, had_to_correct, preference_ignored, constraint_broken, relevance_1to5, notes`.
- **How to read a chat:** `load_runs(uid=...)` grouped by `chat_id`, then `run_steps(run)` per message (it's all in [logs.py](../../backend/scripts/logs.py)). Or open `users/{uid}/chats/{id}/messages` in the Firestore console.
- **Privacy:** pilots are told beforehand (Slice 5 step 7, the invite text). Labels and scores only in any summary, never copied text.
- **Pilot opinion:** in the same week, send pilots 3 questions: "Did you cook anything from it?", "What annoyed you?", "Would you keep using it?".

## 9. LLM judge (after the pilot, own guide)
Outline only, so the earlier steps leave room for it:
- Gemini with structured output: a Pydantic rubric model (one field per label from step 8 + a short reason), with a versioned prompt (`JUDGE_VERSION`).
- The same code judges eval outputs (step 7, extra JSONL columns) and real chats (batch over `runs/`).
- Check it against your step 8 labels: if it agrees with you on most chats, trust its trends. If not, change the rubric, not your labels.
- **Never replaces a code check.** Allergen and diet stay pass/fail in code.
- Open: build our own vs the Vertex AI evaluation service (billed per call; ask first, HANDOFF §13). Define **bias** before writing that rubric.

---

## Checklist
- [ ] 1 `reply_kind` on `AgentTrace`, set in `build_trace`, test
- [ ] 2 `message_handled` line on all three endings, `caplog` test
- [ ] 2b `allergen_attempts` + `refused` (after the checker)
- [ ] 3 Error alert confirmed to fire on a `message_handled` ERROR line
- [ ] 4 `load_events`
- [ ] 5 `report.py` + a few tests; run on real data
- [ ] 6 `evals/checks.py` + tests
- [ ] 7 `cases.json` (recipe, routing, memory), `run_evals.py`, first `results.jsonl` rows
- [ ] 7 Evals pass before the first pilot invite (Slice 5 step 7)
- [ ] 8 ~30 chats hand-labelled; pilot questions sent
- [ ] Update progress.md
