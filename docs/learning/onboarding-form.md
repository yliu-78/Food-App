# The onboarding form and the `/me` redirect

How Slice 2's frontend works: a second page, moving between pages, a form whose state lives in the browser, and how it reaches `PUT /profile`. Read [frontend-skeleton.md](frontend-skeleton.md) first. This builds on its React basics (`useState`, `useEffect`, re-rendering).

Code (written 2026-12-14):
- [frontend/app/page.tsx](../../frontend/app/page.tsx): the chat page, which now calls `GET /me` after sign-in.
- [frontend/app/onboarding/page.tsx](../../frontend/app/onboarding/page.tsx): the form.
- [frontend/components/Chip.tsx](../../frontend/components/Chip.tsx): the chip button.
- [frontend/lib/api.ts](../../frontend/lib/api.ts): `getMe`, `getVocab`, `putProfile` and the profile types.

---

## 1. The flow

```text
BROWSER: "/" (app/page.tsx)                BACKEND
1. Firebase: "user X is signed in"
2. getMe() ------------------------------> GET /me  → profiles.get_profile(uid)
   <------------------------------------- { profile: null | {...} }
3a. profile !== null → show the chat
3b. profile === null → router.replace("/onboarding")

BROWSER: "/onboarding" (app/onboarding/page.tsx)
4. Firebase: "user X is signed in"
5. Promise.all([getVocab(), getMe()]) ---> GET /vocab, GET /me   (at the same time)
6. user taps chips (state stays in the browser; no requests)
7. Finish → putProfile(body) ------------> PUT /profile → profiles.put_profile(uid, body)
8. router.replace("/") → back to step 1, which now finds a profile → chat
```

"Edit profile" in the chat header goes to the same `/onboarding` page. Because `GET /me` returns the existing profile, the form starts pre-filled, so the page also works for editing until the real Profile page (Slice 4) exists.

## 2. A second page = a new folder

Next.js's App Router maps **folders to URLs**: `app/page.tsx` is `/`, `app/onboarding/page.tsx` is `/onboarding`. There's no route table to register, a bit like FastAPI if the path came from the file location instead of `@router.get("/onboarding")`. The build output lists the routes (`pnpm build` → `○ /onboarding`).

Each page is a separate component. **Its `useState` values are lost when you leave it.** That's why the onboarding page checks sign-in and loads `/me` again itself instead of being handed them by the chat page.

## 3. Moving between pages without reloading

The app is one JavaScript program running in the tab. A full page reload would throw it away and start again (Firebase re-checks sign-in, and so on). Next.js gives two ways to change the URL **without** a reload:

| Tool | Use when | Here |
|---|---|---|
| `<Link href="/onboarding">` | The user clicks something | "Edit profile" link |
| `useRouter()` → `router.push(url)` / `router.replace(url)` | Code decides, e.g. after a request | `/me` says no profile; Finish saved |

`push` adds a browser history entry, so Back returns to the page before. `replace` swaps the current entry instead. Both redirects use `replace`: Back from the chat should not land on a form you already finished, or on a "Loading…" page that bounces you on again.

**Where the redirect runs:** in the browser, after `/me` answers. A user could type `/` in the address bar and briefly see "Loading…" before being sent on. That's fine because the redirect is a **convenience, not security**. The backend still checks the token on every request. (A guard on `POST /chats/{id}/messages` that refuses users without a profile is the optional 409 in the guide.)

## 4. The form's state

The whole form is **one object** in `useState`, shaped exactly like the `PUT /profile` body (`ProfileUpdate` in api.ts, mirroring [models/profile.py](../../backend/app/models/profile.py)):

```ts
const [form, setForm] = useState<ProfileUpdate>(EMPTY_FORM);
```

Finish then sends it more or less as it is. Like a Streamlit form, nothing is sent while the user taps around. The difference is that you hold the values yourself instead of `st.form` holding them.

**Never change state in place.** React decides whether to re-render by checking "is this a *different* object?", not by looking inside it. So `form.hard.allergens.push("peanuts")` changes the data but React never notices, and the screen doesn't update. The helpers build a copy with one part replaced instead:

