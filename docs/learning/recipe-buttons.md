# The recipe card buttons (Slice 3, frontend)

Save, "I cooked it", 👍 and 👎 under each recipe card. This file covers the **browser side**. What the backend does with a tap (event → `user_state` → `user_features`) is in [feedback-flow.md](feedback-flow.md).

## Overview

**Trigger:** the user taps a button on a recipe card in the chat.

**Chain:**
```text
page.tsx            renders <RecipeCard recipe=… recipeId=… userState=…> for each recipe message
 └ RecipeCard.tsx   draws the recipe, then <RecipeActions recipeId=… initialState=…>
    └ RecipeActions.tsx   tap → tap(request) → lib/api.ts
       └ lib/api.ts       setSaved()  → PUT or DELETE /recipes/{id}/save
                          sendFeedback() → POST /feedback {item_id, type}
                              ↓ backend: record_action (feedback-flow.md)
                          ← RecipeUserState {saved, saved_at, cooked, rating}
    ← setState(reply)  → React re-runs RecipeActions → buttons redrawn
```

**Goals:**
- The buttons show what Firestore says, never a guess.
- Each tap toggles (tap 👍 again = undo). The **backend** decides this in `RecipeUserState.apply`, so the frontend just sends the tap and shows the reply.
- The card can't be tapped twice at once (buttons are disabled while a request is in flight).

**Files:**
| File | Role |
|---|---|
| [lib/api.ts](../../frontend/lib/api.ts) | `RecipeUserState` type; `setSaved`, `sendFeedback`; `ChatMessage` now includes `recipe.user_state` |
| [components/RecipeActions.tsx](../../frontend/components/RecipeActions.tsx) | the four buttons and their state (new) |
| [components/RecipeCard.tsx](../../frontend/components/RecipeCard.tsx) | takes `recipeId` + `userState` and renders `RecipeActions` at the bottom |
| [app/page.tsx](../../frontend/app/page.tsx) | passes them in from the chat message |

**Data:** a recipe message from the stream is a `StoredRecipe`: `{id, recipe, user_state, …}`. The card used to get only `.recipe`. Now it also gets `.id` (the Firestore document id the endpoints need) and `.user_state` (the starting button state).

## Inputs / outputs

| Button | Request | Body | Reply |
|---|---|---|---|
| Save | `PUT /recipes/{id}/save` | none | `RecipeUserState` |
| Saved (tap to unsave) | `DELETE /recipes/{id}/save` | none | `RecipeUserState` |
| I cooked it / Cooked ✓ | `POST /feedback` | `{"item_id": id, "type": "cooked"}` | `RecipeUserState` |
| 👍 | `POST /feedback` | `{"item_id": id, "type": "thumbs_up"}` | `RecipeUserState` |
| 👎 | `POST /feedback` | `{"item_id": id, "type": "thumbs_down"}` | `RecipeUserState` |

Save is the only button where the frontend picks the direction (PUT vs DELETE, from `state.saved`), because the API has two routes for it. The others send the same request each time and the backend toggles.

## How it works, in words

1. `RecipeActions` starts with `useState(initialState)`, the state that came with the chat message.
2. A tap calls `tap(() => sendFeedback(recipeId, "thumbs_up"))`. `tap` sets `busy` (disables all four buttons), awaits the request, stores the reply with `setState`, and clears `busy`.
3. `setState` makes React re-run the component function. Each button's look is computed from `state` (`button(state.rating === "up")` → filled black or outline), so the redraw is automatic.
4. On an error (404, network, 401), the message is shown under the buttons and the state stays as it was.

**Why no "optimistic update"?** Many apps flip the button immediately and fix it up if the request fails. That's snappier, but the screen can then briefly show something Firestore doesn't hold, and you need rollback code. Our requests take a fraction of a second, so we wait for the server and show exactly what it returns. Python analogy: `state = api.post(...)` rather than `state.flip(); try: api.post(...) except: state.flip()`.

## Syntax notes

- **`useState(initialState)` reads the prop once.** On later renders React ignores the argument and returns the stored value. So when `page.tsx` re-renders (e.g. a new message arrives), the card keeps its own up-to-date state rather than resetting to the old prop. Like `st.session_state.setdefault("x", initial)`.
- **`tap(request: () => Promise<RecipeUserState>)`** takes a *function*, not a promise, so the request only starts inside `tap`, after `busy` is set. Python analogy: passing `lambda: client.post(...)` instead of an already-running coroutine.
- **`disabled={busy}`** is a plain HTML attribute: a disabled button ignores clicks. `disabled:opacity-50` is a Tailwind class that applies only while disabled.
- **`aria-pressed` / `aria-label`** tell screen readers it's a toggle and what an emoji button means. They have no visual effect.
- **Template string for classes:** `` `rounded-full … ${on ? "bg-black text-white" : ""}` `` is an f-string: `f"rounded-full … {'bg-black text-white' if on else ''}"`.
- `RecipeActions` has `"use client"` because it uses `useState` and `onClick`. `RecipeCard` doesn't need it: it's imported from `page.tsx`, which is already a client component, and everything it imports runs in the browser too.

## Checking it yourself

1. Two terminals as in [frontend-skeleton.md §8](frontend-skeleton.md): `cd backend; uv run fastapi dev app/main.py` and `cd frontend; pnpm dev`. Open http://localhost:3000 and generate a recipe.
2. Tap **Save** → it turns black and reads "Saved". In the Firestore console: `users/{uid}/events` has a `save` event, and the recipe's `user_state.saved` is `true`.
3. Tap 👍, then 👎 → only 👎 is lit. Tap 👎 again → neither is lit.
4. **Browser DevTools** (F12) → **Network** tab, filter `Fetch/XHR`: each tap shows one request (`save`, `feedback`). Click it → **Payload** shows the body you sent, **Response** shows the `RecipeUserState` the buttons were drawn from.
5. **Persistence:** the page doesn't reload old chats yet (that needs the chat list/sidebar, a Slice 1 leftover), so a browser reload starts a blank chat. To see that the state is stored, call `GET /chats/{chat_id}` in `/docs` (the chat id is in the Network tab, in the `POST /chats` response). The recipe message shows the current `user_state`.

**If something goes wrong:**
- Red `404: {"detail":"not_found"}` under the buttons → the recipe id doesn't exist for this user. Usually it was generated while signed in as someone else (e.g. `dev-user` via `DEV_AUTH`).
- Red `TypeError: Failed to fetch` → the backend isn't running, or CORS is blocking it (see the Console tab; `CORS_ORIGINS` must include the frontend's origin). `PUT` and `DELETE` are already in `allow_methods` in `main.py`.
- Buttons never change → check the Response in the Network tab. If the server returned the same state, it's backend logic (`RecipeUserState.apply`), not the frontend.
