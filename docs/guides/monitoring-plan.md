# Monitoring plan: telemetry, evals, chat judging

> **Status: plan. The step-by-step guide is [monitoring.md](monitoring.md)** (metrics table, steps, checklist). This file keeps the background: the three layers, stores, privacy and GCP options. Spec: [HANDOFF §10 and §10a](../../HANDOFF.md).

## Summary
We want to know two things, before and during the pilot: **is it working for users** (success) and **what does it cost**. Three layers answer that, each with a different question, timing and data source:

| Layer | Question | When it runs | Data | Who/what scores it |
|---|---|---|---|---|
| **1. Real-time telemetry** | How fast, how expensive, which tools, what feedback? | Every request, automatically | `AgentTrace` → `users/{uid}/runs/`, events, JSON logs | Code (counts, sums, rates) |
| **2. Standardised evals** | Is the system getting better or worse between versions? | Before every deploy, fixed prompt set | `backend/evals/` → JSONL results file | Deterministic checks + optional LLM judge |
| **3. Judging chat logs** | How do real users experience it overall? | Batch job, periodically | Saved chats + runs | LLM judge (Gemini, structured output) |

**Rule: Google only.** GCP + Gemini + our own Python (Firestore, pandas). No third-party LLM tracing (HANDOFF §12). GCP built-ins are evaluated first; anything paid needs a yes first (HANDOFF §13).

## How the pieces fit
Three different stores, three different jobs. Don't mix them up:

| Store | Holds | Read by | User content? |
|---|---|---|---|
| **Firestore** (`runs/`, events, chats) | The truth per request / per user | Reports, the judge, the app | Yes, under `users/{uid}` (deleted with the profile) |
| **Cloud Logging** (JSON `agent_run` lines) | One summary line per request | You (Logs Explorer), log-based alerts | **No** |
| **Cloud Trace** (ADK spans) | Where time went inside one request | You, when one request was slow | No (`ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false`) |

Rough analogy: Firestore = your experiment's results tables; logs = the training script's printed metrics; Cloud Trace = a profiler.

## Layer 1: real-time telemetry
**What already exists.** `AgentTrace` ([models/trace.py](../../backend/app/models/trace.py)) is built for every request in `Main.build_trace` and records latency, input/output/thinking tokens, `tool_calls`, `skills_loaded` and `search_queries`. Events record impression, view, save, thumbs, cooked. Today the trace only reaches the logs as a summary (and not even that until logging is configured).

**Groundwork (decided, needed whatever we end up measuring):**
- Save each trace to `users/{uid}/runs/{request_id}`, with a new optional `chat_id` field so runs group into sessions.
- Price table in `config.py` (per-token prices + grounding charge, **VERIFY** Vertex pricing) so cost is calculated in one place and goes into both the trace and the log line.
- Structured JSON logging (Slice 5): `severity` + summary fields + `chat_id`, so Cloud Monitoring log-based alerts work.
- Log the `regenerate` event (the type exists in `models/event.py`, but nothing writes it yet).

**Shape of the output:** a script/notebook over `collection_group("runs")` + `collection_group("events")`, not a dashboard (HANDOFF §12). Live alerts (errors, latency) via Cloud Monitoring on the logs.

**Candidate metrics (to decide):** cost per request / session / day; latency p50/p95; tool usage (`Counter(tool_calls)`, searches per reply; generic, so new tools show up automatically); feedback rates *per impression*; tweaks per recipe (`parent_recipe_id` chains); sessions without a recipe.

**Known trap:** `search_queries` comes from `grounding_metadata`, which may be empty with structured output on Gemini 3 (HANDOFF §6). Check a real run before trusting a "0 searches" number.

## Layer 2: standardised evals
Already required by HANDOFF §10 (never cut). Same prompt + profile set every time, so results compare across versions.
- **Deterministic checks** (pass/fail): schema, allergen check, time limit, vocab IDs, ingredient coverage, right skill loaded (routing), memory behaviour.
- **Optional LLM-judge score**: Gemini with structured output and a versioned rubric, calibrated once against ~10 hand scores. Never replaces a safety check.
- **Trend tracking**: every run appends rows (git SHA, model, prompt version, pass/fail, scores, latency, cost) to a JSONL file. Comparing runs is then a pandas diff.

**To evaluate:** ADK's built-in `adk eval` (tool trajectory + response scores) may cover routing evals without a custom runner. **VERIFY** the current API.

## Layer 3: judging chat logs
**Decided:** an LLM (Gemini) reads real chats in a batch job and labels them; **pilots are told beforehand** that their chats may be analysed to improve the app (in the pilot invite / onboarding).
- Labels should be actionable ("had to correct the agent", "preference ignored", "frustrated", "no recipe reached") rather than one generic sentiment score. Final label set: open.
- Store labels and scores only, never copied chat text, in any aggregate.
- Reuses the Layer 2 judge code with a different rubric and input.

## Privacy (decided)
- `runs/` holds user text → lives under `users/{uid}`, is **included in export**, and is **deleted by "Clear activity history"** and "Delete profile" (HANDOFF §9).
- Logs, aggregates and judge outputs hold no user content.

## GCP built-ins to evaluate (VERIFY; ask before paid)
| Tool | Could cover | Cost |
|---|---|---|
| Cloud Monitoring log-based metrics + alerts | Error / latency alerts from the JSON logs | Free at our scale |
| ADK `adk eval` | Layer 2 routing + tool trajectory | Free (model calls billed as usual) |
| Vertex AI Gen AI evaluation service | Ready-made judge metrics for Layers 2 and 3 | Billed per model call; ask first |
| Agent Platform monitoring | Agent-level monitoring | After the pilot (HANDOFF §11) |

## Decided (2026-12-27; details in [monitoring.md](monitoring.md))
1. **Success metrics:** failures first (outcome per message incl. disconnects), allergen outcome, feedback per impression, recipe vs text, tool use, grounding health, variety, usage. With ~10 pilots: counts, not percentages.
2. **Cost views:** per message (by reply kind), per chat, per user per day, per saved recipe.
3. **Layer 3:** hand-label ~30 pilot chats first; the LLM judge comes after the pilot and is checked against those labels.
4. **Judge:** own code vs Vertex evaluation service is still open (ask before paid). "Bias" needs a definition; its deterministic half is cuisine variety.
5. **Pre-pilot:** `reply_kind`, `message_handled` log line, evals (checks + runner + JSONL). During the pilot: weekly report, hand labels.

## Checklist (groundwork only, for now)
- [ ] `chat_id` on `AgentTrace`; save traces to `users/{uid}/runs/`
- [ ] `runs/` in `DataExport` + deleted by Clear activity history
- [ ] Price table in `config.py`
- [ ] JSON logging with `severity` + `chat_id` (Slice 5)
- [ ] `regenerate` event logged
- [ ] Eval runner writes JSONL trend rows
- [ ] Pilot invite mentions chat analysis
- [ ] Decide the open questions → turn this into a step-by-step guide
