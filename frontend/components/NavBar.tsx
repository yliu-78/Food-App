"use client";
// The header on every signed-in page: app name, Chat / Saved / Profile links, and
// Sign out. Stands in for the mockups' sidebar until the app shell is built.
//
// "Saved 12" and "Recipes left today 27 / 30" both come from GET /me (saved_count,
// usage). NavBar fetches it itself when it appears, so pages don't have to pass
// anything in. It's only rendered once the user is signed in, so the request has
// a token.
//
// The chat page passes `remaining` too: it hears the new number from each reply's
// `done` event, so the counter drops straight away without another GET /me.

import { signOut } from "firebase/auth";
import Link from "next/link";
import { useEffect, useState } from "react";

import { getMe } from "@/lib/api";
import { getFirebaseAuth } from "@/lib/firebase";

export default function NavBar({ disabled = false, remaining }: { disabled?: boolean; remaining?: number | null }) {
  const [savedCount, setSavedCount] = useState<number | null>(null);
  const [usage, setUsage] = useState<{ left: number; limit: number } | null>(null);

  useEffect(() => {
    getMe()
      .then((me) => {
        setSavedCount(me.saved_count);
        setUsage({ left: Math.max(me.usage.limit - me.usage.used, 0), limit: me.usage.limit });
      })
      .catch(() => setSavedCount(null)); // the badges are optional; the page shows real errors
  }, []);

  // A number from the page wins over the one fetched when NavBar appeared.
  // `??` means "use the right side only if the left is null or undefined".
  const left = remaining ?? usage?.left;

  return (
    <header className="flex flex-wrap items-center justify-between gap-2">
      <Link href="/" className="text-2xl font-bold">
        Food App
      </Link>
      <nav className="flex gap-3 text-sm">
        <Link className="underline" href="/">
          Chat
        </Link>
        <Link className="underline" href="/saved">
          Saved{savedCount !== null && ` (${savedCount})`}
        </Link>
        <Link className="underline" href="/profile">
          Profile
        </Link>
        <button
          className="underline disabled:opacity-50"
          disabled={disabled}
          onClick={() => signOut(getFirebaseAuth())}
        >
          Sign out
        </button>
      </nav>
      {usage !== null && left !== undefined && (
        <p className={`w-full text-xs ${left === 0 ? "text-red-600" : "text-neutral-500"}`}>
          Recipes left today: {left} / {usage.limit}
        </p>
      )}
    </header>
  );
}
