"use client"; // error pages must run in the browser (Next.js rule)
// Shown instead of a page when that page crashes while rendering, e.g. a bug that
// throws on unexpected data. Without this file the user gets a blank screen or
// Next.js's bare default. Python analogy: a try/except around every page, whose
// `except` branch renders this.
//
// It sits INSIDE the root layout, so the normal <html>/<body> and styles still
// apply. If the layout itself crashes, global-error.tsx is used instead.
// Explainer: docs/learning/pilot-polish.md

import Link from "next/link";
import { useEffect } from "react";

export default function Error({ error, retry }: { error: unknown; retry: () => void }) {
  // Still log it, so you can see what happened in the browser's DevTools console.
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main className="mx-auto max-w-2xl space-y-4 p-6">
      <h1 className="text-2xl font-bold">Something went wrong</h1>
      <p>This page hit an unexpected problem. Trying again usually fixes it.</p>
      <div className="flex gap-2">
        {/* retry(): Next.js renders the page again, refetching what it needs. */}
        <button className="rounded bg-black px-4 py-2 text-white" onClick={() => retry()}>
          Try again
        </button>
        <Link className="rounded border px-4 py-2" href="/">
          Back to chat
        </Link>
      </div>
    </main>
  );
}
