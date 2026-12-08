# Tracing: OpenTelemetry, ADK and Cloud Trace

What the Cloud Trace setup in [guides/step2c-deploy.md](../guides/step2c-deploy.md) (A3) actually does, and where to look at the result. Written 2026-12-06, checked against the installed ADK source (`google/adk/telemetry/`).

## 1. The problem tracing solves

Logs answer "what happened?" with a flat list of lines. For an agent run you also want to know **what took the time, and what was nested inside what**: the request took 34 s; 31 s of that was one Gemini call; inside the agent there were two LLM calls and a skill load.

A **trace** is that picture: one request as a tree of timed steps.

```
invoke_agent food_agent                        ████████████████████████████ 34.1 s
 ├─ call_llm                                   ███████████████████████      31.0 s
 │   └─ generate_content gemini-3.5-flash      ██████████████████████       30.8 s
 ├─ execute_tool load_skill                    ▌                             0.1 s
 └─ call_llm                                         ████                    2.9 s
```

If you've used **LangSmith or Langfuse** with LangChain/LangGraph, it's the same idea: the run tree you click through there is a trace. The difference is the plumbing. Those are third-party services with their own SDKs. Here everything uses an open standard and stays inside Google Cloud (HANDOFF §2: no third-party tracing).

**It's LLM tracing on general-purpose infrastructure.** The spans are agent steps (`invoke_agent`, `call_llm`, `execute_tool`) with GenAI details: model, token counts, tool arguments. Cloud Trace just stores them, the way Postgres doesn't care that a row describes a LangGraph run. Google's AI-focused views (the Agent Platform observability dashboards) read this same Cloud Trace data. Compared with LangSmith, what's missing is deliberate: no prompt or reply text (privacy), and no evals or feedback scores (those live in `evals/` and the Firestore `AgentTrace`).

## 2. The vocabulary (OpenTelemetry)

**OpenTelemetry ("OTel")** is the open standard for this, with one Python library that any vendor can receive from.

| Term | What it is | Python analogy |
|---|---|---|
| **Span** | One timed step: a name, start/end time, a parent, and **attributes** (key/value details such as model name or token counts). | A `with timer("call_llm"):` block that also remembers which block it ran inside. |
| **Trace** | All spans that share one trace id: the whole tree for one request. | The full call stack of one run, with timings. |
| **Tracer** | What code uses to create spans: `with tracer.start_as_current_span("call_llm"): ...` | A `logging.getLogger(...)`, but for spans. |
| **TracerProvider** | The global object that decides **where spans go**. With no provider set, spans are created and immediately thrown away (almost free). | The root logger's handler configuration. |
| **SpanProcessor / Exporter** | The pipeline from provider to destination. The `BatchSpanProcessor` collects finished spans in memory and a background thread sends them in batches; the **exporter** does the sending over the network. | A `logging.handlers.QueueHandler` plus an `HTTPHandler`. |
| **OTLP** | The wire format exporters use to send spans (protobuf over HTTP). | JSON-over-HTTP, but standardised for telemetry. |

The key design: **instrumented code and destination are decoupled.** ADK's code only ever calls `tracer.start_as_current_span(...)`. Whether those spans go nowhere, to Cloud Trace, to Jaeger or to Langfuse is decided once at startup by whoever sets the provider. Logging works the same way: libraries call `logger.info`, and the app decides on handlers.

## 3. What ADK already does

