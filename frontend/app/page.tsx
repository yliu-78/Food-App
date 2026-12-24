"use client";
// ^ This page runs in the BROWSER (it needs clicks, typing and sign-in). Without
// that line, Next.js would treat it as a Server Component: rendered once to HTML on
// the server, with no interactivity.
//
// The chat page: sign in with Google, send a message, watch the agent think, then
// read the reply as a text bubble or a recipe card. Deliberately plain.
// Walkthrough: docs/learning/frontend-skeleton.md

import { onAuthStateChanged, signInWithPopup, type User } from "firebase/auth";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import Markdown from "@/components/Markdown";
import NavBar from "@/components/NavBar";
import RecipeCard from "@/components/RecipeCard";
import {
  ApiError,
  clearChat,
  createChat,
  errorText,
  getMe,
  MAX_MESSAGE_LENGTH,
  sendMessage,
  type ChatMessage,
  type Stage,
  type StreamEvent,
} from "@/lib/api";
import { getFirebaseAuth, googleProvider } from "@/lib/firebase";

const STAGE_LABELS: Record<Stage, string> = {
  researching: "Searching the web…",
  writing: "Writing your recipe…",
  checking_allergens: "Checking allergens…",
  saving: "Saving…",
};

// The model's thought summary. <details> is a built-in HTML collapsible box.
function Thinking({ label, text, open }: { label: string; text: string; open?: boolean }) {
  return (
    <details open={open} className="rounded bg-neutral-100 p-3 text-sm text-neutral-600">
      <summary className="cursor-pointer font-medium">{label}</summary>
      {/* flex-col-reverse keeps the box scrolled to the newest text */}
      <div className="flex max-h-48 flex-col-reverse overflow-y-auto">
        <div>
          <Markdown>{text}</Markdown>
        </div>
      </div>
    </details>
  );
}

