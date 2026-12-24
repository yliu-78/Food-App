"use client";
// The Saved page at /saved (Slice 4, feature 1).
//
// Flow: sign-in check → GET /recipes?saved=true ONCE → every keystroke in the
// search box and every filter tap narrows that list IN THE BROWSER (no second
// request; Firestore has no full-text search). A card opens /recipes/{id}.
// Walkthrough: docs/learning/library-pages.md

import Link from "next/link";
import { useEffect, useState } from "react";

import Chip from "@/components/Chip";
import NavBar from "@/components/NavBar";
import { errorText, listSavedRecipes, type RecipeSummary } from "@/lib/api";
import { useSignedIn } from "@/lib/useSignedIn";

// Each filter is a name + a test on one card. Python analogy: a dict of lambdas.
const FILTERS: Record<string, (r: RecipeSummary) => boolean> = {
  Cooked: (r) => r.cooked,
  "Under 30 min": (r) => r.total_minutes <= 30,
  Vegetarian: (r) => r.dietary_tags.includes("vegetarian") || r.dietary_tags.includes("vegan"),
  Liked: (r) => r.rating === "up",
};

export default function SavedPage() {
  const { user, error: authError } = useSignedIn();
  // null = still loading; [] = loaded, nothing saved.
  const [recipes, setRecipes] = useState<RecipeSummary[] | null>(null);
  const [search, setSearch] = useState("");
  const [active, setActive] = useState<string[]>([]); // names of the switched-on filters
  const [error, setError] = useState<string | null>(null);

  // Load once the user is known. `[user]` = re-run when `user` changes (null → User).
  useEffect(() => {
    if (!user) return;
    listSavedRecipes()
      .then(setRecipes)
      .catch((e) => setError(errorText(e)));
  }, [user]);

  if (authError) return <main className="p-6 text-red-600">{authError}</main>;
  if (!user) return <main className="p-6">Loading…</main>;

  // Derived on every render from state, never stored: like computing a filtered
  // DataFrame at the top of a Streamlit script instead of caching it.
  const q = search.trim().toLowerCase();
  const shown = (recipes ?? []).filter(
    (r) =>
      (q === "" || r.title.toLowerCase().includes(q) || r.summary.toLowerCase().includes(q)) &&
      active.every((name) => FILTERS[name](r)), // all active filters must match
  );

  return (
    <main className="mx-auto max-w-2xl space-y-4 p-6">
      <NavBar />
      <h1 className="text-xl font-bold">Saved recipes</h1>

      <input
        className="w-full rounded border p-2"
        placeholder="Search saved recipes"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
      />
      <div className="flex flex-wrap gap-2">
        {Object.keys(FILTERS).map((name) => (
          <Chip
            key={name}
            label={name}
            tone={active.includes(name) ? "on" : "off"}
            onClick={() => setActive((prev) => (prev.includes(name) ? prev.filter((x) => x !== name) : [...prev, name]))}
          />
        ))}
      </div>

      {error && <pre className="whitespace-pre-wrap text-red-600">{error}</pre>}
      {recipes === null && !error && <p>Loading…</p>}
      {recipes !== null && recipes.length === 0 && (
        <p className="text-neutral-500">Nothing saved yet. Tap “Save” on a recipe in a chat.</p>
      )}
      {recipes !== null && recipes.length > 0 && shown.length === 0 && (
        <p className="text-neutral-500">No saved recipe matches.</p>
      )}

      <ul className="space-y-3">
        {shown.map((r) => (
          <li key={r.id}>
            <Link href={`/recipes/${r.id}`} className="block space-y-1 rounded-lg border p-4 hover:bg-neutral-50">
              <h2 className="font-semibold">{r.title}</h2>
              <p className="text-sm text-neutral-600">{r.summary}</p>
              <p className="text-xs text-neutral-500">
                {r.total_minutes} min · serves {r.servings}
                {r.cooked && " · cooked ✓"}
                {r.rating === "up" && " · 👍"}
                {r.rating === "down" && " · 👎"}
              </p>
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}
