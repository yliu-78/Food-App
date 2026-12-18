// /recipes/{id}: one full recipe, opened from a Saved card (Slice 4).
//
// The folder name `[id]` makes this a DYNAMIC route: /recipes/abc123 renders this
// page with id = "abc123" (like a FastAPI path parameter `/recipes/{id}`).
//
// Why two files: this project has `cacheComponents` on, so Next.js prerenders
// every page's static parts at build time. The id isn't known until someone
// opens a URL, so the part that reads it (RecipeView, via useParams) must sit
// inside <Suspense>: Next.js prerenders the fallback and swaps in the real view
// in the browser. Without it the build fails ("URL data outside of Suspense").
// This file has no "use client", so it's a Server Component: plain markup.

import { Suspense } from "react";

import RecipeView from "./RecipeView";

export default function RecipePage() {
  return (
    <Suspense fallback={<main className="p-6">Loading…</main>}>
      <RecipeView />
    </Suspense>
  );
}
