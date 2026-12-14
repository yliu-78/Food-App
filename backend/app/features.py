"""Derived features (HANDOFF §5 layer 3): turn the event log into per-user scores.

Deterministic, no LLM. `rebuild()` always recomputes user_features/{uid} from ALL
of the user's events, so changing the logic below (or swapping in a trained model)
only needs a re-run, never a data migration.

How the score works (heuristic_v1), per recipe the user has events for:
    1. Replay its events with RecipeUserState.apply() → what is true now
       (saved? cooked? rating?). A thumbs-up that was toggled off counts as nothing.
    2. item_score(state): add up WEIGHTS for what's true; a recipe that was shown
       but got no reaction scores IGNORED (slightly negative: "seen, not wanted").
    3. Fade it by age: × 0.5 ** (age_days / HALF_LIFE_DAYS), age = now - the item's
       last event. Last month's tastes count half as much as today's.
    4. Add the faded score to the recipe's cuisine and to each of its main
       ingredients (from the event's item_features snapshot).
Finally squash every total into [-1, 1] with math.tanh (same range as the
onboarding SoftPreferences weights), and list ingredients below REJECT_BELOW.

Tests: tests/unit/test_features.py
"""

import math
from collections import defaultdict
from datetime import UTC, datetime

from backend.app.databases.firebase import EventRepo
from backend.app.models import Event, RecipeUserState, UserFeatures

FEATURES_VERSION = "heuristic_v1"

# Points for what is true about a recipe now. Tune freely: rebuild() recomputes.
WEIGHTS = {"saved": 1.0, "cooked": 2.0, "up": 1.5, "down": -2.0}
IGNORED = -0.1  # shown (impression) but never saved, cooked or rated
HALF_LIFE_DAYS = 30.0
REJECT_BELOW = -0.5  # an ingredient whose final score is below this is "rejected"
SUMMARY_MIN = 0.3  # features_summary only mentions likes at or above this score


def item_score(state: RecipeUserState) -> float:
    """Points for one recipe's final state, before fading (Slice 3, step 4).

    Add WEIGHTS["saved"] if saved, WEIGHTS["cooked"] if cooked, and
    WEIGHTS["up"] / WEIGHTS["down"] for the rating. If the total is 0 (no reaction,
    or every reaction was undone), return IGNORED instead.

    Examples: saved + up = 2.5; cooked only = 2.0; down only = -2.0;
    RecipeUserState() = IGNORED.
    """
    raise NotImplementedError("Slice 3, step 4")


def compute_features(uid: str, events: list[Event], now: datetime) -> UserFeatures:
    """The whole layer-3 computation, pure (no Firestore) so it's easy to test (Slice 3, step 4).

    1. Group the events by `item_id` (keep only item_type == "recipe"):
       `by_item: dict[str, list[Event]] = defaultdict(list)`.
    2. For each item (sort its events by `ts`):
       - state = RecipeUserState(); then state = state.apply(e.type, e.ts) for each event
       - snapshot = the item_features of its LAST event (all events about a recipe
         carry the same snapshot; the last one is the freshest)
       - age_days = (now - last event's ts).total_seconds() / 86400
       - score = item_score(state) * 0.5 ** (age_days / HALF_LIFE_DAYS)
       - cuisine_totals[snapshot["cuisine_id"]] += score (skip if missing)
       - for i in snapshot.get("main_ingredient_ids", []): ingredient_totals[i] += score
    3. Squash: {k: round(math.tanh(v), 3) for k, v in totals.items()}.
    4. rejected_ingredients = sorted ids whose squashed score < REJECT_BELOW.
    5. Return UserFeatures(uid=uid, version=FEATURES_VERSION, rebuilt_at=now,
       event_count=len(events), item_count=len(by_item), cuisine_scores=...,
       ingredient_scores=..., rejected_ingredients=...).

    No events → a UserFeatures with empty dicts (not None).
    """
    raise NotImplementedError("Slice 3, step 4")


async def rebuild(uid: str, events: EventRepo) -> UserFeatures:
    """Recompute and store user_features/{uid} from the event log (Slice 3, step 4).

    Three lines: list the user's events (`await events.list_events(uid)`), call
    compute_features(uid, those, datetime.now(UTC)), `await events.put_features(...)`
    it, and return it. Called by events.record_action after a tap that changed
    something. Can also be run by hand from a script to recompute one user.
    """
    raise NotImplementedError("Slice 3, step 4")


def features_summary(features: UserFeatures | None, top_n: int = 3) -> str | None:
    """A few short lines for the agent's prompt, or None if there's nothing to say (step 7).

    Up to three lines, each only if it has items:
        "- Liked cuisines: thai, japanese"        top_n cuisines with score >= SUMMARY_MIN, highest first
        "- Liked ingredients: chickpeas, lime"    same for ingredient_scores
        "- Rejected ingredients: coriander"       features.rejected_ingredients
    Join them with "\\n". Return None if `features` is None or no line has items.

    build_profile_context() puts this under a "LEARNED FROM FEEDBACK" heading.
    Keep it short: every line costs tokens on every message.
    """
    raise NotImplementedError("Slice 3, step 7")