// A React component is a function that returns what to show (JSX: HTML-like
// syntax inside TypeScript). React calls it again whenever its state changes,
// and updates the screen to match. Like a Streamlit script rerunning, but only
// this function, and state survives between runs via useState.
export default function Home() {
  // useState: a value that survives re-renders. Calling the setter stores the new
  // value AND asks React to re-run this function. Like st.session_state + st.rerun().
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [authReady, setAuthReady] = useState(false);
  // True once GET /me confirmed this user has a profile (else: off to onboarding).
  const [hasProfile, setHasProfile] = useState(false);
  const [text, setText] = useState("quick vegetarian dinner for 2 under 30 minutes");
  const [chatId, setChatId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  // What the agent is doing right now, and what it has thought so far.
  const [stage, setStage] = useState<Stage | null>(null);
  const [thinking, setThinking] = useState("");
  // Finished thinking, kept per assistant message id (in the browser only).
  const [thoughts, setThoughts] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Daily limit (Slice 5): messages left today, and when the count resets (ISO
  // string). Set from GET /me, then lowered by each reply's `done` event.
  const [remaining, setRemaining] = useState<number | null>(null);
  const [resetsAt, setResetsAt] = useState<string | null>(null);

  // useEffect: run code AFTER the component first appears (empty [] = only once).
  // Here: subscribe to sign-in changes. Firebase remembers the user across page
  // reloads and calls us back with them (or null). The returned function
  // unsubscribes when the component goes away.
  useEffect(() => {
    try {
      return onAuthStateChanged(getFirebaseAuth(), (u) => {
        setUser(u);
        setAuthReady(true);
        // Signed out: don't leave this user's chat on screen for the next one.
        if (u === null) {
          startNewChat();
          setHasProfile(false);
          return;
        }
        // Signed in: GET /me decides where they belong. No profile yet → the
        // onboarding form (it sends them back here when they press Finish).
        getMe()
          .then((me) => {
            if (me.profile === null) router.replace("/onboarding");
            else setHasProfile(true);
            setRemaining(Math.max(me.usage.limit - me.usage.used, 0));
            setResetsAt(me.usage.resets_at);
          })
          .catch((e) => setError(errorText(e)));
      });
    } catch (e) {
      // e.g. .env.local missing: show the message instead of crashing the page
      setError(errorText(e));
      setAuthReady(true);
    }
  }, [router]);

  function startNewChat() {
    setChatId(null);
    setMessages([]);
    setThoughts({});
    setError(null);
  }

  // "Clear session" (Slice 4, feature 3): POST /chats/{id}/clear, then empty the
  // screen. The chat itself stays (same id), so the next Send continues in it,
  // now with no history. Saved recipes from it stay on the Saved page.
  async function handleClearSession() {
    if (chatId === null) return;
    if (!confirm("Clear this session? Its messages and unsaved recipes are deleted. Saved recipes stay on the Saved page.")) return;
    setBusy(true);
    setError(null);
    try {
      await clearChat(chatId);
      setMessages([]);
      setThoughts({});
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleSend() {
    setBusy(true);
    setError(null);
    setStage(null);
    setThinking("");
    // A plain variable as well as state: state read inside this function would be
    // the value from when Send was clicked, not the latest.
    let thought = "";

    function handleEvent(event: StreamEvent) {
      if (event.type === "status") setStage(event.stage);
      else if (event.type === "thinking") {
        thought += event.text;
        setThinking(thought);
      } else if (event.type === "message") {
        const message = event.message;
        // The `(prev) => ...` form reads the latest list.
        setMessages((prev) => [...prev, message]);
        if (message.role === "user") setText("");
        else setThoughts((prev) => ({ ...prev, [message.id]: thought }));
      } else if (event.type === "done") setRemaining(event.usage_remaining);
      else if (event.type === "error") setError(event.message);
    }

    try {
      // First send creates the chat; later sends reuse it (same session).
      let id = chatId;
      if (id === null) {
        id = (await createChat()).id;
        setChatId(id);
      }
      await sendMessage(id, text, handleEvent);
    } catch (e) {
      // 429: the limit was reached (e.g. in another tab). The message says when it resets.
      if (e instanceof ApiError && e.status === 429) setRemaining(0);
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  // ---- What to show. Re-evaluated on every state change. ----

  const limitReached = remaining === 0;

  if (!authReady) return <main className="p-6">Loading…</main>;

  if (user === null) {
    return (
      <main className="p-6 space-y-4">
        <h1 className="text-2xl font-bold">Food App</h1>
        <button
          className="rounded bg-black px-4 py-2 text-white"
          onClick={() => signInWithPopup(getFirebaseAuth(), googleProvider).catch((e) => setError(errorText(e)))}
        >
          Sign in with Google
        </button>
        {error && <pre className="whitespace-pre-wrap text-red-600">{error}</pre>}
      </main>
    );
  }

  // Signed in, but GET /me hasn't answered yet (or failed: show why).
  if (!hasProfile) {
    return (
      <main className="p-6">{error ? <pre className="whitespace-pre-wrap text-red-600">{error}</pre> : "Loading…"}</main>
    );
  }

  return (
    <main className="mx-auto max-w-2xl p-6 space-y-4">
      {/* Chat / Saved / Profile links + Sign out (components/NavBar.tsx). */}
      <NavBar disabled={busy} remaining={remaining} />

      {messages.map((message) => {
        const content = message.content;
        if (message.role === "user") {
          return (
            <p key={message.id} className="ml-auto w-fit whitespace-pre-wrap rounded-lg bg-black px-4 py-2 text-white">
              {content.kind === "text" ? content.text : ""}
            </p>
          );
        }
        return (
          <div key={message.id} className="space-y-2">
            {thoughts[message.id] && <Thinking label="Show thinking" text={thoughts[message.id]} />}
            {content.kind === "text" ? (
              <Markdown>{content.text}</Markdown>
            ) : (
              <>
                <Markdown>{content.message}</Markdown>
                <RecipeCard
                  recipe={content.recipe.recipe}
                  recipeId={content.recipe.id}
                  userState={content.recipe.user_state}
                />
                {/* Tweak chips: clicking one fills the box; press Send to apply it. */}
                <div className="flex flex-wrap gap-2">
                  {content.recipe.recipe.suggested_tweaks.map((tweak) => (
                    <button key={tweak} className="rounded-full border px-3 py-1 text-sm" onClick={() => setText(tweak)}>
                      {tweak}
                    </button>
                  ))}
                </div>
              </>
            )}
          </div>
        );
      })}

      {busy && <Thinking open label={stage ? STAGE_LABELS[stage] : "Thinking…"} text={thinking} />}
      {error && <pre className="whitespace-pre-wrap text-red-600">{error}</pre>}

      {/* At 0 left: say so here, before they type, instead of waiting for a 429. */}
      {limitReached && !error && (
        <p className="text-red-600">
          You&apos;ve used all of today&apos;s recipes.
          {resetsAt && ` More from ${new Date(resetsAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}.`}
        </p>
      )}

      {/* maxLength stops typing (and pasting) at the backend's limit, so the request
          can't fail with a 422 that would still use up one of today's messages. */}
      <textarea
        className="w-full rounded border p-2"
        rows={3}
        placeholder="What do you want to cook?"
        maxLength={MAX_MESSAGE_LENGTH}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      {text.length > MAX_MESSAGE_LENGTH - 100 && (
        <p className="text-right text-xs text-neutral-500">
          {text.length} / {MAX_MESSAGE_LENGTH}
        </p>
      )}
      <div className="flex gap-2">
        <button
          className="rounded bg-black px-4 py-2 text-white disabled:opacity-50"
          disabled={busy || limitReached || text.trim() === ""}
          onClick={handleSend}
        >
          {busy ? "Working…" : "Send"}
        </button>
        <button
          className="rounded border px-4 py-2 disabled:opacity-50"
          disabled={busy}
          onClick={startNewChat}
        >
          New chat
        </button>
        {/* Only once a chat exists on the server (after the first Send). */}
        {chatId !== null && messages.length > 0 && (
          <button className="rounded border px-4 py-2 disabled:opacity-50" disabled={busy} onClick={handleClearSession}>
            Clear session
          </button>
        )}
      </div>
    </main>
  );
}