ADK is instrumented throughout. Its source has `with tracer.start_as_current_span(...)` around agent invocations, LLM calls, tool execution, context caching and so on (`google/adk/telemetry/tracing.py`, `flows/`, `models/google_llm.py`). It adds attributes such as:
- `gen_ai.*`: model, token usage, conversation id (OTel's standard names for GenAI)
- `gcp.vertex.agent.*`: session id, and the **content** attributes `llm_request`, `llm_response`, `tool_call_args`, `tool_response`, `data`

Today, with no provider set, all of this runs and is discarded. A3 just plugs in a destination.

## 4. What the three lines in A3 do

```python
from google.adk.telemetry import google_cloud
from google.adk.telemetry.setup import maybe_set_otel_providers

maybe_set_otel_providers([google_cloud.get_gcp_exporters(enable_cloud_tracing=True)])
```

Step by step (from the ADK source):

1. **`get_gcp_exporters(enable_cloud_tracing=True)`**
   - calls `google.auth.default()` to get credentials + project id: **ADC**, the same mechanism Vertex and Firestore use (your login locally, the service account on Cloud Run);
   - builds an `OTLPSpanExporter` pointed at **`telemetry.googleapis.com`**, Google's OTLP endpoint, using an authenticated HTTP session with those credentials;
   - wraps it in a `BatchSpanProcessor` and returns it (as an `OTelHooks` bundle).
2. **`maybe_set_otel_providers([...])`** creates a `TracerProvider` with that processor and installs it as the **global** provider (only if none is set already: "maybe"). It also picks up the standard `OTEL_*` env vars, such as `OTEL_SERVICE_NAME=food-app-backend`, which becomes the service name in Cloud Trace.

From then on, every span ADK creates is queued in memory and sent by a background thread, so the request isn't slowed down. That's why it runs once, in `lifespan`, before the first request.

**Content redaction:** with `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false`, ADK writes placeholders (`{}`) into the content attributes instead of the prompt and reply. Timings, model name and token counts are still recorded. Prompts contain allergy and diet data, so HANDOFF keeps them only in Firestore, where "Delete profile" can remove them. Traces can't be deleted per user.

## 5. The GCP side

| Piece | Role |
|---|---|
| **Telemetry API** (`telemetry.googleapis.com`) | The front door: receives OTLP from any OTel exporter. Needs the API enabled and the sender to have `roles/telemetry.tracesWriter`. |
| **Cloud Trace** (`cloudtrace.googleapis.com`) | Stores the spans and gives you the UI to search and view them. |
| **Cloud Logging** | Separate. Your `logger.info` lines and uvicorn's request lines go there via stdout, no setup needed on Cloud Run. |

**Viewing it:** Console → **Trace explorer**: https://console.cloud.google.com/traces/explorer?project=numeric-drummer-515122-g4
- The top chart plots spans by time and duration. A slow request shows up as a dot high on the chart.
- Filter by service name (`food-app-backend`) or span name (`call_llm`).
- Click a span to open the **waterfall** (the tree from section 1). Click any bar to see its attributes: model, token counts, and the `{}` placeholders that prove content is redacted.
- Spans appear about a minute after the request.

**Cost:** Cloud Trace charges per span ingested, with a monthly free allowance per billing account. A pilot sends a handful of spans per recipe, which is far below it. Check the current numbers on the Cloud Trace pricing page if usage ever grows.

## 6. Trying it locally first (optional, useful)

The exporter only needs ADC and a project, so it works from your laptop too. Your own login is project Owner, which includes the write permission. Once A4 has enabled the APIs:

1. Add `ENABLE_CLOUD_TRACE=true` and `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false` to `backend/.env`.
2. Start the backend and send one prompt from the local frontend.
3. Open the Trace explorer and find the trace.
4. Remove the flag again, so routine local runs don't fill Cloud Trace.

This takes the deploy out of the equation: if tracing works locally, any problem on Cloud Run is IAM (the service account's role), not code.

## 7. What it doesn't do (yet)

- **Each agent run is its own trace**, not nested under the HTTP request. Nothing instruments FastAPI itself. You'd need `opentelemetry-instrumentation-fastapi` (a new dependency) to get a `POST /chats/{id}/messages` root span with Firestore time visible too. Not needed for the pilot.
- **It's not the eval/analytics store.** `AgentTrace` in Firestore (`record_trace`) is still where per-recipe metadata for evals and cost tracking goes. Cloud Trace is for "why was this slow / what happened in this run", short-term.
- Metrics and logs export (`enable_cloud_metrics`, `enable_cloud_logging`) are left off. Logs already reach Cloud Logging through stdout.

## 8. Debugging checklist

| Symptom | Look at |
|---|---|
| No traces at all | Cloud Run logs: search `telemetry`, `otlp`, `PERMISSION_DENIED`. A 403 means a missing role/API (guide A4). |
| Log line "opentelemetry-exporter-otlp-proto-http is not installed" | The exporter package is missing (today it arrives via `fastapi[standard]`); add it explicitly. |
| Log line "Cannot determine GCP Project" | ADC has no project; set `GOOGLE_CLOUD_PROJECT`. |
| Warning that a TracerProvider was already set | Something else set one first; ADK leaves it alone. Check for a second setup call. |
| Prompt text visible in span attributes | `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS` isn't `false` on that revision (Cloud Run → Revisions → Variables). |
