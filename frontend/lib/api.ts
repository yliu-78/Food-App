// The typed client for our FastAPI backend: the ONLY place that knows URLs.
// Python analogy: a small `requests`/`httpx` wrapper module.
//
// Every request carries the signed-in user's Firebase ID token in the
// Authorization header; backend/app/auth.py verifies it and gets the uid.

import { getFirebaseAuth } from "./firebase";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// Hand-written for the skeleton. Slice 1 replaces these with types generated
// from the backend's /openapi.json (openapi-typescript), so they can't drift.
export type Chat = { id: string; title: string; recipe_count?: number };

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
// The card's buttons (Slice 3). Mirrors RecipeUserState in backend/app/models/recipe.py.
export type RecipeUserState = {
  saved: boolean;
  saved_at: string | null; // ISO datetime string: JSON has no date type
  cooked: boolean;
  rating: "up" | "down" | null;
};
export type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content:
    | { kind: "text"; text: string }
    | { kind: "recipe"; message: string; recipe: { id: string; recipe: Recipe; user_state: RecipeUserState } };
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

// ---- Profile (Slice 2). Mirrors backend/app/models/profile.py. ----
export type VocabEntry = { id: string; label: string };
export type Vocab = {
  allergens: VocabEntry[];
  diets: VocabEntry[];
  cuisines: VocabEntry[];
  equipment: VocabEntry[];
  ingredients: VocabEntry[];
};
export type CookingSkill = "beginner" | "intermediate" | "advanced";
export type SpiceLevel = "none" | "mild" | "medium" | "hot";
export type Budget = "low" | "medium" | "high";
// What PUT /profile accepts (ProfileUpdate). The stored UserProfile is the same
// plus server-set fields (timestamps, schema_version).
export type ProfileUpdate = {
  display_name: string | null;
  hard: { allergens: string[]; dietary_rules: string[]; other_allergens: string[] };
  soft: {
    // { cuisine_id: weight }, e.g. { japanese: 0.5, british: -0.5 }
    cuisines: Record<string, number>;
    ingredients: Record<string, number>;
    spice_tolerance: SpiceLevel | null;
  };
  practical: {
    cooking_skill: CookingSkill | null;
    equipment: string[];
    typical_time_minutes: 15 | 30 | 45 | 60 | null;
    household_size: number | null;
    budget_level: Budget | null;
  };
  about_me: string | null;
};
export type UserProfile = ProfileUpdate & { schema_version: number; created_at: string; updated_at: string };
export type MeResponse = {
  uid: string;
  email: string | null;
  auth_provider: "google";
  profile: UserProfile | null; // null = new user → onboarding
  usage: { used: number; limit: number; resets_at: string };
  saved_count: number;
};

// ---- Library and privacy (Slice 4). Mirror backend/app/models/. ----
// GET /recipes/{id}. A recipe message in chat carries the same shape.
export type StoredRecipe = {
  id: string;
  chat_id: string | null; // null once its chat was cleared (it survived because it was saved)
  recipe: Recipe & { dietary_tags: string[]; cuisine_id: string };
  user_state: RecipeUserState;
  parent_recipe_id: string | null; // set when it's a tweak of an earlier recipe
  created_at: string;
};
// One card on the Saved page (RecipeSummary in recipe.py): just what the card
// and the browser-side filters need.
export type RecipeSummary = {
  id: string;
  title: string;
  summary: string;
  cuisine_id: string;
  total_minutes: number;
  servings: number;
  dietary_tags: string[];
  saved: boolean;
  saved_at: string | null;
  cooked: boolean;
  rating: "up" | "down" | null;
  created_at: string;
};
// A list endpoint's wrapper (Page[T] in common.py): `{items, next_cursor}`.
export type Page<T> = { items: T[]; next_cursor: string | null };
// One "What the assistant remembers" note (MemoryEntry in memory.py).
export type MemoryEntry = {
  id: string;
  order_num: number;
  section: string;
  content: string;
  created_at: string;
  last_updated: string;
  source: "agent" | "user";
};

async function authHeader(): Promise<Record<string, string>> {
  const user = getFirebaseAuth().currentUser;
  if (!user) throw new Error("Not signed in");
  // Returns the cached token, or silently fetches a fresh one if it's about to expire.
  const token = await user.getIdToken();
  return { Authorization: `Bearer ${token}` };
}

// The body of every non-2xx response (ErrorResponse in backend/app/models/common.py,
// produced by backend/app/errors.py). `code` is stable; `message` may be technical.
export type ErrorResponse = { code: string; message: string; retry_after_seconds: number | null };

// The longest message the backend accepts (SendMessageRequest.text). The message
// box stops at this length, so the user never sends a request that is bound to fail.
export const MAX_MESSAGE_LENGTH = 1000;

// A failed request, with the parts a page needs to react: `status` (e.g. 429),
// `code` (e.g. "rate_limited") and, for the daily limit, when it resets.
// `message` is always text a user can read. Python analogy: a custom exception
// class carrying extra attributes, like httpx.HTTPStatusError carries .response.
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public retryAfterSeconds: number | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

