"use client";
// The header on every signed-in page: app name, Chat / Saved / Profile links, and
// Sign out. Stands in for the mockups' sidebar until the app shell is built.
//
// "Saved 12": the badge number comes from GET /me (saved_count). NavBar fetches
// it itself when it appears, so pages don't have to pass it in. It's only
// rendered once the user is signed in, so the request has a token.

import { signOut } from "firebase/auth";
import Link from "next/link";
import { useEffect, useState } from "react";

import { getMe } from "@/lib/api";
import { getFirebaseAuth } from "@/lib/firebase";

export default function NavBar({ disabled = false }: { disabled?: boolean }) {
  const [savedCount, setSavedCount] = useState<number | null>(null);

  useEffect(() => {
    getMe()
      .then((me) => setSavedCount(me.saved_count))
      .catch(() => setSavedCount(null)); // the badge is optional; the page shows real errors
  }, []);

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
    </header>
  );
}