```ts
setForm((f) => ({ ...f, hard: { ...f.hard, ...patch } }));
```

`{...f}` is a shallow copy, like `{**f}` in Python; later keys win, like `{**f, "hard": new_hard}`. `toggle(list, id)` returns a new list in the same way, never `.push`/`.splice`.

**Controlled inputs.** `<input value={household} onChange={(e) => setHousehold(e.target.value)} />`: the input shows what state says, and every keystroke goes through state. State is the one source of truth, like a Streamlit widget with a `key` in `session_state`. `Chip` works the same way: it has no state of its own; the page tells it whether it's selected (`tone`) and what clicking does (`onClick`).

**Why some fields are raw text until Finish.** "Something else?" is typed as `"kiwi, coconut"` but the API wants `["kiwi", "coconut"]`. Household is typed as `"4"` but the API wants `4` or `null`. Converting on every keystroke would fight the user's typing (a trailing comma would vanish), so they stay strings and `handleFinish` converts them.

## 5. The rules the form encodes

| Field | UI | Sent as |
|---|---|---|
| Allergies, diet | Multi-select chips + "None" / "No rules" | `hard.allergens`, `hard.dietary_rules` (lists of vocab ids) |
| Something else? | Text, comma-separated | `hard.other_allergens` |
| Cuisines | Tap: like → dislike → reset | `soft.cuisines` `{id: 0.5 \| -0.5}` |
| Spice, skill, time, budget | Single choice; tap again to clear | `soft.spice_tolerance`, `practical.*` (or `null`) |
| Kitchen kit | Multi-select | `practical.equipment` |
| People | Number 1–20 | `practical.household_size` |
| Anything else? | Text, max 1000 | `about_me` |

**Required food rules.** `HardConstraints` treats an empty list as "the user said None". But an untouched form also has empty lists. Two extra booleans (`allergensAnswered`, `dietsAnswered`) tell "answered: none" from "skipped"; Finish refuses until both are true. They live only in the browser, and the API never sees them.

**Labels vs ids.** Chips show `label` ("Tree nuts") and store `id` ("tree_nuts"), both from `GET /vocab`. Since the backend's `Literal` types accept exactly those ids, the form can't send an invalid one. A 422 from `PUT /profile` therefore means a frontend bug, and the error text names the field.

## 6. Loading two things at once

```ts
const [v, me] = await Promise.all([getVocab(), getMe()]);
```

A `Promise` is JavaScript's awaitable (≈ an asyncio coroutine/task). `Promise.all` is `asyncio.gather`: both requests are in flight together, and it fails if either fails. `setVocab(v)` runs **last** because the page shows the form once `vocab !== null`. Setting it last means the form never appears half-filled.

## 7. Checking it yourself

Run the backend (`cd backend; uv run uvicorn backend.app.main:app --reload`, as before) and `cd frontend; pnpm dev`, then open http://localhost:3000.

1. **New user path.** In the Firestore console, delete `users/{your uid}` (your real Google uid, not `dev-user`: the browser sends a real token). Reload `/` → you land on `/onboarding` with your Google name filled in.
2. **Required rules.** Press Finish without touching allergies → red message, no request sent.
3. **Save.** Fill in Profile A from the guide (peanuts, vegetarian, beginner, 15 min) → Finish → chat. Firestore console: `users/{uid}` now holds those fields with `created_at`/`updated_at`.
4. **Edit.** "Edit profile" → the form is pre-filled → change it → Finish.

**Where to look when it goes wrong:** browser DevTools (F12).
- **Network tab:** filter on `me`, `vocab` or `profile`. Click a request to see its status and **Payload** (exactly what Finish sent) and **Response**. A `422` response body names the rejected field.
- **Console tab:** a CORS error here usually means the backend isn't running or `CORS_ORIGINS` is wrong (PUT is already allowed in `main.py`).
- **Stuck on "Loading…"** with no error: the backend didn't answer. Check its terminal.
- The backend's own view: `/docs` → `GET /me` shows what the frontend will get.
