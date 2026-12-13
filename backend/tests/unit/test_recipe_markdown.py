from backend.app.models import Ingredient, SourceLink
from backend.app.recipe_markdown import ingredient_line, recipe_to_markdown
from backend.tests.test_models import make_recipe


def test_layout():
    md = recipe_to_markdown(make_recipe(), message="Here's a quick one.")
    lines = md.splitlines()
    assert lines[0] == "Here's a quick one."
    assert "# Yoghurt-marinated chicken thighs with garlicky spinach" in lines
    assert "**Serves 2 · Prep 10 min · Cook 18 min · Easy** · Contains: milk" in lines
    assert "1. Mix the marinade." in lines
    assert "2. Grill the chicken. *(8 min)*" in lines
    assert "   > **Tip:** Don't move it for the first 4 minutes." in lines
    assert "## Make ahead" in lines


def test_empty_sections_left_out():
    md = recipe_to_markdown(make_recipe())
    assert "## Sources" not in md
    assert "## Swaps" not in md
    assert not md.startswith("\n")


def test_sources_rendered_as_links():
    r = make_recipe().model_copy(update={"sources": [SourceLink(title="BBC", url="https://bbc.co.uk/x")]})
    assert "- [BBC](https://bbc.co.uk/x)" in recipe_to_markdown(r)


def test_ingredient_lines():
    assert ingredient_line(Ingredient(name="chicken thighs", quantity=500.0, unit="g", notes="sliced")) \
        == "500 g chicken thighs (sliced)"
    assert ingredient_line(Ingredient(name="eggs", quantity=2)) == "2 eggs"
    assert ingredient_line(Ingredient(name="salt and black pepper", unit="to taste")) \
        == "salt and black pepper, to taste"
    assert ingredient_line(Ingredient(name="lemon", quantity=0.5)) == "0.5 lemon"
