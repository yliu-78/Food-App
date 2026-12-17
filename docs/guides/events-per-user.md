# Guide: move the event log under each user

**Goal:** move the event log from the top-level `events/{event_id}` to `users/{uid}/events/{event_id}`. Nothing else changes: `user_features/{uid}`, the reducer, `features.rebuild()`, the routes and the frontend stay as they are.

**Status (2026-12-17):** code done (user), tests pass, docs updated (Claude). Still to do: §2 (delete old test data in the console) and the §4 checks against real Firestore.

---

## 0. Why

| | Before: `events/{id}` | After: `users/{uid}/events/{id}` |
|---|---|---|
| Whose event | a `uid` field you **query** for | the **path** says it (the `uid` field stays too) |
| One user's history, oldest first | `where uid ==` + sort in Python (an `order_by` would need a composite index) | `order_by("ts")` on the subcollection: no extra index |
| Last N events (for a model run in the app later) | needs the composite index | `order_by("ts", DESCENDING).limit(N)` |
| "Delete profile" | a separate query + deletes | covered by deleting `users/{uid}` recursively |
| All users at once (training export) | stream the collection | `db.collection_group("events")`: every collection named `events`, at any depth |

The **app** reads per user, and the per-user layout makes that simplest. The **training data** is a pooled table, built by exporting with a collection-group query (or the BigQuery export later). Either layout gives the same table, because each event document carries its own `uid`, `ts` and `item_features`.

**The one rule this adds:** the name `events` must only ever be used for this log. A collection-group query matches **every** collection called `events`, wherever it sits. ADK's streaming "events" never go to Firestore, so they're not affected.

---

## 1. Code: `EventRepo` in [databases/firebase.py](../../backend/app/databases/firebase.py)

The method **signatures stay the same** (`add_event(event)`, `list_events(uid)`), so no caller changes: [events.py](../../backend/app/events.py) `record_action`, [main.py](../../backend/app/main.py) (the impression in `handle_message`) and [features.py](../../backend/app/features.py) `rebuild`. The `FakeEventRepo` in [tests/unit/test_feedback_flow.py](../../backend/tests/unit/test_feedback_flow.py) already behaves like the new version (it filters by uid and sorts by `ts`), so the tests don't change either.

**a. The path helper** takes the uid, the same way `ChatRepo._recipes(uid)` does:
```python
def _events(self, uid: str):
    return self.db.collection("users").document(uid).collection("events")
```

**b. `add_event`** takes the uid from the event itself:
```python
await self._events(event.uid).document(event.event_id).set(event.model_dump())
```
Keep `uid` and `event_id` inside the stored fields as well (as now). A row in the pooled export has to stand alone.

**c. `list_events`**: the query now orders in Firestore, so the Python sort and the `FieldFilter` go:
```python
query = self._events(uid).order_by("ts")
return [Event.model_validate(d.to_dict()) async for d in query.stream()]
```
Why this needs no composite index: the query no longer filters on a field (the path already narrows it to one user). It only orders by one field, and Firestore indexes every single field automatically.

**d. Remove `FieldFilter` from the imports** if nothing else in the file uses it (`grep FieldFilter`).

**e. Docstrings:** the module docstring's layout block (line 7: `events/{event_id} … top-level`) → `users/{uid}/events/{event_id}  Event (append-only; uid also kept as a field)`. In the `EventRepo` class docstring, replace the "top-level … one collection to export" lines with: per-user path, exported across users with `collection_group("events")`. In the `list_events` docstring, drop the composite-index paragraph.

---

## 2. Old test data

The top-level `events` collection in Firestore now holds only your test events. Nothing reads it any more.

