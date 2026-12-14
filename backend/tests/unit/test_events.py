"""events.item_features + events.new_event (slice3-feedback-and-events.md, step 3).

Run from backend/:
    uv run pytest tests/unit/test_events.py -v
"""
from datetime import UTC, datetime

from backend.app.events import SOURCE_LLM, item_features, new_event
from backend.app.models import AllergenCheck, Recipe, StoredRecipe

NOW = datetime(2026, 12, 14, 18, 0, tzinfo=UTC)


def make_recipe() -> StoredRecipe:
    recipe = Recipe(
        title="Thai green curry", summary="Quick.", cuisine_id="thai", servings=2,
        prep_minutes=10, cook_minutes=20, difficulty="easy", spice_level="medium",
        ingredients=[
            {"name": "tofu", "ingredient_id": "tofu"},
            {"name": "lime", "ingredient_id": "lime"},
            {"name": "more tofu", "ingredient_id": "tofu"},  # duplicate id
            {"name": "salt"},                                 # no id
        ],
        main_ingredient_ids=["tofu"],
        steps=[{"text": "Cook."}],
        dietary_tags=["vegetarian"],
    )
    return StoredRecipe(id="r1", chat_id="c1", recipe=recipe,
                        allergen_check=AllergenCheck(passed=True, checked_allergens=[]),
                        created_at=NOW)


def test_item_features_snapshot():
    f = item_features(make_recipe().recipe)
    assert f == {
        "cuisine_id": "thai",
        "main_ingredient_ids": ["tofu"],
        "ingredient_ids": ["tofu", "lime"],
        "total_minutes": 30,
        "spice_level": "medium",
        "difficulty": "easy",
        "dietary_tags": ["vegetarian"],
    }


def test_new_event_fills_everything():
    e = new_event("u1", "impression", make_recipe(), request_id="req1",
                  position=0, context={"request_text": "curry"}, now=NOW)
    assert e.uid == "u1" and e.type == "impression"
    assert e.ts == NOW
    assert e.item_type == "recipe" and e.item_id == "r1"
    assert e.item_features["cuisine_id"] == "thai"
    assert e.request_id == "req1" and e.position == 0
    assert e.source == SOURCE_LLM
    assert e.context == {"request_text": "curry"}
    assert len(e.event_id) == 32  # uuid4().hex


def test_new_event_defaults():
    e = new_event("u1", "view", make_recipe())
    assert e.context == {} and e.position is None and e.request_id is None
    assert e.ts.tzinfo is not None  # timezone-aware UTC, like the rest of the app


def test_event_ids_are_unique():
    r = make_recipe()
    assert new_event("u1", "view", r).event_id != new_event("u1", "view", r).event_id
