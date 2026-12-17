"""chat_history.latest_recipe_id + render_history (slice4-library.md, step 6).

Run from backend/:
    uv run pytest tests/unit/test_chat_history.py -v
"""
from datetime import UTC, datetime

from backend.app.chat_history import latest_recipe_id, render_history
from backend.app.models import (AllergenCheck, ChatMessage, Recipe, RecipeContent,
                                StoredRecipe, TextContent)

NOW = datetime(2026, 12, 17, 19, 0, tzinfo=UTC)


def recipe_msg(recipe_id: str, title: str) -> ChatMessage:
    recipe = Recipe(title=title, summary="Quick.", cuisine_id="thai", servings=2,
                    prep_minutes=10, cook_minutes=20, difficulty="easy",
                    spice_level="mild", ingredients=[{"name": "tofu"}],
                    steps=[{"text": "Fry the tofu."}])
    stored = StoredRecipe(id=recipe_id, chat_id="c1", recipe=recipe,
                          allergen_check=AllergenCheck(passed=True, checked_allergens=[]),
                          created_at=NOW)
    return ChatMessage(id=f"m-{recipe_id}", role="assistant", created_at=NOW,
                       content=RecipeContent(recipe=stored, message=f"Here is {title}."))


def text_msg(role: str, text: str) -> ChatMessage:
    return ChatMessage(id=text, role=role, created_at=NOW, content=TextContent(text=text))


def test_latest_recipe_id_none_without_recipes():
    assert latest_recipe_id([]) is None
    assert latest_recipe_id([text_msg("user", "hi")]) is None


def test_latest_recipe_id_picks_the_last_recipe():
    msgs = [recipe_msg("r1", "Curry"), text_msg("user", "spicier"), recipe_msg("r2", "Hot curry"),
            text_msg("user", "thanks")]
    assert latest_recipe_id(msgs) == "r2"


def test_render_history_empty():
    assert render_history([]) == ""


def test_render_history_labels_and_order():
    out = render_history([text_msg("user", "hello"), text_msg("assistant", "hi there")])
    assert out == "USER: hello\n\nASSISTANT: hi there"


def test_render_history_latest_recipe_in_full_older_as_title():
    msgs = [recipe_msg("r1", "Curry"), text_msg("user", "spicier"), recipe_msg("r2", "Hot curry")]
    out = render_history(msgs)
    assert "[earlier recipe: Curry]" in out
    assert "# Hot curry" in out            # full markdown of the latest
    assert "Fry the tofu." in out          # its steps are included
    assert "# Curry" not in out            # the older one is NOT in full
    assert out.index("Curry") < out.index("USER: spicier") < out.index("# Hot curry")


def test_render_history_keeps_only_the_last_n():
    msgs = [text_msg("user", f"msg {i}") for i in range(10)]
    out = render_history(msgs, max_messages=3)
    assert out == "USER: msg 7\n\nUSER: msg 8\n\nUSER: msg 9"
