// The typed client for our FastAPI backend: the ONLY place that knows URLs.
// Python analogy: a small `requests`/`httpx` wrapper module.
//
// Every request carries the signed-in user's Firebase ID token in the
// Authorization header; backend/app/auth.py verifies it and gets the uid.

import { getFirebaseAuth } from "./firebase";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// Hand-written for the skeleton. Slice 1 replaces these with types generated
// from the backend's /openapi.json (openapi-typescript), so they can't drift.
export type Chat = { id: string; title: string };

// Mirrors backend/app/models/ (only the fields the page shows).
export type Ingredient = { name: string; quantity: number | null; unit: string | null; notes: string | null };
export type Recipe = {
  title: string;
  summary: string;
  servings: number;
  prep_minutes: number;
  cook_minutes: number;
  difficulty: string;
  allergens_present: string[];
  ingredients: Ingredient[];
  equipment: string[];
  steps: { text: string; tip: string | null; timer_minutes: number | null }[];
  notes: { title: string; body: string }[];
  substitutions: string[];
  suggested_tweaks: string[];
};
export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content:
    | { kind: "text"; text: string }
    | { kind: "recipe"; message: string; recipe: { id: string; recipe: Recipe } };
};
export type Stage = "researching" | "writing" | "checking_allergens" | "saving";
// A union told apart by `type`: inside `if (event.type === "thinking")`,
// TypeScript knows that `event.text` exists.
export type StreamEvent =
  | { type: "status"; stage: Stage }
  | { type: "thinking"; text: string }
  | { type: "message"; message: ChatMessage }
  | { type: "done"; latency_ms: number; usage_remaining: number }
  | { type: "error"; code: string; message: string };

async function authHeader(): Promise<Record<string, string>> {
  const user = getFirebaseAuth().currentUser;
  if (!user) throw new Error("Not signed in");
  // Returns the cached token, or silently fetches a fresh one if it's about to expire.
  const token = await user.getIdToken();
  return { Authorization: `Bearer ${token}` };
}

// Turn a non-2xx response into an Error carrying the status and body, so the page
// can show e.g. "401: {"detail":"unauthenticated"}". (fetch does NOT throw on
// 4xx/5xx, unlike httpx's raise_for_status(); you have to check res.ok yourself.)
async function failIfNotOk(res: Response): Promise<void> {
  if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
}

/** POST /chats → a new, empty chat. */
export async function createChat(): Promise<Chat> {
  const res = await fetch(`${API_URL}/chats`, {
    method: "POST",
    headers: await authHeader(),
  });
  await failIfNotOk(res);
  return res.json();
}

/**
 * POST /chats/{id}/messages → a Server-Sent Events stream.
 * Calls `onEvent` once per event as it arrives (user message, thinking / status,
 * assistant message, done / error). Resolves when the server closes the stream;
 * throws if it closed early, i.e. without a final `done` or `error`.
 */
export async function sendMessage(
  chatId: string,
  text: string,
  onEvent: (event: StreamEvent) => void,
): Promise<void> {
  const res = await fetch(`${API_URL}/chats/${chatId}/messages`, {
    method: "POST",
    headers: { ...(await authHeader()), "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  await failIfNotOk(res);
  if (!res.body) throw new Error("Response has no body");

  // res.body is a stream of raw bytes arriving over time. Decode to text, then
  // read chunk by chunk, like iterating `httpx.stream(...).iter_text()`.
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  let finished = false;
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    // On the wire each event is `data: {json}` followed by a blank line ("\n\n").
    // A chunk can end mid-event, so only handle complete events and keep the rest.
    let end: number;
    while ((end = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      for (const line of block.split("\n")) {
        // Other lines (e.g. ": ping" keep-alives FastAPI sends every 15 s) are ignored.
        if (!line.startsWith("data:")) continue;
        const event: StreamEvent = JSON.parse(line.slice(5).trim());
        if (event.type === "done" || event.type === "error") finished = true;
        onEvent(event);
      }
    }
  }
  if (!finished) throw new Error("The connection closed before the reply was finished. Please try again.");
}
