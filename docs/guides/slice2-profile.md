# Slice 2 guide: profile + onboarding

**Goal:** sign in → `GET /me`. Profile exists → chat. No profile → onboarding form → `PUT /profile` → chat. The agent then uses the profile (already wired: `Main.handle_message` loads it and `build_profile_context()` puts it in the prompt).

Field mapping: [api-contract.md](../api-contract.md) "2. Onboarding". Models: [models/profile.py](../../backend/app/models/profile.py). Run `cd backend; uv run pytest` after backend changes.

```text
BROWSER                       BACKEND                          FIRESTORE
1. Sign in with Google
2. GET /me  ----------------> get_profile(uid) --------------> users/{uid}
              <-------------- {profile: null | UserProfile}
3. null     -> onboarding form
   not null -> chat
4. Finish:
   PUT /profile ------------> put_profile(uid, form) --------> users/{uid}
5. -> chat
```

---

## 1. `ProfileRepo.put_profile` ✅
[databases/firebase.py](../../backend/app/databases/firebase.py#L84): writes the form + timestamps to `users/{uid}`. Tests: `tests/unit/databases/test_put_profile.py`.

## 2. `GET /vocab` ✅ (Claude)
The onboarding chips need `{id, label}` lists.
- New `backend/app/vocab/lists.py`: label dicts `ALLERGEN_LABELS`, `DIET_LABELS`, `EQUIPMENT_LABELS` (keys = the `Literal` values in [vocab/ids.py](../../backend/app/vocab/ids.py)) and `CUISINE_LABELS` (~40, snake_case ids). Ingredients: empty for now (onboarding doesn't use them).
- [routers/vocab.py](../../backend/app/routers/vocab.py): turn each dict into `[VocabEntry(id=k, label=v) for k, v in d.items()]`, return a `Vocab`.

**Check:** `/docs` → `GET /vocab` → five lists.

## 3. `PUT /profile`
- [deps.py](../../backend/app/deps.py): `get_profiles(request)` returns `request.app.state.profiles` (created in lifespan), and `ProfilesDep = Annotated[ProfileRepo, Depends(get_profiles)]`. Same pattern as `RepoDep`.
- [routers/profile.py](../../backend/app/routers/profile.py#L17): `async def put_profile(body: ProfileUpdate, uid: CurrentUser, profiles: ProfilesDep)` → `return await profiles.put_profile(uid, body)`.

**Check:** `/docs` → `PUT /profile` with `{"hard": {"allergens": ["peanuts"], "dietary_rules": ["vegetarian"]}}` → 200; `users/dev-user` appears in the Firestore console.

## 4. `GET /me`
[routers/me.py](../../backend/app/routers/me.py#L16): `async def get_me(uid: CurrentUser, profiles: ProfilesDep) -> MeResponse`:
- `uid`, `auth_provider="google"`, `profile=await profiles.get_profile(uid)`.
- Placeholders: `email=None`, `usage=UsageInfo(used=0, limit=30, resets_at=<now>)`, `saved_count=0`.

**Check:** `/docs` → `GET /me` → your profile from step 3. Delete `users/dev-user` in the console → `"profile": null`.

## 5. Frontend (Claude) ✅
Done 2026-12-14: [app/onboarding/page.tsx](../../frontend/app/onboarding/page.tsx), redirect in [app/page.tsx](../../frontend/app/page.tsx), "Edit profile" link (pre-filled form, for switching profiles in step 6). Explainer: [learning/onboarding-form.md](../learning/onboarding-form.md).

`lib/api.ts`: `getMe`, `getVocab`, `putProfile`. After sign-in call `GET /me`: `profile === null` → `/onboarding`, else chat. `/onboarding`: one-page form with the api-contract fields (allergens and diets required, rest optional, "Anything else?" → `about_me`), chips from `GET /vocab`; Finish → `PUT /profile` → chat. Explainer in `docs/learning/`.

## 6. Check: the profile changes the recipe
1. Profile A: peanut allergy, vegetarian, beginner, 15 min. Ask "quick dinner" → vegetarian, no peanuts, easy, ~15 min.
2. Profile B: no rules, likes Japanese, advanced, 60+ min, household 4. Same prompt → clearly different, serves 4.

Then deploy and update progress.md.

---

*Optional, not part of this slice:* a 409 on send when there's no profile (backend guard behind the frontend redirect); API tests for `/me` + `/vocab`; memory checks (progress.md Next step 6).
