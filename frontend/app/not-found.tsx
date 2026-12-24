// Shown for any URL the app doesn't have (e.g. /typo), with a 404 status.
// A Server Component (no "use client"): Next.js sends this file along with every
// page, so it stays plain HTML and a <Link>, nothing interactive.
// Explainer: docs/learning/pilot-polish.md

import Link from "next/link";

export const metadata = { title: "Page not found · Food App" };

export default function NotFound() {
  return (
    <main className="mx-auto max-w-2xl space-y-4 p-6">
      <h1 className="text-2xl font-bold">Page not found</h1>
      <p>There&apos;s nothing at this address.</p>
      <Link className="inline-block rounded bg-black px-4 py-2 text-white" href="/">
        Back to chat
      </Link>
    </main>
  );
}
