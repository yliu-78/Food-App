"use client";
// ^ This page runs in the BROWSER (it needs clicks, typing and sign-in). Without
// that line, Next.js would treat it as a Server Component: rendered once to HTML on
// the server, with no interactivity.
//
// The walking-skeleton page (HANDOFF §11, Step 2): sign in with Google, type a
// prompt, see the raw events the backend streams back. Deliberately unstyled.
// Walkthrough: docs/learning/frontend-skeleton.md

import { onAuthStateChanged, signInWithPopup, signOut, type User } from "firebase/auth";
import { useEffect, useState } from "react";

import { createChat, sendMessage, type StreamEvent } from "@/lib/api";
import { getFirebaseAuth, googleProvider } from "@/lib/firebase";

// A React component is a function that returns what to show (JSX: HTML-like
// syntax inside TypeScript). React calls it again whenever its state changes,
// and updates the screen to match. Like a Streamlit script rerunning, but only
// this function, and state survives between runs via useState.
export default function Home() {
  // useState: a value that survives re-renders. Calling the setter stores the new
  // value AND asks React to re-run this function. Like st.session_state + st.rerun().
  const [user, setUser] = useState<User | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [text, setText] = useState("quick vegetarian dinner for 2 under 30 minutes");
  const [chatId, setChatId] = useState<string | null>(null);
  const [events, setEvents] = useState<StreamEvent[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // useEffect: run code AFTER the component first appears (empty [] = only once).
  // Here: subscribe to sign-in changes. Firebase remembers the user across page
  // reloads and calls us back with them (or null). The returned function
  // unsubscribes when the component goes away.
  useEffect(() => {
    try {
      return onAuthStateChanged(getFirebaseAuth(), (u) => {
        setUser(u);
        setAuthReady(true);
      });
    } catch (e) {
      // e.g. .env.local missing: show the message instead of crashing the page
      setError(String(e));
      setAuthReady(true);
    }
  }, []);

  async function handleSend() {
    setBusy(true);
    setError(null);
    try {
      // First send creates the chat; later sends reuse it (same session).
      let id = chatId;
      if (id === null) {
        id = (await createChat()).id;
        setChatId(id);
      }
      // Append each event to the list as it streams in. The `(prev) => ...` form
      // reads the latest list, not the one from when handleSend started.
      await sendMessage(id, text, (event) => setEvents((prev) => [...prev, event]));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  // ---- What to show. Re-evaluated on every state change. ----

  if (!authReady) return <main className="p-6">Loading…</main>;

  if (user === null) {
    return (
      <main className="p-6 space-y-4">
        <h1 className="text-2xl font-bold">Food App</h1>
        <button
          className="rounded bg-black px-4 py-2 text-white"
          onClick={() => signInWithPopup(getFirebaseAuth(), googleProvider).catch((e) => setError(String(e)))}
        >
          Sign in with Google
        </button>
        {error && <pre className="whitespace-pre-wrap text-red-600">{error}</pre>}
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-2xl p-6 space-y-4">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Food App</h1>
        <div className="text-sm">
          {user.email}{" "}
          <button className="underline" onClick={() => signOut(getFirebaseAuth())}>
            Sign out
          </button>
        </div>
      </header>

      <p className="text-sm text-neutral-500">Chat: {chatId ?? "(created on first send)"}</p>

      <textarea
        className="w-full rounded border p-2"
        rows={3}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <div className="flex gap-2">
        <button
          className="rounded bg-black px-4 py-2 text-white disabled:opacity-50"
          disabled={busy || text.trim() === ""}
          onClick={handleSend}
        >
          {busy ? "Waiting for the agent… (~30 s)" : "Send"}
        </button>
        <button
          className="rounded border px-4 py-2"
          disabled={busy}
          onClick={() => {
            setChatId(null);
            setEvents([]);
          }}
        >
          New chat
        </button>
      </div>

      {error && <pre className="whitespace-pre-wrap text-red-600">{error}</pre>}

      {/* One box per streamed event, raw JSON. .map() turns the array into elements;
          React needs a unique `key` on each to track them between re-renders. */}
      {events.map((event, i) => (
        <pre key={i} className="overflow-x-auto rounded bg-neutral-100 p-3 text-xs">
          {JSON.stringify(event, null, 2)}
        </pre>
      ))}
    </main>
  );
}