// "14:00": the local time `seconds` from now, in the user's own time zone.
function timeIn(seconds: number): string {
  return new Date(Date.now() + seconds * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

// The text shown for each `code`. Picked here, not taken from the server, so the
// wording is the frontend's to choose (the server's `message` is for logs/debugging).
function friendlyMessage(status: number, body: Partial<ErrorResponse>): string {
  switch (body.code) {
    case "rate_limited":
      return body.retry_after_seconds != null
        ? `You've used all of today's recipes. More from ${timeIn(body.retry_after_seconds)}.`
        : "You've used all of today's recipes. More tomorrow.";
    case "unauthenticated":
      return "Your sign-in has expired. Please sign out and sign in again.";
    case "not_found":
      return "That item doesn't exist (any more).";
    case "validation_error":
      return `That request wasn't valid. Messages can be up to ${MAX_MESSAGE_LENGTH} characters.`;
    default:
      return `Something went wrong (${status}). Please try again.`;
  }
}

// Turn a non-2xx response into an ApiError. (fetch does NOT throw on 4xx/5xx,
// unlike httpx's raise_for_status(); you have to check res.ok yourself.)
// The body is read as ErrorResponse; if it isn't JSON (e.g. a proxy's HTML error
// page), `code` falls back to "error" and the message is the generic one.
async function failIfNotOk(res: Response): Promise<void> {
  if (res.ok) return;
  let body: Partial<ErrorResponse> = {};
  try {
    body = await res.json();
  } catch {
    // not JSON: keep the empty body
  }
  throw new ApiError(res.status, body.code ?? "error", friendlyMessage(res.status, body), body.retry_after_seconds ?? null);
}

// What a page shows for any caught error: the friendly text for an ApiError,
// otherwise the error's own message (e.g. "Failed to fetch" when offline).
export function errorText(e: unknown): string {
  if (e instanceof Error) return e.message;
  return String(e);
}

// A GET with the auth header that returns parsed JSON. `<T>` is a type parameter
// (like Python's TypeVar): getJson<Vocab>("/vocab") is typed as returning a Vocab.
async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, { headers: await authHeader() });
  await failIfNotOk(res);
  return res.json();
}

/** GET /me → who is signed in, and their profile (null = needs onboarding). */
export function getMe(): Promise<MeResponse> {
  return getJson<MeResponse>("/me");
}

/** GET /vocab → the {id, label} lists behind every chip. */
export function getVocab(): Promise<Vocab> {
  return getJson<Vocab>("/vocab");
}

/** PUT /profile → saves the whole profile, returns it as stored. */
export async function putProfile(profile: ProfileUpdate): Promise<UserProfile> {
  const res = await fetch(`${API_URL}/profile`, {
    method: "PUT",
    headers: { ...(await authHeader()), "Content-Type": "application/json" },
    body: JSON.stringify(profile),
  });
  await failIfNotOk(res);
  return res.json();
}

// ---- Recipe buttons (Slice 3). Each call returns the card's new button state. ----

/** PUT /recipes/{id}/save (Save) or DELETE /recipes/{id}/save (Saved → unsave). */
export async function setSaved(recipeId: string, saved: boolean): Promise<RecipeUserState> {
  const res = await fetch(`${API_URL}/recipes/${recipeId}/save`, {
    method: saved ? "PUT" : "DELETE",
    headers: await authHeader(),
  });
  await failIfNotOk(res);
  return res.json();
}

/** POST /feedback: 👍, 👎 or "I cooked it". Sending the same one again undoes it. */
export async function sendFeedback(
  recipeId: string,
  type: "thumbs_up" | "thumbs_down" | "cooked",
): Promise<RecipeUserState> {
  const res = await fetch(`${API_URL}/feedback`, {
    method: "POST",
    headers: { ...(await authHeader()), "Content-Type": "application/json" },
    body: JSON.stringify({ item_id: recipeId, type }),
  });
  await failIfNotOk(res);
  return res.json();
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

// ---- Library and privacy (Slice 4) ----

// A request with no response body (204) or one we don't need. `method` is
// "DELETE" or "POST"; anything non-2xx throws like the others.
async function send(method: "DELETE" | "POST", path: string): Promise<Response> {
  const res = await fetch(`${API_URL}${path}`, { method, headers: await authHeader() });
  await failIfNotOk(res);
  return res;
}

/** GET /recipes?saved=true → the Saved page's cards, most recently saved first. */
export async function listSavedRecipes(): Promise<RecipeSummary[]> {
  return (await getJson<Page<RecipeSummary>>("/recipes?saved=true&limit=100")).items;
}

/** GET /recipes/{id} → one full recipe (also logs a `view` event on the backend). */
export function getRecipe(recipeId: string): Promise<StoredRecipe> {
  return getJson<StoredRecipe>(`/recipes/${recipeId}`);
}

/** POST /chats/{id}/clear → empties the chat (messages + unsaved recipes). */
export async function clearChat(chatId: string): Promise<Chat> {
  return (await send("POST", `/chats/${chatId}/clear`)).json();
}

/** GET /profile/memories → every note the assistant saved about the user. */
export function listMemories(): Promise<MemoryEntry[]> {
  return getJson<MemoryEntry[]>("/profile/memories");
}

/** DELETE /profile/memories/{id} → 204. The agent stops seeing it from the next message. */
export async function deleteMemory(memoryId: string): Promise<void> {
  await send("DELETE", `/profile/memories/${memoryId}`);
}

/**
 * GET /profile/export, then hand the JSON to the browser as a file download.
 * A plain <a href> link can't do this: it can't send the Authorization header.
 * So we fetch it ourselves, wrap the text in a Blob (an in-memory file), give it
 * a temporary URL and "click" an invisible link to it.
 */
export async function downloadExport(): Promise<void> {
  const res = await fetch(`${API_URL}/profile/export`, { headers: await authHeader() });
  await failIfNotOk(res);
  const blob = new Blob([await res.text()], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "food-app-export.json"; // the file name the browser saves it under
  a.click();
  URL.revokeObjectURL(url); // free the memory
}

/** DELETE /profile/activity → 204. Forgets events + learned tastes; keeps profile and recipes. */
export async function clearActivity(): Promise<void> {
  await send("DELETE", "/profile/activity");
}

/** DELETE /profile → 204. Deletes everything AND the sign-in account. Sign out afterwards. */
export async function deleteProfile(): Promise<void> {
  await send("DELETE", "/profile");
}
