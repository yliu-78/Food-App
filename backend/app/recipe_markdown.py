"""Render a Recipe as one markdown document, in code (the LLM never writes this).

Used now by scratch/try_main.py, so you read a recipe the way a user would. Later:
the /profile/export download, "copy recipe" / share, and eval reports. The frontend
card is built from the structured fields instead (HANDOFF §8).
"""

from backend.app.models.recipe import Ingredient, Recipe


def _qty(q: float) -> str:
    return f"{q:g}"  # 500.0 -> "500", 0.5 -> "0.5"


def ingredient_line(i: Ingredient) -> str:
    """"500 g chicken thighs (sliced)", "2 eggs", "salt, to taste"."""
    if i.quantity is not None:
        line = " ".join(p for p in (_qty(i.quantity), i.unit, i.name) if p)
    elif i.unit:
        line = f"{i.name}, {i.unit}"  # no amount: the unit is "to taste", "a pinch"...
    else:
        line = i.name
    return f"{line} ({i.notes})" if i.notes else line


def recipe_to_markdown(recipe: Recipe, message: str | None = None) -> str:
    out: list[str] = []
    if message:
        out += [message, ""]

    out += [f"# {recipe.title}", recipe.summary, ""]

    facts = (f"Serves {recipe.servings} · Prep {recipe.prep_minutes} min · "
             f"Cook {recipe.cook_minutes} min · {recipe.difficulty.capitalize()}")
    meta = f"**{facts}**"
    if recipe.allergens_present:
        meta += " · Contains: " + ", ".join(a.replace("_", " ") for a in recipe.allergens_present)
    out += [meta, ""]

    out += ["## Ingredients", *(f"- {ingredient_line(i)}" for i in recipe.ingredients), ""]

    if recipe.equipment:
        out += ["## Equipment", ", ".join(recipe.equipment), ""]

    out.append("## Method")
    for n, step in enumerate(recipe.steps, start=1):
        timer = f" *({step.timer_minutes} min)*" if step.timer_minutes else ""
        out.append(f"{n}. {step.text}{timer}")
        if step.tip:
            out.append(f"   > **Tip:** {step.tip}")  # indented: stays inside the list item
    out.append("")

    for note in recipe.notes:
        out += [f"## {note.title}", note.body, ""]

    if recipe.substitutions:
        out += ["## Swaps", *(f"- {s}" for s in recipe.substitutions), ""]

    if recipe.sources:
        out += ["## Sources", *(f"- [{s.title}]({s.url})" for s in recipe.sources), ""]

    return "\n".join(out).rstrip() + "\n"
