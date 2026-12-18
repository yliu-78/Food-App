# Slice 4's frontend: Saved, recipe page, Profile, Clear session

The browser half of [guides/slice4-library.md](../guides/slice4-library.md) (step 7). The backend routes were already there; these pages just call them. Read [frontend-skeleton.md](frontend-skeleton.md) first if React/Next.js words are new.

## The overview

| User does | Page / file | Calls | Backend |
|---|---|---|---|
| Opens **Saved**, types, taps filters | [app/saved/page.tsx](../../frontend/app/saved/page.tsx) | `GET /recipes?saved=true` once | `list_recipes` → `RecipeSummary` cards |
| Taps a card | [app/recipes/[id]/](../../frontend/app/recipes/%5Bid%5D/) | `GET /recipes/{id}` | `get_recipe` (+ a `view` event) |
| Opens **Profile** | [app/profile/page.tsx](../../frontend/app/profile/page.tsx) | `GET /me` + `GET /profile/memories` | profile + notes |
| Deletes a note | same | `DELETE /profile/memories/{id}` | 204 / 404 |
| "Request download" | same | `GET /profile/export` | `DataExport` JSON → a file |
| "Clear history" (confirm) | same | `DELETE /profile/activity` | events + `user_features` deleted |
| "Delete profile" (confirm) | same, then sign out | `DELETE /profile` | everything + the Auth account |
| "Clear session" (confirm) in a chat | [app/page.tsx](../../frontend/app/page.tsx) `handleClearSession` | `POST /chats/{id}/clear` | messages + unsaved recipes deleted |
| Header on every page | [components/NavBar.tsx](../../frontend/components/NavBar.tsx) | `GET /me` | `saved_count` → "Saved (12)" |

Every call is a small function in [lib/api.ts](../../frontend/lib/api.ts) (the "Library and privacy (Slice 4)" section at the bottom). Pages never build URLs themselves.

## New patterns

**A shared sign-in hook, [lib/useSignedIn.ts](../../frontend/lib/useSignedIn.ts).** Every new page needs "wait until Firebase knows who's signed in; if nobody is, go to `/`". A *custom hook* is a function starting with `use` that can hold state and effects, so each page writes `const { user } = useSignedIn();` and shows "Loading…" while `user` is null. Python analogy: a decorator-free helper every Streamlit page calls at the top. (The chat page `/` keeps its own sign-in code because it *is* the sign-in page.)

**Loading after sign-in: `useEffect(..., [user])`.** The list in `[]` is what the effect depends on: React re-runs it when `user` changes from null to the signed-in user, and only then do we fetch (the request needs the token).

**Derived values aren't state (Saved page).** Only the raw list, the search text and the active filter names are `useState`. The visible list `shown` is recomputed on every render from those three, like filtering a DataFrame at the top of a Streamlit script. Nothing to keep in sync.

**Filters as data.** `FILTERS` maps a chip label to a test function (`(r) => r.total_minutes <= 30`). A card is shown if the search matches **and** every active filter's test passes (`active.every(...)`). Adding a filter is one line.

**A dynamic route, `app/recipes/[id]/`.** The folder name in brackets becomes a URL parameter, like FastAPI's `/recipes/{id}`. The browser part reads it with `useParams()`. It's split into two files because this project has `cacheComponents` on: Next.js prerenders pages at build time, but the id only exists when someone opens a URL, so the part that reads it ([RecipeView.tsx](../../frontend/app/recipes/%5Bid%5D/RecipeView.tsx)) has to be wrapped in `<Suspense>` in [page.tsx](../../frontend/app/recipes/%5Bid%5D/page.tsx). Next.js prerenders the fallback ("Loading…") and fills in the real view in the browser. Without the wrapper, `pnpm build` fails with "URL data in a Client Component outside of Suspense". In the build output the route shows as `◐ (Partial Prerender)`.

**Downloading a file that needs a token (`downloadExport`).** A normal `<a href="/profile/export">` link can't send the `Authorization` header, so the backend would answer 401. Instead: `fetch` with the token → wrap the text in a `Blob` (an in-memory file) → `URL.createObjectURL` gives it a temporary `blob:` URL → create an invisible `<a download="food-app-export.json">` and `.click()` it → the browser saves the file.

**Confirm before destroying.** `confirm("…")` is the browser's built-in OK/Cancel box; it returns `true` for OK. Plain, but it does the job for the pilot.

**One "busy" key instead of many booleans (Profile).** `busy` holds which action is running (`"download"`, `"history"`, `"delete"` or a memory id). That button says "Deleting…", the others are disabled, so you can't fire two deletes at once.

**Delete profile, then sign out.** After `DELETE /profile` succeeds the account no longer exists on Google's side, but the browser still holds a token. `signOut()` clears it; `useSignedIn` sees "signed out" and sends the browser to `/`. Signing in again creates a fresh account, `GET /me` returns `profile: null`, and the user lands on onboarding.

**Server confirms before the screen changes.** As with the recipe buttons ([recipe-buttons.md](recipe-buttons.md)), a memory note disappears from the list only after `DELETE` returned 2xx, and the chat empties only after `/clear` returned.

## Checking it yourself
Run the backend (`cd backend; uv run fastapi dev app/main.py`, as in [fastapi-request-flow.md](fastapi-request-flow.md)) and the frontend (`cd frontend; pnpm dev`), sign in at `http://localhost:3000`.

1. **Saved:** save two recipes in a chat → header says "Saved (2)" after a page change → `/saved` lists them, newest saved first. Type part of a title; tap "Under 30 min". DevTools → Network: only **one** `recipes?saved=true` request however much you filter.
2. **Recipe page:** tap a card → full recipe with buttons; Network shows `GET /recipes/{id}`; Firestore console → `users/{uid}/events` gains a `view`.
3. **Clear session:** in a chat with one saved and one unsaved recipe → "Clear session" → OK. The chat empties; `/saved` still has the saved one; in Firestore the unsaved recipe doc is gone and the saved one has `chat_id: null`.
4. **Memory notes:** tell the agent "I always cook in grams" → `/profile` lists it under its section → Delete → gone in the console under `users/{uid}/memories`.
5. **Download:** "Request download" → `food-app-export.json` in your Downloads; open it: profile, memories, chats with messages, recipes, events.
6. **Clear history:** OK → green notice; console: `users/{uid}/events` and `user_features/{uid}` gone, recipes untouched.
7. **Delete profile** (a throwaway Google account if you have one): OK → back on the sign-in screen; Firebase console → Authentication → Users: the account is gone; Firestore: no `users/{uid}`.

**When something fails:** the red text on the page is the backend's status + body (e.g. `404: {"detail":"not_found"}`). DevTools → Network → the red request → Response tab shows the same; the backend terminal shows the traceback for a 500. On Cloud Run, "Delete profile" failing with 500 and a `PermissionDenied` in the logs means the `firebaseauth.admin` role (guide step 8) is missing. Note that by then the Firestore data is already gone (Auth is deleted last on purpose), and pressing the button again after granting the role finishes the job.
