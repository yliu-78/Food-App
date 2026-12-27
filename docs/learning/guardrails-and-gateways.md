# Guardrails and AI gateways

How guardrails work in general, and what an "agent gateway" actually is. This app's plan: [guides/guardrails.md](../guides/guardrails.md).

## What a guardrail is for (in this app)
Three different problems, which content filters alone don't solve:

| Problem | Example | Right response |
|---|---|---|
| Off-topic | Sex questions, homework | Polite fixed redirect |
| Crisis | Suicide, self-harm | Don't just block it: a fixed, checked reply with crisis contacts |
| Food-specific harm | "500 calories a day", purging | A supportive reply pointing to Beat. Generic filters don't know this is harmful *here* |

## Two separate questions
**1. Who decides? (the judge)**

| Judge | How it works | Trade-off |
|---|---|---|
| Rules | Regex, keyword lists, schema checks (like the allergen checker) | Deterministic and free; easy to get around with rephrasing |
| Small classifier | A model trained only to label text (ShieldGemma, Llama Guard, Model Armor's filters) | Fast and cheap; fixed categories |
| LLM as judge | A general LLM with a rubric and structured output | Your own categories; costs a call; can be wrong |

Real systems stack them: cheap rules → classifier → LLM judge only for unclear cases.

**2. Where does the check sit? (what makes it *enforced*)**

| Placement | Analogy | Enforced? |
|---|---|---|
| In the prompt | Asking the model nicely | No: the model can be talked out of it |
| In app code (`Main`, an ADK callback) | A LangGraph node every path passes through; a FastAPI dependency | Yes, if every code path calls it |
| Outside the app (gateway) | A proxy everything must go through | Yes, even if the app has a bug |

## How a gateway is built
A **reverse proxy**: a separate service between your app and the LLM. The app sends its model request to the gateway's URL instead of the provider's. For each request the gateway:
1. checks identity (API key / service-account token);
2. runs input policies (judges, prompt-injection detection, removing personal data);
3. applies limits (rate limits, token budgets, allowed models);
4. forwards the request to the provider;
5. runs output policies on the answer;
6. logs everything centrally (cost, latency, what was blocked);
7. returns the answer or a refusal.

Inside, it's ordinary backend code: picture a FastAPI app with one route that runs a list of policy functions, calls the provider with `httpx`, runs the output policies and returns.

**IAM is what enforces it.** On GCP: remove Vertex AI User from the app's service account and grant it only to the gateway's. Now the app *can't* call Gemini directly. Without that step, a gateway is only a convention.

**Agent gateways** do the same for **tool calls**: "may this agent, for this user, call this tool with these arguments?", plus a log of each call. That's the Agent Platform Gateway in HANDOFF §11. This app does a small version in code already: `uid` comes from the token, never from the model.

**Products:** Google: Model Armor (an API, or plugged in front of Vertex), Apigee as an AI gateway, Agent Platform Gateway. Others: LiteLLM Proxy (open source, good for reading how one is built), Kong AI Gateway, Cloudflare AI Gateway, Portkey.

## Things that catch people out
- **Fail-closed vs fail-open:** if the judge is down, block (safe, but users get errors) or let through (smooth, but unprotected)? Enforced guardrails usually block.
- **Enforced ≠ accurate.** The *placement* is guaranteed; an LLM judge's *decision* isn't. Measure how often it blocks good messages and misses bad ones with evals, including near-misses ("low-calorie lunch" must pass).
- **The judge's own filters.** A judge has to read harmful text to label it; if its own safety filter blocks the input, the judge fails. Turn its filters off: its output is only a label.
- **Streaming:** checking output means buffering the reply (slower first token) or checking in chunks and cutting the stream mid-way. Structured replies validated whole before sending (like the allergen check) avoid this.
- **Latency:** each judge is another call. Gateways run cheap checks first, or run the judge in parallel with the main call and cancel it if the judge blocks.

**When a gateway pays off:** several apps or teams sharing one policy, or needing the guarantee to hold even when someone writes a buggy endpoint. For one app, the in-code check teaches 90% of it.
