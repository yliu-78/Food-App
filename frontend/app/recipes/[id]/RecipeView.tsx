"use client";
// The browser half of /recipes/{id}: read the id from the URL, GET /recipes/{id},
// show the same RecipeCard as in chat (with its Save / cooked / 👍 buttons).

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import NavBar from "@/components/NavBar";
import RecipeCard from "@/components/RecipeCard";
import { errorText, getRecipe, type StoredRecipe } from "@/lib/api";
import { useSignedIn } from "@/lib/useSignedIn";

export default function RecipeView() {
  // { id: "abc123" } for /recipes/abc123.
  const { id } = useParams<{ id: string }>();
  const { user, error: authError } = useSignedIn();
  const [stored, setStored] = useState<StoredRecipe | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    getRecipe(id)
      .then(setStored)
      .catch((e) => setError(errorText(e))); // e.g. not_found for a wrong or someone else's id
  }, [user, id]);

  if (authError) return <main className="p-6 text-red-600">{authError}</main>;
  if (!user) return <main className="p-6">Loading…</main>;

  return (
    <main className="mx-auto max-w-2xl space-y-4 p-6">
      <NavBar />
      <Link href="/saved" className="text-sm underline">
        ← Saved
      </Link>
      {error && <pre className="whitespace-pre-wrap text-red-600">{error}</pre>}
      {!stored && !error && <p>Loading…</p>}
      {stored && (
        <>
          {stored.parent_recipe_id && (
            <p className="text-sm text-neutral-500">
              A tweaked version of{" "}
              <Link className="underline" href={`/recipes/${stored.parent_recipe_id}`}>
                an earlier recipe
              </Link>
              .
            </p>
          )}
          <RecipeCard recipe={stored.recipe} recipeId={stored.id} userState={stored.user_state} />
        </>
      )}
    </main>
  );
}
