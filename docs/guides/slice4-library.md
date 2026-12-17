# Slice 4 guide: library, privacy and tweaks

**Goal (HANDOFF §11, Slice 4):** a **Saved** page; the profile page shows and deletes **memory notes**; **"make it spicier"** produces a new version of the recipe above it (`parent_recipe_id`), because the agent now sees the **chat history**; **Clear session**; and the three **data-and-privacy** buttons (download, clear history, delete profile), all of which cover memories.

Spec: HANDOFF §6 ("Chat sessions", "Feedback loop"), §8 (Saved, Profile), §9. Behaviour notes: [api-contract.md](../api-contract.md) (`/clear`, `/profile/activity`, `/profile/export`). Run `cd backend; uv run pytest` after each step.

**Every stub is already in place** with its final signature and a docstring saying what to write. Each one raises `NotImplementedError("Slice 4, step N")` (or 501 for routes); `main.py` and `agent.py` have `TODO Slice 4, step 6…` comments. Search the code for `Slice 4, step` to find them all. Tests are written for the pure functions and fail until you fill them in.

### Your to-do list
| Step | File → what you write | Done when |
|---|---|---|
| **1** Saved list | `models/recipe.py` `RecipeSummary.from_stored` (1 `return cls(...)`); `databases/firebase.py` `ChatRepo.list_recipes` (~10), `count_saved` (3); `routers/recipes.py` `list_recipes` (2); `routers/me.py` `saved_count=` (1) | `test_recipe_summary.py` passes; `/docs` checks in §1 |
| **2** Memories | `routers/profile.py` `list_memories`, `delete_memory` (1–2 lines each; the repo methods already exist) | §2 checks |
| **3** Clear session | `ChatRepo.clear_chat` (~12); `routers/chats.py` `clear_chat` (1) | §3 checks |
| **4** Clear history + delete profile | `EventRepo.delete_all` (2), `ProfileRepo.delete_user` (1), `auth.py` `delete_auth_user` (4); `routers/profile.py` `clear_activity` (1), `delete_profile` (3) | §4 checks |
| **5** Export | `ChatRepo.list_chats` (2); `routers/profile.py` `export_profile` (~8) | §5 check |
| **6** History + tweaks | `chat_history.py` `latest_recipe_id`, `render_history` (~15); `main.py` + `agent.py` TODOs 6a–6d (~8 lines); new `skills/recipe-tweaks/SKILL.md` (you write the prompt) | `test_chat_history.py` passes; the §6 chat test |
| **7** Frontend | Nothing: tell Claude 1–5 are done (or let Claude start now; the API shapes are fixed) | the browser checks in §7 |
| **8** Deploy | Grant one IAM role, redeploy the backend | §8 |

**Order.** Steps 1–5 are small and independent, each a vertical slice of repo method + route + `/docs` check, and each one unblocks a frontend screen. Step 6 is the risky one (agent behaviour, ~40 s per test run), so it gets its own block of time. If you'd rather tackle the risk first, swap the order: 6 → 1 → 2 → 3 → 4 → 5.

**If the evening runs short** (HANDOFF §11: cut profile edit before the rest), stop after 1, 3, 4 and 6. Memories (2) and export (5) are the quickest to finish another day. Optional extra, not part of Slice 4: `GET /chats` for the sidebar becomes a 2-line route once `list_chats` (step 5) exists.

---

## 0. How it works

Every feature in this slice follows the same path as Slice 3's buttons:

> the user taps something → the frontend calls one endpoint → the route calls one repo method → the repo method reads or deletes in Firestore → the route sends back the result → the frontend redraws.

Most of the work is reading data that already exists and handing it back in a new shape, or deleting it. Only tweaks (feature 6) change what the agent sees. Below, each feature is laid out in that order: what the user does, what runs (in order, with links), and what data is passed along. The step sections further down then say what you write.

### Feature 1: the Saved page
**What the user does:** opens "Saved" in the menu and sees a card for each saved recipe, newest saved first. They can type in a search box or tap filters (Cooked, Under 30 min, Vegetarian, Liked). The menu also shows a badge, "Saved 12".

