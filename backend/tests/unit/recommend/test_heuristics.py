"""recommend/heuristics.py (slice3-feedback-and-events.md, step 6).

Run from backend/:
    uv run pytest tests/unit/recommend -v
"""
from datetime import UTC, datetime

from backend.app.models import AllergenCheck, Recipe, StoredRecipe, UserFeatures, UserProfile
from backend.app.recommend.heuristics import HeuristicRanker, PassThroughRanker, hard_filter

NOW = datetime(2026, 12, 14, tzinfo=UTC)


def cand(id_: str, cuisine="thai", mains=("tofu",), allergens=(), tags=()) -> StoredRecipe:
    recipe = Recipe(title=id_, summary="", cuisine_id=cuisine, servings=2, prep_minutes=5,
                    cook_minutes=5, difficulty="easy", spice_level="none", ingredients=[],
                    steps=[{"text": "Cook."}], main_ingredient_ids=list(mains),
                    allergens_present=list(allergens), dietary_tags=list(tags))
    return StoredRecipe(id=id_, chat_id=None, recipe=recipe, created_at=NOW,
                        allergen_check=AllergenCheck(passed=True, checked_allergens=[]))


def profile(allergens=(), diets=()) -> UserProfile:
    return UserProfile(hard={"allergens": list(allergens), "dietary_rules": list(diets)},
                       created_at=NOW, updated_at=NOW)


def ids(items):
    return [c.id for c in items]


# --- hard_filter ---

def test_hard_filter_drops_allergen_and_missing_diet():
    items = [cand("ok", tags=["vegetarian"]),
             cand("nuts", allergens=["peanuts"], tags=["vegetarian"]),
             cand("meat")]
    kept = hard_filter(items, profile(allergens=["peanuts"], diets=["vegetarian"]))
    assert ids(kept) == ["ok"]


def test_hard_filter_without_profile_keeps_all():
    items = [cand("a"), cand("b")]
    assert ids(hard_filter(items, None)) == ["a", "b"]


# --- rankers ---

def test_passthrough_keeps_order_in_a_new_list():
    items = [cand("a"), cand("b")]
    out = PassThroughRanker().rank(items, None)
    assert ids(out) == ["a", "b"] and out is not items


def test_heuristic_ranks_liked_cuisine_first():
    f = UserFeatures(uid="u1", version="v", rebuilt_at=NOW,
                     cuisine_scores={"thai": 0.8, "mexican": -0.5})
    items = [cand("mex", cuisine="mexican"), cand("thai", cuisine="thai")]
    assert ids(HeuristicRanker().rank(items, f)) == ["thai", "mex"]


def test_heuristic_penalises_rejected_ingredient():
    f = UserFeatures(uid="u1", version="v", rebuilt_at=NOW,
                     rejected_ingredients=["coriander"])
    items = [cand("cor", mains=["coriander"]), cand("plain", mains=["rice"])]
    assert ids(HeuristicRanker().rank(items, f)) == ["plain", "cor"]


def test_heuristic_without_features_keeps_order():
    items = [cand("a"), cand("b")]
    assert ids(HeuristicRanker().rank(items, None)) == ["a", "b"]
