"""features.item_score, compute_features, features_summary
(slice3-feedback-and-events.md, steps 4 and 7).

Run from backend/:
    uv run pytest tests/unit/test_features.py -v
"""
import math
from datetime import UTC, datetime, timedelta

import pytest

from backend.app.features import (FEATURES_VERSION, HALF_LIFE_DAYS, IGNORED, WEIGHTS,
                                  compute_features, features_summary, item_score)
from backend.app.models import Event, RecipeUserState, UserFeatures

NOW = datetime(2026, 12, 14, 18, 0, tzinfo=UTC)


def ev(item_id: str, type_: str, *, cuisine="thai", mains=("tofu",), days_ago=0.0,
       minutes=0) -> Event:
    """One event `days_ago` before NOW (+ `minutes`, to order events on one item)."""
    return Event(
        event_id=f"{item_id}-{type_}-{minutes}", uid="u1",
        ts=NOW - timedelta(days=days_ago) + timedelta(minutes=minutes),
        type=type_, item_type="recipe", item_id=item_id,
        item_features={"cuisine_id": cuisine, "main_ingredient_ids": list(mains)},
        source="llm_v1",
    )


# --- item_score ---

def test_item_score_adds_weights():
    s = RecipeUserState(saved=True, rating="up")
    assert item_score(s) == WEIGHTS["saved"] + WEIGHTS["up"]


def test_item_score_no_reaction_is_ignored():
    assert item_score(RecipeUserState()) == IGNORED


# --- compute_features ---

def test_no_events_gives_empty_features():
    f = compute_features("u1", [], NOW)
    assert f.uid == "u1" and f.version == FEATURES_VERSION and f.rebuilt_at == NOW
    assert f.cuisine_scores == {} and f.ingredient_scores == {}
    assert f.event_count == 0 and f.item_count == 0


def test_saved_recipe_scores_its_cuisine_and_ingredients():
    f = compute_features("u1", [ev("r1", "impression"), ev("r1", "save", minutes=1)], NOW)
    assert f.cuisine_scores["thai"] == pytest.approx(math.tanh(WEIGHTS["saved"]), abs=1e-3)
    assert f.ingredient_scores["tofu"] == pytest.approx(math.tanh(WEIGHTS["saved"]), abs=1e-3)
    assert f.event_count == 2 and f.item_count == 1


def test_toggled_off_thumbs_up_counts_as_ignored():
    events = [ev("r1", "thumbs_up"), ev("r1", "thumbs_up", minutes=1)]
    f = compute_features("u1", events, NOW)
    assert f.cuisine_scores["thai"] == pytest.approx(math.tanh(IGNORED), abs=1e-3)


def test_old_events_fade_by_half_life():
    f = compute_features("u1", [ev("r1", "save", days_ago=HALF_LIFE_DAYS)], NOW)
    assert f.cuisine_scores["thai"] == pytest.approx(math.tanh(WEIGHTS["saved"] / 2), abs=1e-3)


def test_thumbs_down_rejects_ingredient():
    events = [ev("r1", "thumbs_down", cuisine="mexican", mains=("coriander",))]
    f = compute_features("u1", events, NOW)
    assert f.rejected_ingredients == ["coriander"]
    assert f.cuisine_scores["mexican"] < 0


def test_scores_stay_in_range():
    events = [ev(f"r{i}", "cooked") for i in range(10)]  # many strong positives
    f = compute_features("u1", events, NOW)
    assert -1 <= f.cuisine_scores["thai"] <= 1


# --- features_summary ---

def test_summary_none_without_features():
    assert features_summary(None) is None
    assert features_summary(UserFeatures(uid="u1", version="v", rebuilt_at=NOW)) is None


def test_summary_mentions_likes_and_rejects():
    f = UserFeatures(uid="u1", version="v", rebuilt_at=NOW,
                     cuisine_scores={"thai": 0.9, "italian": 0.1},
                     ingredient_scores={"tofu": 0.5, "coriander": -0.8},
                     rejected_ingredients=["coriander"])
    s = features_summary(f)
    assert "thai" in s and "italian" not in s  # italian is below SUMMARY_MIN
    assert "tofu" in s
    assert "Rejected ingredients: coriander" in s