**What happens, step by step:**
1. The Saved page loads and the frontend calls `GET /recipes?saved=true`.
2. The route [`list_recipes`](../../backend/app/routers/recipes.py#L22) asks the repo for the saved recipes.
3. [`ChatRepo.list_recipes`](../../backend/app/databases/firebase.py#L112) asks Firestore for every recipe of this user whose `user_state.saved` is true, then sorts them newest-saved-first in Python.
4. Back in the route, each full recipe goes through [`RecipeSummary.from_stored`](../../backend/app/models/recipe.py#L245), which keeps only what a card needs (title, minutes, tags, saved/cooked/rating).
5. The frontend draws one card per item. Search and filters run in the browser on that list; there's no second request.
6. Separately, on every page load, `GET /me` ([me.py](../../backend/app/routers/me.py#L20)) calls [`count_saved`](../../backend/app/databases/firebase.py#L131) for the badge number.

**Data passed along:** Firestore recipe documents → `StoredRecipe` objects (the full recipe) → `RecipeSummary` objects (the small card) → JSON list `{items: [...]}`.

**Worth knowing:**
- *Why Python sorts, not Firestore.* Firestore can filter on one field and sort on another only if you first create a special "composite" index by hand. Sorting a few dozen recipes in Python is free and needs no setup.
- *Why a count, not a list.* For the badge we only need a number. `count()` makes Firestore do the counting and send back one number, instead of sending every recipe just so we can call `len()`.

### Feature 2: memory notes on the profile page
**What the user does:** opens their profile and sees "What the assistant remembers": a list of short notes like "Cooks in grams, not cups.", each with a delete button.

**What happens, step by step:**
1. The profile page loads and the frontend calls `GET /profile/memories`.
2. The route [`list_memories`](../../backend/app/routers/profile.py#L40) calls [`ProfileRepo.list_memories`](../../backend/app/databases/firebase.py#L250), which you already wrote in step 2B, and returns the notes.
3. The user taps delete on a note, and the frontend calls `DELETE /profile/memories/{id}`.
4. The route [`delete_memory`](../../backend/app/routers/profile.py#L54) calls [`ProfileRepo.delete_memory`](../../backend/app/databases/firebase.py#L259), also already written. It returns `False` if the note wasn't there, and the route turns that into a 404.
5. On the next chat message, the agent no longer sees the note: `build_profile_context()` reads the notes fresh on every message.

**Data passed along:** a list of `MemoryEntry` (id, section, text) out; just a note id in.

### Feature 3: Clear session
**What the user does:** in a chat, taps "Clear session" and confirms. The messages disappear. Recipes they saved from that chat stay on the Saved page; the rest are gone.

**What happens, step by step:**
1. The frontend calls `POST /chats/{id}/clear`.
2. Before the route runs, the existing [`existing_chat`](../../backend/app/deps.py#L63) dependency checks that the chat exists and belongs to this user (404 otherwise).
3. The route [`clear_chat`](../../backend/app/routers/chats.py#L108) calls [`ChatRepo.clear_chat`](../../backend/app/databases/firebase.py#L56), which does three things:
   - finds every recipe that came from this chat: a **saved** one is kept but loses its link to the chat (`chat_id` becomes empty); an **unsaved** one is deleted;
   - deletes all the chat's messages;
   - resets the chat's recipe counter to 0.
4. The route returns the emptied chat, and the frontend shows an empty session.

**Data passed along:** just the chat id in; the updated `Chat` out.

**Worth knowing:** this is why recipes were stored *next to* chats (`users/{uid}/recipes`) rather than *inside* them: a saved recipe can outlive its chat. Events are not touched, so what the app learned about the user's tastes stays.

### Feature 4: Clear history and Delete profile
**What the user does:** on the profile page, under "Data and privacy":
- "Clear history" → confirm. The app forgets what they viewed, saved, cooked and rated, and its learned tastes start from zero. The profile, memory notes and saved recipes stay.
- "Delete profile" → confirm. Everything is deleted and they're signed out. Signing in again starts at onboarding as a new user.

**What happens for Clear history:**
1. The frontend calls `DELETE /profile/activity`.
2. The route [`clear_activity`](../../backend/app/routers/profile.py#L100) calls [`EventRepo.delete_all`](../../backend/app/databases/firebase.py#L215), which deletes all of this user's events and their `user_features` document (the learned scores, which are built from the events).
3. The route answers "204 No Content": success, nothing to send back.

**What happens for Delete profile:**
1. The frontend calls `DELETE /profile`.
2. The route [`delete_profile`](../../backend/app/routers/profile.py#L115) runs three deletes, in this order:
   1. [`EventRepo.delete_all`](../../backend/app/databases/firebase.py#L215): events and learned scores (as above).
   2. [`ProfileRepo.delete_user`](../../backend/app/databases/firebase.py#L268): the user document and everything stored under it (memory notes, chats, messages, recipes).
   3. [`delete_auth_user`](../../backend/app/auth.py#L65): the Google sign-in account itself.
3. The route answers 204, and the frontend signs the user out.

**Data passed along:** only the uid, which comes from the sign-in token, never from the request.

**Worth knowing:**
- *Deleting a document doesn't delete what's under it.* In Firestore, `users/{uid}` and `users/{uid}/chats/...` are separate documents that only look nested, like a folder path. Deleting `users/{uid}` alone would leave all the chats and recipes behind, orphaned. `recursive_delete` is the library's "delete this and everything under it" (like `shutil.rmtree` versus `os.rmdir`).
- *Why the sign-in account goes last.* If something fails halfway, the user can still sign in and press the button again. Deleting the account first could leave data that nobody can sign in to delete.
- *Why `asyncio.to_thread`.* Firebase's `delete_user` is an ordinary blocking function. Called directly in an `async` route, it would pause the whole server until it returns. `to_thread` runs it on the side.
- *Cloud Run needs a permission for this.* Deleting a sign-in account is an admin action. Locally it runs as you (allowed); on Cloud Run it runs as the service account, which needs one extra role (step 8).

### Feature 5: Download my data
**What the user does:** taps "Request download"; the browser saves `food-app-export.json` with everything the app stores about them.

**What happens, step by step:**
1. The frontend calls `GET /profile/export`.
2. The route [`export_profile`](../../backend/app/routers/profile.py#L72) collects, one read after another:
   - the profile ([`get_profile`](../../backend/app/databases/firebase.py#L238)),
   - the memory notes ([`list_memories`](../../backend/app/databases/firebase.py#L250)),
   - every chat ([`list_chats`](../../backend/app/databases/firebase.py#L46), new), each with its messages ([`list_messages`](../../backend/app/databases/firebase.py#L93)),
   - every recipe ([`list_recipes`](../../backend/app/databases/firebase.py#L112) with no filter),
   - every event ([`list_events`](../../backend/app/databases/firebase.py#L188)).
3. It packs them into one `DataExport` object and returns it as JSON.
4. The frontend turns that JSON into a file and has the browser save it. (A plain download link wouldn't work: it can't carry the sign-in token.)

**Data passed along:** one big `DataExport` JSON.

### Feature 6: tweaks ("make it spicier")
**What the user does:** after getting a recipe, types "make it spicier" (or taps a tweak chip). About 40 seconds later a new recipe card appears: the same dish with more heat, plus a line saying what changed. The first card stays above it.

**The problem today:** the agent forgets everything between messages. Each message starts a fresh ADK session, so "make it spicier" arrives with no idea what "it" is.

**The fix in one sentence:** before running the agent, read the chat's recent messages from Firestore, turn them into text, and add that text to the agent's instructions, the same way the profile is already added.

**What happens, step by step** (inside [`Main.handle_message`](../../backend/app/main.py#L114), which already runs for every message):
1. **Read the conversation so far.** Load this chat's earlier messages from Firestore. This happens *before* the new message is saved, so the new message doesn't appear twice.
2. **Turn it into text.** [`render_history`](../../backend/app/chat_history.py#L32) writes the last 6 messages as "USER: …" / "ASSISTANT: …". The most recent recipe goes in full (the agent needs every ingredient and step to rewrite it); older recipes get just their title, to keep the prompt short.
3. **Hand it to the agent.** [`stream_agent`](../../backend/app/main.py#L230) puts that text in the session's state next to the profile.
4. **The agent reads it.** [`instruction()`](../../backend/app/agents/food_agent/agent.py#L43) builds the agent's instructions before every model call. It adds a "CONVERSATION SO FAR" section after the profile.
5. **The agent picks a skill.** Seeing "make it spicier" with a recipe in the conversation, it loads the new `recipe-tweaks` skill, which tells it to return a complete new version of that recipe and say what changed.
6. **Code links the versions.** If the skill used was `recipe-tweaks`, `handle_message` sets the new recipe's `parent_recipe_id` to the id of the chat's latest recipe, found by [`latest_recipe_id`](../../backend/app/chat_history.py#L19).
7. **Everything after that is unchanged:** save the recipe, log the impression, save and send the message.

**Data passed along:** Firestore messages → `ChatMessage` list → one text block → session state → the agent's instructions. Out comes a normal recipe reply, which code then stamps with `parent_recipe_id`.

**Worth knowing:**
- *Why not keep the ADK session between messages?* Firestore is the single source of truth (HANDOFF §6). Rebuilding the context from it each time means there's nothing to get out of sync. LangGraph analogy: loading `state["messages"]` from your database at the start of each run instead of using a checkpointer.
- *Why code sets `parent_recipe_id`, not the LLM.* An id the model writes could be wrong or made up (it already invented source URLs once). "A tweak always means the latest recipe" is a rule code can apply reliably.

---

## 1. Saved list + "Saved 12"
**What you write:** `RecipeSummary.from_stored` ([models/recipe.py](../../backend/app/models/recipe.py)), `ChatRepo.list_recipes` + `count_saved` ([firebase.py](../../backend/app/databases/firebase.py)), the `list_recipes` route ([routers/recipes.py](../../backend/app/routers/recipes.py)) and the `saved_count=` line in [routers/me.py](../../backend/app/routers/me.py). The docstrings have the details.

**What it's for:** the Saved page gets one list of small cards (not full recipes) and does search and filtering in the browser (the contract's decision: no full-text search in Firestore). `from_stored` is the reshaping step, kept pure so it's tested. `list_recipes` serves two screens: `?saved=true` (Saved) and `?limit=3` (Home's recent recipes).

New syntax: `firestore.FieldFilter("user_state.saved", "==", True)` (a dotted path reaches into the nested `user_state` map); `order_by("created_at", direction=firestore.Query.DESCENDING)`; `sorted(..., key=lambda r: r.user_state.saved_at, reverse=True)`.

**Check:** `uv run pytest tests/unit/test_recipe_summary.py -v` → passes. Then in `/docs` (local server, `DEV_AUTH=true`): save a recipe with `PUT /recipes/{id}/save` if none is saved. `GET /recipes?saved=true` lists it with `total_minutes` filled. `GET /recipes?limit=3` gives the 3 newest. `GET /me` shows `saved_count` matching. Unsave it and both go down by one.

## 2. Memory notes on the profile page
**What you write:** `list_memories` and `delete_memory` in [routers/profile.py](../../backend/app/routers/profile.py). Both call `ProfileRepo` methods you wrote in step 2B.

**What it's for:** HANDOFF §5 promises every note is "visible and deletable". The agent sees notes through `build_profile_context()` on every message, so deleting one here changes the next reply. No extra code needed for that.

New here: `status_code=204` + `-> None`. Success with an empty body, the usual answer to a DELETE.

**Check:** `GET /profile/memories` lists `dev-user`'s notes (tell the agent "I always cook in grams" in a chat first if there are none). `DELETE /profile/memories/{id}` → 204; the note is gone in the Firestore console under `users/dev-user/memories`. The same id again → 404.

## 3. Clear session
**What you write:** `ChatRepo.clear_chat` ([firebase.py](../../backend/app/databases/firebase.py)) and the 1-line route in [routers/chats.py](../../backend/app/routers/chats.py). The route signature now takes `chat: ExistingChat`, so the 404 is already handled before your code runs (the dependency from Slice 1).

**What it's for:** a chat is a workspace; clearing it throws away the drafts but keeps what the user chose to keep. Why recipes live outside the chat (`users/{uid}/recipes`, not under the chat) now pays off: a saved recipe only needs `chat_id` set to null to survive.

New syntax: `d.reference` is the `DocumentReference` of a streamed snapshot (so you can `.update()` / `.delete()` it while looping); `recursive_delete` ("delete this and everything under it", see feature 4 in section 0).

**Check:** in a chat with two recipes, save one, then `POST /chats/{id}/clear`. Response: the chat with `recipe_count: 0`. Console: the chat doc still exists, its `messages` subcollection is gone; the saved recipe has `chat_id: null`; the unsaved one is deleted; `users/dev-user/events` is untouched. `GET /chats/{id}` → `messages: []`.

## 4. Clear history + delete profile
**What you write:** `EventRepo.delete_all`, `ProfileRepo.delete_user` ([firebase.py](../../backend/app/databases/firebase.py)), `delete_auth_user` ([auth.py](../../backend/app/auth.py)), and the routes `clear_activity`, `delete_profile` ([routers/profile.py](../../backend/app/routers/profile.py)).

**What it's for:** the user's right to have their data forgotten. Two levels:
- **Clear history** forgets *behaviour* (events + the learned `user_features`), keeps the profile, memories and saved recipes. The buttons on recipe cards keep their state (api-contract decision).
- **Delete profile** forgets *everything*: `users/{uid}` and everything under it (profile, memories, chats, messages, recipes, events), `user_features/{uid}`, then the Firebase Auth account.

Order matters in `delete_profile`: data first, Auth account **last**. If a Firestore step fails, the user can still sign in and press the button again. The other way round would leave data nobody can sign in to delete. (Firestore has no multi-collection transaction for this; "retryable in a safe order" is the standard answer.)

**Check, clear history:** `DELETE /profile/activity` → 204. Console: `users/dev-user/events` gone, `user_features/dev-user` gone, recipes still there with their `user_state`. Tap Save on a recipe and both reappear (the log starts again).

**Check, delete profile:** do this **last** with `dev-user` (it wipes your test data). `DELETE /profile` → 204. Console: no `users/dev-user` at all (not even in italics) and no `user_features/dev-user`. `GET /me` → `profile: null`. `delete_auth_user` does nothing for `dev-user`, because it has no Auth account (`UserNotFoundError` is caught). The real Auth delete gets tested in the browser in step 7 (Firebase console → Authentication → Users: your account disappears; signing in again creates a new one and lands on onboarding).

## 5. Export
**What you write:** `ChatRepo.list_chats` ([firebase.py](../../backend/app/databases/firebase.py)) and `export_profile` ([routers/profile.py](../../backend/app/routers/profile.py)). `DataExport` now has a `memories` field ([models/export.py](../../backend/app/models/export.py)).

**What it's for:** the user's right to see what's stored (HANDOFF §9: memories and `about_me` count as personal data). It's the one endpoint that returns `Event`s over the API. The frontend turns the JSON into a file download itself (step 7), because a plain link can't carry the `Authorization` header.

**Check:** `GET /profile/export` in `/docs`. Every section is filled: profile, memories, each chat with its messages, recipes (with `generation` metadata), events.

## 6. Chat history + tweaks
Four parts. Do them in order, because each one is checkable on its own.

**a. The pure functions:** `latest_recipe_id` and `render_history` in [chat_history.py](../../backend/app/chat_history.py). **Check:** `uv run pytest tests/unit/test_chat_history.py -v` → 6 pass.

**b–d. Wiring** (TODO comments `Slice 4, step 6a–6d`):
- [main.py](../../backend/app/main.py) `handle_message`: load `earlier` + `history` **before** the user message is saved (6a); pass `history=history` (6b); after `to_message_content`, set `parent_recipe_id` when `"recipe-tweaks" in trace.skills_loaded` (6d). Import `render_history, latest_recipe_id` from `backend.app.chat_history`.
- `stream_agent`: new `history: str = ""` keyword, stored as `state["chat_history"]` (6b). The default keeps `run_agent`, scripts and tests working unchanged.
- [agent.py](../../backend/app/agents/food_agent/agent.py) `instruction()`: append the CONVERSATION SO FAR block only when the history isn't empty (6c).

**e. The skill:** create `backend/app/agents/food_agent/skills/recipe-tweaks/SKILL.md`. Copy the frontmatter shape from [recipe-creation/SKILL.md](../../backend/app/agents/food_agent/skills/recipe-creation/SKILL.md) (`name: recipe-tweaks`, `metadata.adk_additional_tools: []`). It's a prompt, which is your home ground, so here is only what it must cover:
- **description** (this is what routing reads): use it when the user wants to *change a recipe already in this conversation* ("make it spicier", "swap the chicken", "for 4 people", "no oven"). Not for a new dish ("something completely different" → recipe-creation) and not for a question about it ("can I freeze this?" → text). recipe-creation's description already points here, so the pair is symmetric.
- **procedure:** start from the latest recipe in CONVERSATION SO FAR; change only what was asked plus what that forces (quantities, timings, steps); return a **complete** recipe (every ingredient and step, never a diff); hard constraints still apply; `message` says what changed and why in 1–2 sentences; if the request is ambiguous ("make it better"), make one sensible change and say so.
- **when there's no recipe to tweak** (history has none): treat it as a new request, i.e. follow recipe-creation instead.

**Check (local server, ~2 × 40 s):** in `/docs`, `POST /chats`, then send "quick vegetarian dinner for 2", then "make it spicier" in the same chat.
- Console: the new recipe doc has `parent_recipe_id` = the first recipe's id (code only sets it when `recipe-tweaks` was loaded, so this also proves the routing). Its title and ingredients are clearly the same dish with more heat, not a new dish.
- The second reply's `message` explains the change.
- Near-miss: send "something completely different" → `recipe-creation` and `parent_recipe_id: null`.
- `uv run pytest` → the skills test still passes (it loads every skill folder).

If routing picks the wrong skill, fix the two **descriptions** first (that's what the model chooses from), not the procedures.

## 7. Frontend (Claude)
Claude writes: `/saved` (cards + client-side search and the Cooked / Under 30 min / Vegetarian / Liked filters), `/recipes/[id]` (the existing `RecipeCard`), `/profile` (memory notes with delete, data and privacy with confirm dialogs, a link to `/onboarding` for editing preferences, which it still doubles as), a "Clear session" button on the chat, and navigation links. Plus an explainer in `docs/learning/`.

**Check in the browser:** Saved shows only saved recipes and the filters narrow it; a card opens the full recipe; deleting a note removes it; "Clear session" empties the chat; "Request download" saves `food-app-export.json`; finally, with a throwaway Google account if you have one, "Delete profile" signs you out and the account disappears from Firebase console → Authentication.

## 8. Deploy
**a. One new IAM role.** `delete_user` is an admin action (unlike verifying tokens, which only needs Google's public keys). Locally it runs as you (Owner), so it works; on Cloud Run it runs as `food-app-backend@…`, which can't, and "Delete profile" would 500 *after* the Firestore data is gone. Grant "Firebase Authentication Admin":
```bash
gcloud projects add-iam-policy-binding PROJECT_ID \
  --member="serviceAccount:food-app-backend@PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/firebaseauth.admin"
```
VERIFY first that the role contains the permission: `gcloud iam roles describe roles/firebaseauth.admin | grep users.delete`. Add the role to the list in [infra/setup.sh](../../infra/setup.sh) too (line ~86), so a rebuild of the project gets it.

**b. Redeploy the backend** with the same command as [step2c-deploy.md](step2c-deploy.md). **Check:** `/health` is OK, then, once the frontend is on App Hosting (Step 2 C), repeat step 7's checks in production. The Cloud Run logs show no `PermissionDenied` on delete.
