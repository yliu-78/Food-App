"use client"; // error pages must run in the browser (Next.js rule)
// The last resort: shown when the ROOT layout (app/layout.tsx) itself crashes, so
// error.tsx, which lives inside that layout, can't be shown. It replaces the
// whole document, so it brings its own <html> and <body>, and the global styles
// (Tailwind) aren't loaded: hence the plain inline styles.
// Explainer: docs/learning/pilot-polish.md

export default function GlobalError({ error, retry }: { error: unknown; retry: () => void }) {
  console.error(error);
  return (
    <html lang="en">
      <body style={{ fontFamily: "system-ui, sans-serif", padding: 24 }}>
        <title>Something went wrong · Food App</title>
        <h1>Something went wrong</h1>
        <p>The app hit an unexpected problem. Trying again usually fixes it.</p>
        <button onClick={() => retry()} style={{ padding: "8px 16px" }}>
          Try again
        </button>
      </body>
    </html>
  );
}
