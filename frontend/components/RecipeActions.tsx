"use client";
// The buttons under a recipe card: Save, "I cooked it", 👍, 👎 (Slice 3).
// Walkthrough: docs/learning/recipe-buttons.md
//
// The SERVER owns the button state. A tap sends a request, the backend writes an
// event and returns the new RecipeUserState, and we redraw from that. We never
// flip a button locally and hope (no "optimistic update"), so the screen can't
// disagree with Firestore.

import { useState } from "react";

import { errorText, sendFeedback, setSaved, type RecipeUserState } from "@/lib/api";

type Props = { recipeId: string; initialState: RecipeUserState };

export default function RecipeActions({ recipeId, initialState }: Props) {
  // useState(initialState) uses the prop ONLY on the first render. After that this
  // component keeps its own copy, updated from each server reply.
  const [state, setState] = useState(initialState);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // One helper for all four buttons: run the request, then store what came back.
  // `request` is a function returning a Promise (like passing an async callable).
  async function tap(request: () => Promise<RecipeUserState>) {
    setBusy(true);
    setError(null);
    try {
      setState(await request());
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  // `on` = lit up. Template string picks the classes: filled when on, outline when off.
  const button = (on: boolean) =>
    `rounded-full border px-3 py-1 text-sm disabled:opacity-50 ${on ? "border-black bg-black text-white" : ""}`;

  return (
    <div className="space-y-1">
      <div className="flex flex-wrap gap-2">
        <button
          className={button(state.saved)}
          disabled={busy}
          aria-pressed={state.saved}
          onClick={() => tap(() => setSaved(recipeId, !state.saved))}
        >
          {state.saved ? "Saved" : "Save"}
        </button>
        <button
          className={button(state.cooked)}
          disabled={busy}
          aria-pressed={state.cooked}
          onClick={() => tap(() => sendFeedback(recipeId, "cooked"))}
        >
          {state.cooked ? "Cooked ✓" : "I cooked it"}
        </button>
        <button
          className={button(state.rating === "up")}
          disabled={busy}
          aria-pressed={state.rating === "up"}
          aria-label="Thumbs up"
          onClick={() => tap(() => sendFeedback(recipeId, "thumbs_up"))}
        >
          👍
        </button>
        <button
          className={button(state.rating === "down")}
          disabled={busy}
          aria-pressed={state.rating === "down"}
          aria-label="Thumbs down"
          onClick={() => tap(() => sendFeedback(recipeId, "thumbs_down"))}
        >
          👎
        </button>
      </div>
      {error && <p className="text-sm text-red-600">{error}</p>}
    </div>
  );
}
