"""Settings used in more than one place. Imports nothing from the app, so any file can
import it (deps.py can't import main.py: that would be circular)."""

import os

DAILY_LIMIT = int(os.environ.get("DAILY_LIMIT", "30"))  # messages per user per UTC day

# USD per 1M tokens: (input, output). Global endpoint, checked 2026-12-20:
# https://cloud.google.com/vertex-ai/generative-ai/pricing
PRICES = {"gemini-3.5-flash": (1.50, 9.00)}


def cost_usd(model: str, input_tokens: int, output_tokens: int, thinking_tokens: int) -> float | None:
    """What one agent run cost, in US dollars (Slice 5, step 3b).

    Goal: compare requests with each other and spot expensive ones. It's a minimum:
    the search sub-agent's tokens and the search fee aren't included.
    Called by: Main.build_trace, once per run.

    In:  model            the model name, looked up in PRICES
         input_tokens     everything sent to the model
         output_tokens    the reply
         thinking_tokens  the model's reasoning, billed at the OUTPUT price
    Out: the cost as a float, or None if the model isn't in PRICES. None and not 0:
         "we don't know" must not look like "free".

    What to do: tokens times price for input, plus the same for output and thinking
    together. The prices are per million tokens, so divide by 1_000_000.
    Example: 10,000 in, 2,000 out and 1,000 thinking = 0.015 + 0.027 = 0.042.
    """
    price = PRICES.get(model)
    if price is None:
        return None
    input_price, output_price = price
    return (input_tokens * input_price + (output_tokens + thinking_tokens) * output_price) / 1_000_000
