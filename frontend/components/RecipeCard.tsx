// One recipe, built from the structured fields. A component is a function: it
// takes "props" (its arguments) and returns what to show.
import type { Ingredient, Recipe, RecipeUserState } from "@/lib/api";
import Markdown from "./Markdown";
import RecipeActions from "./RecipeActions";

// Same wording rules as ingredient_line() in backend/app/recipe_markdown.py.
function ingredientLine(i: Ingredient): string {
  let line = i.name;
  if (i.quantity !== null) line = [i.quantity, i.unit, i.name].filter(Boolean).join(" ");
  else if (i.unit) line = `${i.name}, ${i.unit}`;
  return i.notes ? `${line} (${i.notes})` : line;
}

// `recipeId` + `userState` come from the StoredRecipe around the recipe (the
// buttons need the Firestore id, which the Recipe itself doesn't carry).
type Props = { recipe: Recipe; recipeId: string; userState: RecipeUserState };

export default function RecipeCard({ recipe, recipeId, userState }: Props) {
  return (
    <article className="space-y-3 rounded-lg border p-4">
      <h2 className="text-xl font-bold">{recipe.title}</h2>
      <p>{recipe.summary}</p>
      <p className="text-sm text-neutral-500">
        Serves {recipe.servings} · Prep {recipe.prep_minutes} min · Cook {recipe.cook_minutes} min ·{" "}
        {recipe.difficulty}
      </p>
      {recipe.allergens_present.length > 0 && (
        <p className="text-sm font-medium text-amber-700">
          Contains: {recipe.allergens_present.join(", ").replaceAll("_", " ")}
        </p>
      )}

      <h3 className="font-semibold">Ingredients</h3>
      <ul className="list-disc pl-5">
        {recipe.ingredients.map((ingredient, i) => (
          <li key={i}>{ingredientLine(ingredient)}</li>
        ))}
      </ul>

      {recipe.equipment.length > 0 && (
        <p className="text-sm">
          <span className="font-semibold">Equipment:</span> {recipe.equipment.join(", ")}
        </p>
      )}

      <h3 className="font-semibold">Method</h3>
      <ol className="list-decimal space-y-2 pl-5">
        {recipe.steps.map((step, i) => (
          <li key={i}>
            <Markdown>{step.text}</Markdown>
            {step.timer_minutes ? <span className="text-sm text-neutral-500">⏱ {step.timer_minutes} min</span> : null}
            {step.tip && <p className="text-sm text-neutral-600">Tip: {step.tip}</p>}
          </li>
        ))}
      </ol>

      {recipe.notes.map((note, i) => (
        <section key={i}>
          <h3 className="font-semibold">{note.title}</h3>
          <Markdown>{note.body}</Markdown>
        </section>
      ))}

      {recipe.substitutions.length > 0 && (
        <section>
          <h3 className="font-semibold">Swaps</h3>
          <ul className="list-disc pl-5">
            {recipe.substitutions.map((swap, i) => (
              <li key={i}>{swap}</li>
            ))}
          </ul>
        </section>
      )}

      <RecipeActions recipeId={recipeId} initialState={userState} />
    </article>
  );
}
