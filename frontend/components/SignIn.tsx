"use client";
// The signed-out screen: "Sign in with Google", or an email + password form that
// can either sign in or create an account. Walkthrough: docs/learning/email-sign-in.md
//
// Every route works the same whichever way someone signs in: Firebase gives each
// user a uid and an ID token, and the backend only ever looks at those.

import { FirebaseError } from "firebase/app";
import {
  createUserWithEmailAndPassword,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signInWithPopup,
} from "firebase/auth";
import { useState, type FormEvent } from "react";

import { errorText } from "@/lib/api";
import { getFirebaseAuth, googleProvider } from "@/lib/firebase";

// Firebase errors carry a `code` like "auth/weak-password"; turn the common ones
// into sentences. Anything else falls back to Firebase's own message.
function signInErrorText(e: unknown): string {
  if (!(e instanceof FirebaseError)) return errorText(e);
  switch (e.code) {
    case "auth/invalid-credential":
    case "auth/wrong-password":
    case "auth/user-not-found":
      // Firebase deliberately doesn't say which of the two was wrong.
      return "That email and password don't match. Check them, or create an account.";
    case "auth/email-already-in-use":
      return "There's already an account with that email. Sign in instead (or use Google if you signed up with it).";
    case "auth/weak-password":
      return "Choose a password of at least 6 characters.";
    case "auth/invalid-email":
      return "That doesn't look like an email address.";
    case "auth/missing-password":
      return "Enter your password.";
    case "auth/too-many-requests":
      return "Too many attempts. Wait a few minutes, or reset your password.";
    case "auth/operation-not-allowed":
      return "Email sign-in isn't switched on yet (Firebase console → Authentication → Sign-in method).";
    case "auth/popup-closed-by-user":
    case "auth/cancelled-popup-request":
      return ""; // they closed the Google window themselves: nothing to report
    default:
      return e.message;
  }
}

export default function SignIn({ initialError }: { initialError?: string | null }) {
  // "signin" or "create": the same two boxes, a different Firebase call.
  const [mode, setMode] = useState<"signin" | "create">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(initialError ?? null);
  const [notice, setNotice] = useState<string | null>(null);

  // Runs one Firebase call with the shared busy / error handling. On success there's
  // nothing to do here: onAuthStateChanged in app/page.tsx sees the new user and
  // takes over (GET /me, then chat or onboarding).
  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await action();
    } catch (e) {
      setError(signInErrorText(e) || null);
    } finally {
      setBusy(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    // A <form> submit would reload the page by default (old-school HTML); stop that.
    e.preventDefault();
    const auth = getFirebaseAuth();
    run(() =>
      mode === "create"
        ? createUserWithEmailAndPassword(auth, email.trim(), password)
        : signInWithEmailAndPassword(auth, email.trim(), password),
    );
  }

  function handleForgotPassword() {
    if (email.trim() === "") {
      setError("Type your email above first, then press “Forgot password?” again.");
      return;
    }
    run(async () => {
      await sendPasswordResetEmail(getFirebaseAuth(), email.trim());
      // Same message whether or not the account exists (Firebase doesn't tell us).
      setNotice(`If there's an account for ${email.trim()}, a reset link is on its way. Check your spam folder too.`);
    });
  }

  const input = "w-full rounded border p-2";

  return (
    <main className="mx-auto max-w-sm space-y-6 p-6">
      <h1 className="text-2xl font-bold">Food App</h1>

      <button
        className="w-full rounded bg-black px-4 py-2 text-white disabled:opacity-50"
        disabled={busy}
        onClick={() => run(() => signInWithPopup(getFirebaseAuth(), googleProvider))}
      >
        Sign in with Google
      </button>

      <div className="flex items-center gap-3 text-sm text-neutral-500">
        <hr className="flex-1" /> or with email <hr className="flex-1" />
      </div>

      <form className="space-y-3" onSubmit={handleSubmit}>
        {/* type/autoComplete let phones offer the right keyboard and saved passwords. */}
        <input
          className={input}
          type="email"
          autoComplete="email"
          placeholder="Email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <input
          className={input}
          type="password"
          autoComplete={mode === "create" ? "new-password" : "current-password"}
          placeholder={mode === "create" ? "Choose a password (6+ characters)" : "Password"}
          required
          minLength={mode === "create" ? 6 : undefined}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <button className="w-full rounded border px-4 py-2 disabled:opacity-50" type="submit" disabled={busy}>
          {busy ? "Working…" : mode === "create" ? "Create account" : "Sign in"}
        </button>
      </form>

      <div className="flex justify-between text-sm">
        <button
          className="underline"
          disabled={busy}
          onClick={() => {
            setMode(mode === "create" ? "signin" : "create");
            setError(null);
            setNotice(null);
          }}
        >
          {mode === "create" ? "I already have an account" : "Create an account"}
        </button>
        {mode === "signin" && (
          <button className="underline" disabled={busy} onClick={handleForgotPassword}>
            Forgot password?
          </button>
        )}
      </div>

      {error && <p className="whitespace-pre-wrap text-red-600">{error}</p>}
      {notice && <p className="text-green-700">{notice}</p>}
    </main>
  );
}
