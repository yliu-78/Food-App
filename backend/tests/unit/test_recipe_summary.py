"""RecipeSummary.from_stored (slice4-library.md, step 1).

Run from backend/:
    uv run pytest tests/unit/test_recipe_summary.py -v
"""
from datetime import UTC, datetime

from backend.app.models import AllergenCheck, Recipe, RecipeSummary, RecipeUserState, StoredRecipe

NOW = datetime(2026, 12, 17, 19, 0, tzinfo=UTC)


def test_from_stored_copies_fields_and_adds_total_minutes():
    recipe = Recipe(title="Dal", summary="Cosy.", cuisine_id="indian", servings=3,
                    prep_minutes=10, cook_minutes=25, difficulty="easy", spice_level="mild",
                    ingredients=[{"name": "lentils"}], steps=[{"text": "Simmer."}],
                    dietary_tags=["vegan"])
    stored = StoredRecipe(
        id="r9", chat_id="c1", recipe=recipe,
        allergen_check=AllergenCheck(passed=True, checked_allergens=[]),
        user_state=RecipeUserState(saved=True, saved_at=NOW, cooked=True, rating="up"),
        created_at=NOW,
    )
    s = RecipeSummary.from_stored(stored)
    assert s == RecipeSummary(
        id="r9", title="Dal", summary="Cosy.", cuisine_id="indian", total_minutes=35,
        servings=3, dietary_tags=["vegan"], saved=True, saved_at=NOW, cooked=True,
        rating="up", created_at=NOW,
    )
