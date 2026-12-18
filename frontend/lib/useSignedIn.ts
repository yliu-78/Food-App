"use client";
// A custom hook: a reusable piece of component logic whose name starts with `use`.
// Python analogy: a helper function every page calls at the top, except that it
// can hold React state and effects.
//
// Every page except "/" needs a signed-in user. This waits for Firebase to say
// who is signed in (it restores the session from the browser after a reload, which
// takes a moment) and sends signed-out visitors to "/", where the sign-in button is.

import { onAuthStateChanged, type User } from "firebase/auth";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { getFirebaseAuth } from "./firebase";

export function useSignedIn(): { user: User | null; error: string | null } {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    try {
      return onAuthStateChanged(getFirebaseAuth(), (u) => {
        if (u === null) router.replace("/");
        else setUser(u);
      });
    } catch (e) {
      setError(String(e)); // e.g. .env.local missing
    }
  }, [router]);

  // `user` stays null until Firebase answers: pages show "Loading…" until then.
  return { user, error };
}
