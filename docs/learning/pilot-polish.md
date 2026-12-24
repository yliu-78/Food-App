# Pilot polish (Slice 5, step 5, frontend)

The browser side of Slice 5: the "Recipes left today" counter, friendly error messages (the daily limit above all), the 1000-character cap, error and not-found pages, and making the site installable on a phone. The backend half (the limit itself, the `{code, message, retry_after_seconds}` error shape) is in [guides/slice5-pilot-ready.md](../guides/slice5-pilot-ready.md), step 2.

## Overview

**Triggers:** a signed-in page loads; the user presses Send; a request fails; a page crashes; someone opens a URL that doesn't exist; the user taps "Add to Home Screen".

**Chain, for the counter and the limit:**
```text
Page load
  page.tsx  getMe() ─────────────→ GET /me → usage {used, limit, resets_at}
            setRemaining(limit - used), setResetsAt(...)
  NavBar    getMe() for its own copy (on every page) ─→ "Recipes left today: 28 / 30"
            page.tsx passes remaining={remaining}, which wins over NavBar's copy

Send
  page.tsx  sendMessage() ───────→ POST /chats/{id}/messages
     ├─ 200, stream … done {usage_remaining: 27} → setRemaining(27) → NavBar redraws
     └─ 429 {code: "rate_limited", retry_after_seconds: 1719}
          lib/api.ts failIfNotOk → throw ApiError(429, "rate_limited", "You've used all of today's recipes. More from 00:00.")
          page.tsx catch → setRemaining(0) + setError(errorText(e))

remaining === 0 → Send disabled + "You've used all of today's recipes. More from …"
```

**Goals:**
- The user always sees how many recipes are left, and the number drops as soon as a reply finishes.
- At 0, they're told when more become available *before* they type, and can't press Send.
- No raw JSON or `Error: 429: {...}` text on screen, anywhere.
- A crash or a wrong URL shows a page with a way back, not a blank screen.
- "Add to Home Screen" gives an app icon that opens full-screen.

**Files:**
| File | Role |
|---|---|
| [lib/api.ts](../../frontend/lib/api.ts) | `ApiError`, `friendlyMessage`, `failIfNotOk` (reads the error body), `errorText`, `MAX_MESSAGE_LENGTH` |
| [app/page.tsx](../../frontend/app/page.tsx) | `remaining` / `resetsAt` state, `done` and 429 handling, Send disabled at 0, `maxLength` on the box |
| [components/NavBar.tsx](../../frontend/components/NavBar.tsx) | the counter line; optional `remaining` prop |
| The other pages | `String(e)` → `errorText(e)` |
| [app/error.tsx](../../frontend/app/error.tsx) | a page crashed → "Try again" (new) |
| [app/global-error.tsx](../../frontend/app/global-error.tsx) | the root layout crashed (new) |
| [app/not-found.tsx](../../frontend/app/not-found.tsx) | unknown URL → 404 page (new) |
| [app/manifest.ts](../../frontend/app/manifest.ts) | the web app manifest (new) |
| [app/layout.tsx](../../frontend/app/layout.tsx) | iPhone meta tags, theme colour |
| `frontend/public/icons/icon-192.png`, `icon-512.png`, `public/apple-touch-icon.png` | the icons (new) |

**Data:** nothing new is stored. The counter reads `usage/{uid}_{yyyymmdd}` through `GET /me` and the `done` event.

## 1. Errors: from a status code to a sentence

**Before:** `failIfNotOk` threw `new Error("429: {\"code\":\"rate_limited\",...}")` and pages showed `String(e)`, so the user read `Error: 429: {...}`.