1. [Firestore console](https://console.firebase.google.com/) → `events` → ⋮ → **Delete collection**.
2. Delete `user_features/dev-user` too, so it doesn't keep scores built from the old events. The next tap rebuilds it from the new log.

No migration script needed. (If there were real users, it would be: stream the old collection, then `add_event` each event into its new path.)

---

## 3. Docs that describe the old layout

Update them in the same commit so the docs and the code never disagree:

| File | What to change |
|---|---|
| [HANDOFF.md](../../HANDOFF.md) §5 | Layers table, row 2: `Append-only users/{uid}/events`. Collections block: replace `events/{eventId}  # top-level…` with `users/{uid}/events/{eventId}  # append-only; exported across users via collection_group("events")`. Remove the line "Events stay out of the user doc (1 MiB doc cap)" or reword it: events are a subcollection, which doesn't count toward the user doc's 1 MiB. |
| [docs/progress.md](../progress.md) | Decisions: replace the row "`list_events` filters on `uid`, sorts in Python" with "Events at `users/{uid}/events`, pooled via `collection_group` \| per-user reads/deletes; same export". Log entry. |
| [learning/feedback-flow.md](../learning/feedback-flow.md) | Lines ~40–42 ("Where it lands: the **top-level**…"), ~132 and ~140 (the `where uid ==` query), ~155 (console check). |
| [guides/slice3-feedback-and-events.md](slice3-feedback-and-events.md) | The diagram (lines ~45, 60, 64), the two bullets at ~114–115 (top-level + composite index), the check at ~149 ("top-level `events` collection"). Short "changed later, see events-per-user.md" notes are enough. |

[api-contract.md](../api-contract.md) needs no change: it talks about "the user's events", not the path.

---

## 4. Checks

1. **Tests:** `cd backend; uv run pytest`. Same count passing as before (they use the fake repo).
2. **App starts:** `uv run fastapi dev app/main.py` with `DEV_AUTH=true`.
3. **A write lands in the new path:** in `/docs`, `POST /feedback` `{"item_id": "<recipe_id>", "type": "thumbs_up"}`. In the console you should see `users/dev-user/events/<id>` with `uid`, `type: thumbs_up` and `item_features` filled, and **no** new top-level `events` collection.
4. **Reads work:** `user_features/dev-user` has a fresh `rebuilt_at` and `event_count` ≥ 1. `list_events` produced that, so ordering works.
5. **Impressions:** generate a recipe. An `impression` event appears in the same subcollection.
6. **The pooled view (optional, shows the training export works):** in a scratch script:
   ```python
   rows = [d.to_dict() async for d in db.collection_group("events").stream()]
   print(len(rows), {r["uid"] for r in rows})
   ```
   An unfiltered collection-group stream needs no extra index. **Filtering** across users (e.g. `where type == …`) would need a collection-group index on that field, which is only for analytics later.

If step 3 writes to the wrong place, the cause is almost always `_events()` still being called without a uid somewhere: `grep "_events(" backend/app`.

---

## 5. Later (not part of this change; noted so Slice 4 has it)

- **"Clear activity history"** (`DELETE /profile/activity`): delete every doc in `users/{uid}/events` in batches (≤ 500 writes per batch, or `BulkWriter`), then delete `user_features/{uid}`. It only touches that user's documents, so other users are never blocked.
- **"Delete profile"** (`DELETE /profile`): `await db.recursive_delete(db.collection("users").document(uid))`. Deleting a document in Firestore does **not** delete its subcollections, so `recursive_delete` is needed. Then delete `user_features/{uid}` and `usage/…` separately (they're top-level).
- **Firestore security rules** (when `infra/firestore.rules` is written): HANDOFF §9 says users may read/write `users/{uid}/**`. With events under there, the rules must **deny client writes to `users/{uid}/events`**: the log is append-only and written only by the backend. The frontend doesn't talk to Firestore at all, so "deny everything to clients" is the simplest correct rule.

---

## Checklist
- [ ] `EventRepo._events(uid)`, `add_event`, `list_events` changed; `FieldFilter` import removed if unused; docstrings updated
- [ ] `uv run pytest` passes
- [ ] Old top-level `events` + `user_features/dev-user` deleted in the console
- [ ] `/docs` feedback tap → `users/dev-user/events/…`; `user_features` rebuilt; impression lands there too
- [ ] HANDOFF §5, progress.md (decision + log), feedback-flow.md, slice3 guide updated
- [ ] Redeploy with the next backend deploy (nothing deploy-specific changes)