**Now:** `failIfNotOk` reads the body as an `ErrorResponse` and throws an `ApiError`:
```ts
export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string,
              public retryAfterSeconds: number | null = null) { ... }
}
```
- **Python analogy:** a custom exception with extra attributes, like `httpx.HTTPStatusError` carrying `.response`. `public status: number` in the constructor's parameters is TypeScript shorthand for "store this argument as `this.status`", like a dataclass field.
- **`message` is chosen by the frontend**, in `friendlyMessage`, from `code`. The backend's `message` is technical (for a 429 it is literally `"rate_limited"`). The frontend owns the wording; `code` is the stable contract between the two.
- **The reset time** is worked out in the browser: now + `retry_after_seconds`, shown in the user's own time zone with `toLocaleTimeString`. The backend sends seconds, not a clock time, so time zones never cross the wire.
- **If the body isn't JSON** (e.g. Google's own HTML error page when Cloud Run is down), the `try/catch` around `res.json()` leaves the body empty and the message is the generic "Something went wrong (502). Please try again."
- **`errorText(e)`** is what every page now puts on screen: `e.message` for any `Error` (an `ApiError`'s friendly text, or e.g. "Failed to fetch" when offline). `String(e)` would have shown `ApiError: You've used…`, prefixed with the class name.

**Why a class and not just a string?** A page can react to the *kind* of error, not just show it. The chat page does: `if (e instanceof ApiError && e.status === 429) setRemaining(0)`. `instanceof` is TypeScript's `isinstance`.

**In-stream errors are different.** A failure *during* generation can't be an HTTP status (the 200 was already sent when the stream opened), so it arrives as an `{type: "error", code: "generation_failed", message}` event. Its `message` is already user-facing ("Something went wrong. Please try again."), so `handleEvent` shows it as it is.

## 2. The counter

**Where the number comes from:**
1. **Page load:** `GET /me` returns `usage: {used, limit, resets_at}`. The chat page stores `limit - used` in `remaining` and `resets_at` in `resetsAt`.
2. **After each reply:** the `done` event carries `usage_remaining`, the backend's count *after* this message. `handleEvent` stores it. No extra request.
3. **After a 429:** `remaining` becomes 0. This happens if the user used their last message in another tab or on another device.

**Why NavBar fetches as well as taking a prop.** NavBar is on every page (Saved, Profile, a recipe). Those pages don't track the count, so NavBar fetches `GET /me` itself when it appears, as it already did for the Saved badge. On the chat page that copy would go stale after the first reply, so the chat page passes `remaining={remaining}`, and `remaining ?? usage?.left` uses the prop when there is one. `??` means "the right side only if the left is `null` or `undefined`": `0 ?? 5` is `0`, which is what we want (`0 || 5` would be `5`).

**At 0:** `limitReached = remaining === 0` disables Send and shows "You've used all of today's recipes. More from 00:00." above the box. It's hidden while an error is showing, so the 429 message and this one never appear together.

**The backend still enforces it.** All of this is display only. Someone could re-enable the button in DevTools; the backend's `use_generation` still answers 429. The rule from HANDOFF §9 stands: what must hold is enforced in code on the server, the frontend only makes it pleasant.

## 3. The 1000-character cap

`SendMessageRequest.text` has `max_length=1000` in the backend. A longer message would get a 422, and, because FastAPI runs dependencies before it validates the body, **it would still use up one of today's messages** (the "known gap" in the guide's step 2). So the box stops it happening: `maxLength={MAX_MESSAGE_LENGTH}` on the `<textarea>` makes the browser refuse to type or paste past 1000 characters. A "950 / 1000" count appears near the end. An empty message can't be sent either: Send is disabled while `text.trim() === ""`.

## 4. Error pages and the not-found page

Next.js has **special file names** in `app/`: like `page.tsx`, it looks for them itself, and you never import them.

| File | When it shows | Notes |
|---|---|---|
| `error.tsx` | A page throws while rendering | Inside the root layout, so styles still apply. `retry()` renders the page again. Must be `"use client"`. |
| `global-error.tsx` | The root layout itself throws | Replaces the whole document: brings its own `<html>`/`<body>`, and Tailwind isn't loaded, hence inline styles. |
| `not-found.tsx` | A URL matches no page | Returns a real 404 status. A Server Component, because Next.js sends it along with every page. |

**Python analogy:** `error.tsx` is the `except` branch of a `try` that Next.js wraps around every page; `global-error.tsx` is the outermost one.

**What they don't catch.** Errors inside event handlers and `await`s (a failed fetch after a button press) don't crash rendering; the pages catch those themselves and show them with `setError(errorText(e))`, as before. The error pages are for bugs: something that throws *while drawing*, like reading a field of `undefined`.

**Version note.** This Next.js (16.5) passes `retry` (and `error: unknown`) to error pages; older tutorials say `reset`. The docs for the installed version are in `frontend/node_modules/next/dist/docs/` (see `frontend/AGENTS.md`).

## 5. Installable app (the manifest)

**What a manifest is:** a small JSON file the browser downloads to learn how to install the site: name, icon, colours, start page, and `display: "standalone"` (open in its own window, no address bar). `app/manifest.ts` returns it as an object; Next.js serves it at `/manifest.webmanifest` and adds `<link rel="manifest">` to every page.

**Icons.** Android wants PNGs at 192 and 512 px before it offers "Install". The 512 one is also listed as `maskable`: Android may crop icons to a circle, so the drawing sits in the middle 60% where cropping can't reach it. Files in `frontend/public/` are served from the site root, so `public/icons/icon-192.png` is `/icons/icon-192.png`. (They were drawn by a one-off Pillow script; to change the icon, replace the three PNGs with the same names and sizes.)

**iPhone.** Safari uses little of the manifest. `appleWebApp` and `icons.apple` in `layout.tsx`'s `metadata` become the `apple-mobile-web-app-*` meta tags and `<link rel="apple-touch-icon">` that Safari reads instead.

**No service worker, so no offline mode** (HANDOFF §3). The installed app is the same website in its own window: it needs a connection, and a new deploy shows up on the next open, with nothing cached to clear.

## How to check it

**Locally** (backend with `DEV_AUTH=false`, because the frontend signs in for real; `pnpm dev` in `frontend/`):
- **Counter:** sign in → the nav bar shows "Recipes left today: N / 30". Send a message → it drops by 1 when the reply finishes.
- **The limit:** start the backend with `$env:DAILY_LIMIT="2"`, send until 0 → Send greys out, and the red line says when more come. To see the 429 message itself, set `count` back to 1 in the Firestore console (`usage/<your uid>_<date>`), reload (counter shows 1), then set it to 2 and press Send.
- **Length cap:** paste a very long text → it stops at 1000; the count appears from 901.
- **Not found:** open `http://localhost:3000/anything` → "Page not found" with a link back. In DevTools → Network, the document's status is 404.
- **Error page:** temporarily add `throw new Error("test")` at the top of the `Saved` page's component, open `/saved` → "Something went wrong" + Try again. Remove the line.
- **Manifest:** DevTools → Application → Manifest shows the name, icons and "standalone", with no warnings under "Installability".

**On the phone** (after deploying): Android Chrome → menu → Add to home screen / Install; iPhone Safari → Share → Add to Home Screen. Open it from the icon: no address bar. **Sign in from the installed app too**: Google's sign-in popup can behave differently in standalone mode. If it fails there, that's the thing to report.
