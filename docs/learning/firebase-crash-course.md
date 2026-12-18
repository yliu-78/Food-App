# Firebase and Firestore crash course

A short bit of theory, then the methods you'll actually call, in the order you meet them: client → references → writes → reads → queries → deletes → batches/transactions → Auth. Examples come from [firebase.py](../../backend/app/databases/firebase.py) and [auth.py](../../backend/app/auth.py) where possible. A one-page cheat sheet is at the end.

All Python here is the **async** API (`firestore.AsyncClient`), which is what the backend uses. The sync API has the same method names without `await`.

---

## 1. What Firebase actually is (the theory)

**Firebase** is a brand: a bundle of Google services aimed at app developers. A Firebase project **is** a Google Cloud project (same project id, same billing, same IAM). The Firebase console and the Cloud console are two windows onto the same resources.

The parts this app uses:

| Service | What it does here | Python package |
|---|---|---|
| **Firestore** | The database (every `users/{uid}/...` path) | `google-cloud-firestore` (`from google.cloud import firestore`) |
| **Firebase Auth** | Google sign-in; the browser gets an ID token, the backend checks it | `firebase-admin` (`from firebase_admin import auth`) |
| **App Hosting** | Will host the Next.js frontend (Step 2 deploy) | none (deployed via console/CLI) |

`firebase-admin` depends on `google-cloud-firestore`, which is why `pyproject.toml` only lists `firebase-admin`.

### Two kinds of SDK: client vs admin

This is the most important idea in Firebase:

| | **Client SDK** (browser, phone) | **Admin / server SDK** (our backend) |
|---|---|---|
| Who is it? | The signed-in **user** | A **service account** (on Cloud Run) or **you** (locally, via ADC) |
| Who checks permissions? | **Security rules** (`firestore.rules`) | **IAM** roles (e.g. `roles/datastore.user`); rules are **skipped** |
| Used here for | Sign-in only ([frontend/lib/firebase.ts](../../frontend/lib/firebase.ts)) | All Firestore access + token checks |

Firebase was designed so a frontend could talk to the database directly, guarded by rules. We don't do that: the frontend only talks to FastAPI, and FastAPI talks to Firestore with admin rights. So the rules file (progress "hardening" item) just has to **deny all client access**:

```
rules_version = '2';
service cloud.firestore {
  match /databases/{database}/documents {
    match /{document=**} { allow read, write: if false; }
  }
}
```

### Credentials: ADC

Neither `firestore.AsyncClient()` nor `firebase_admin.initialize_app()` is given a key. Both use **Application Default Credentials (ADC)**: a lookup order Google's libraries follow to find "who am I?":
- **Locally:** the file written by `gcloud auth application-default login` (you, as Owner).
- **On Cloud Run:** the service's service account, fetched from the metadata server automatically.

The project id comes from `GOOGLE_CLOUD_PROJECT` (your `.env` locally, set by Cloud Run in production). That's why the same code runs unchanged in both places. (See [gcp-setup-cheatsheet.md](gcp-setup-cheatsheet.md).)

---

## 2. Firestore's data model

Think of it as **nested dicts of dicts, addressed by path**:

```
users                          ← collection   (a folder of documents)
  └─ abc123                    ← document     (a dict, ≤ 1 MiB, has an id)
       ├─ hard: {...}          ← fields (maps, arrays, strings, numbers, timestamps...)
       └─ recipes              ← subcollection (a collection hanging off a document)
            └─ r9f...          ← document
```

Rules of the model:
- Paths alternate **collection / document / collection / document**: `users/abc123/recipes/r9f`.
- A **document** is a dict of fields, max 1 MiB. Each has an **id** (its last path segment). The id is *not* a field unless you store it as one (we usually don't: `model_dump(exclude={"id"})`).
- **No schema.** Firestore stores whatever dict you give it. Pydantic is our schema; the read-time validators upgrade old shapes.
- A **subcollection is independent** of its parent document. Deleting `users/abc` does **not** delete `users/abc/recipes/*`. A subcollection can even exist under a document that doesn't exist (the console shows that parent id in *italics*).
- Collections are never created or deleted explicitly: one exists while it has at least one document.

### Python ↔ Firestore types

| Python | Firestore | Comes back as |
|---|---|---|
| `str`, `bool`, `None` | string, boolean, null | same |
| `int` / `float` | integer / double | same (but aggregations like `count` return floats) |
| `datetime` (make it tz-aware: `datetime.now(UTC)`) | timestamp | `DatetimeWithNanoseconds`, a `datetime` subclass in UTC |
| `dict` (string keys only) | map | `dict` |
| `list` / `tuple` | array | `list` |
| `DocumentReference` | reference | `DocumentReference` |

`model_dump()` turns Pydantic models into exactly these types (Literals → strings, nested models → dicts), which is why we can `.set(model.model_dump())` directly.

### Indexes and cost (the two things that shape every query)

- **Every query is served from an index.** Firestore automatically keeps a single-field index for every field. Queries that combine fields (e.g. `where` on one field + `order_by` another) need a **composite index**, which you create once; until you do, the query fails with an error containing a link that creates it. This is why `list_recipes(saved=True)` sorts in Python instead.
- **You pay per document**, not per query: each document returned = 1 read, each `set`/`update` = 1 write, each delete = 1 delete. A query returning nothing still costs 1 read. Free tier: 50k reads, 20k writes, 20k deletes per day.

---

## 3. The client and references

```python
from google.cloud import firestore

db = firestore.AsyncClient()          # once per process (main.py lifespan), keeps a connection pool
```

[main.py](../../backend/app/main.py) creates it once in `lifespan` and hands it to every repo. Creating one per request would be slow.

A **reference** is just a path object. Building one does **no network call**:

```python
users = db.collection("users")                        # CollectionReference
me    = db.collection("users").document("abc123")     # DocumentReference
same  = db.document("users/abc123")                   # same thing from a path string
recs  = me.collection("recipes")                      # subcollection
new   = recs.document()                               # no id → random 20-char id, chosen locally
```

Useful attributes: `ref.id` (`"abc123"`), `ref.path` (`"users/abc123"`), `ref.parent` (the collection), `collection.parent` (the document above it, or `None`).

That's why the repos have little `_chats(uid)` / `_recipes(uid)` helpers ([firebase.py:26-33](../../backend/app/databases/firebase.py#L26-L33)): they build paths for free; only `await` touches the network.

---

## 4. Writing

All write methods live on a `DocumentReference` (except `add`).

| Method | Doc missing | Doc exists | Used in |
|---|---|---|---|
| `await ref.set(data)` | creates it | **replaces** it entirely | `create_chat`, `save_recipe`, `put_features` |
| `await ref.set(data, merge=True)` | creates it | changes only the given fields (deep-merges maps) | (rate-limit counter, Slice 5) |
| `await ref.update(data)` | raises `NotFound` | changes only the given fields | `touch_chat`, `set_user_state` |
| `await ref.create(data)` | creates it | raises `AlreadyExists` | "create only once" cases |
| `await coll.add(data)` | creates with a random id, returns `(update_time, ref)` | n/a | (we pick ids ourselves with `uuid4().hex`) |

### `update` and dotted paths

In `update`, a key with dots reaches **into** a map and changes just that leaf:

```python
await ref.update({"user_state.saved": True})             # only user_state.saved changes
await ref.update({"user_state": {"saved": True}})        # the WHOLE user_state map is replaced by {"saved": True}
```

`set(..., merge=True)` merges nested dicts instead, so `{"user_state": {"saved": True}}` there keeps the other `user_state` keys.

### Sentinels: values computed on the server

Special values you put in `set`/`update` data; Firestore computes the result itself, so two requests racing can't overwrite each other:

```python
firestore.SERVER_TIMESTAMP              # the server's clock at write time
firestore.Increment(1)                  # add to a number (touch_chat's recipe_count)
firestore.ArrayUnion(["wok"])           # add to an array if not already in it
firestore.ArrayRemove(["wok"])          # remove from an array
firestore.DELETE_FIELD                  # remove this field (update / set merge only)
```

Example from [firebase.py:82](../../backend/app/databases/firebase.py#L82): `changes["recipe_count"] = firestore.Increment(1)`. Reading the count, adding 1 in Python and writing it back would lose a count if two messages arrived at once.

---

## 5. Reading one document

```python
snap = await db.collection("users").document(uid).get()   # DocumentSnapshot
```

A **snapshot** is the document as it was at read time. A missing document still gives a snapshot (no exception):

| On the snapshot | Gives |
|---|---|
| `snap.exists` | `False` if there's no document |
| `snap.id` | the document id |
| `snap.to_dict()` | the fields as a dict (`None` if missing) |
| `snap.get("user_state.saved")` | one field, dotted path allowed; `KeyError` if absent |
| `snap.reference` | the `DocumentReference`, e.g. to `update` or `delete` it |
| `snap.create_time`, `snap.update_time` | server timestamps |

The repo pattern ([firebase.py:43-44](../../backend/app/databases/firebase.py#L43-L44)):

```python
snap = await self._chats(uid).document(chat_id).get()
return Chat(id=snap.id, **snap.to_dict()) if snap.exists else None
```

`Chat(id=..., **dict)` puts the id back, because it's stored as the document id and not as a field.

**Several documents by id in one round trip:**

```python
refs = [recs.document(i) for i in ids]
async for snap in db.get_all(refs):     # order not guaranteed; missing ones have exists=False
    ...
```

Ask for only some fields with `ref.get(field_paths=["title"])`.

---

## 6. Queries

A **query** is built from a `CollectionReference` by chaining methods. Like references, building it does **no** network call; each method returns a new query.

```python
query = (db.collection("users").document(uid).collection("recipes")
           .where(filter=firestore.FieldFilter("user_state.saved", "==", True))
           .order_by("created_at", direction=firestore.Query.DESCENDING)
           .limit(20))
```

### Running it

```python
async for d in query.stream():   # yields DocumentSnapshots one by one (preferred)
    ...
docs = await query.get()         # all at once as a list
```

`stream()` is an async generator, which is why the repos use `[X(...) async for d in query.stream()]`, an async list comprehension.

### `where`: filters

Always pass `filter=firestore.FieldFilter(field, op, value)` (the older positional `where("a", "==", 1)` still works but warns).

| Operator | Meaning |
|---|---|
| `==`, `!=`, `<`, `<=`, `>`, `>=` | comparison |
| `in` / `not-in` | value is / isn't one of a list (up to 30 values) |
| `array_contains` | array field contains this value: `("dietary_tags", "array_contains", "vegan")` |
| `array_contains_any` | array field contains any of these values (up to 30) |

- **Dotted paths** reach into maps: `"user_state.saved"`.
- Chained `.where()`s are **AND**. For **OR**: `firestore.Or([FieldFilter(...), FieldFilter(...)])` (and `firestore.And` to nest).
- Documents **without** the field never match a filter or an `order_by` on it (this includes `!=` and `not-in`).

### Ordering, limits, pagination

```python
.order_by("created_at")                                      # ascending (default)
.order_by("created_at", direction=firestore.Query.DESCENDING)
.limit(10)                                                   # the first 10
.limit_to_last(10)                                           # the last 10 (needs order_by)
.start_after({"created_at": last_seen})                      # "next page": a cursor
.start_after(last_snapshot)                                  # same, from the last doc you got
.select(["title", "created_at"])                             # only these fields (less data, same read cost)
```

Firestore has no `OFFSET n` that saves money: skipped docs are still billed. Paging = remember the last document, `start_after` it.

### Which queries need a composite index

Single-field indexes (automatic) cover: equality on one field; ordering on one field; a range (`<`, `>`) on one field ordered by that same field. You need a **composite index** when combining fields, e.g.:
- `where("a", "==", ...)` + `order_by("b")`
- `where("a", "==", ...)` + `where("b", ">", ...)`

The error is `FailedPrecondition: 400 The query requires an index. You can create it here: https://console.firebase.google.com/...`. Click it, wait a few minutes for the build. Indexes cost a little storage and write time, which is why we avoid them while data per user is small.

### Aggregations: count, sum, avg without reading the docs

```python
result = await query.count().get()      # list of lists: one inner list per aggregation call
n = int(result[0][0].value)             # value is a float; billed 1 read per 1000 docs counted
await query.sum("cook_minutes").get()
await query.avg("cook_minutes").get()
```

`count_saved` ([firebase.py:158-160](../../backend/app/databases/firebase.py#L158-L160)) is exactly this.

### Collection groups: one name, every parent

```python
db.collection_group("events")           # every collection called "events", under any document
  .where(filter=firestore.FieldFilter("type", "==", "thumbs_up"))
```

This is how the training export reads all users' `users/*/events` at once, and why the name `events` must never be reused for another collection. Collection-group queries with filters need an index with "collection group" scope (the error link offers it).

### Listing without a query

```python
async for ref in db.collection("users").list_documents():   # refs, INCLUDING italic "missing" parents
async for sub in db.collection("users").document(uid).collections():   # its subcollections
```

Handy in debugging scripts to see what's really under a user.

---

## 7. Deleting

```python
await ref.delete()                                    # one document; no error if it's already gone
await ref.update({"notes": firestore.DELETE_FIELD})   # one field
await db.recursive_delete(ref_or_collection)          # a document/collection AND everything below it
```

Firestore has **no "delete this collection" call** and **doesn't cascade**: deleting a document leaves its subcollections orphaned. `recursive_delete` is the library's helper: it lists every descendant and deletes in batches, and returns how many documents it deleted. Each deleted document is billed as a delete. That's what the Slice 4 stubs (`clear_chat`, `delete_all`, `delete_user`) use.

---

## 8. Batches and transactions (all-or-nothing)

### Batched writes: several writes, one commit

```python
batch = db.batch()
batch.set(ref_a, {...})
batch.update(ref_b, {...})
batch.delete(ref_c)
await batch.commit()        # all apply or none do; one round trip
```

Note `batch.set(...)` is **not** awaited; only `commit()` touches the network. Keep a batch to a few hundred writes. Use it when several documents must change together (e.g. "this recipe moves out of the chat and the chat's count changes").

### Transactions: read, decide, write, with no one sneaking in between

Needed for Slice 5's rate limit (HANDOFF §9: increment `usage/{uid}_{yyyymmdd}` "in a transaction before calling Gemini"). Without one, two requests could both read `29`, both decide "OK", and both write `30`.

```python
from google.cloud.firestore import async_transactional

@async_transactional
async def take_one(transaction, ref, limit: int) -> bool:
    snap = await ref.get(transaction=transaction)          # 1. reads first, through the transaction
    used = snap.get("count") if snap.exists else 0
    if used >= limit:
        return False
    transaction.set(ref, {"count": used + 1}, merge=True)  # 2. then writes (not awaited; sent at commit)
    return True

ok = await take_one(db.transaction(), db.document(f"usage/{uid}_{day}"), 30)
```

How it works: the decorator opens a transaction, runs your function, then commits. If another request changed the document in the meantime, Firestore **retries your whole function** (a few times) with fresh data. So:
- All reads before any write.
- No side effects inside (no logging "used one", no API calls): the function may run more than once.

(For this counter alone `firestore.Increment(1)` would be atomic, but it can't *check the limit first*; that "read then decide" is what needs the transaction.)

---

## 9. Firebase Auth (the `firebase_admin` side)

```python
import firebase_admin
from firebase_admin import auth as fb_auth

app = firebase_admin.initialize_app()        # once per process; ADC + GOOGLE_CLOUD_PROJECT
firebase_admin.get_app()                     # the existing one; ValueError if not initialised
```

[auth.py:26-33](../../backend/app/auth.py#L26-L33) wraps these two in `_firebase_app()` so it initialises lazily.

| Call | Does | Needs |
|---|---|---|
| `fb_auth.verify_id_token(token)` | checks signature, expiry, project; returns the **claims** dict (`claims["uid"]`, `"email"`, `"name"`...) | only Google's public keys (fetched once, cached) |
| `fb_auth.get_user(uid)` | `UserRecord`: `.email`, `.display_name`, `.photo_url`... | Auth admin permission |
| `fb_auth.delete_user(uid)` | deletes the account; `UserNotFoundError` if absent | `roles/firebaseauth.admin` on Cloud Run |
| `fb_auth.revoke_refresh_tokens(uid)` | signs the user out everywhere (after the current ID token expires) | same |
| `fb_auth.set_custom_user_claims(uid, {"pilot": True})` | extra claims in future tokens (e.g. roles) | same |

**These are all blocking (sync) functions.** In an `async def` route wrap them: `await asyncio.to_thread(fb_auth.delete_user, uid)`. Otherwise the HTTP call to Google freezes the event loop and every other request. `current_user` avoids this by being a plain `def` (FastAPI runs those in a thread pool).

### The browser side, for completeness

The frontend uses the **client** SDK only for sign-in ([frontend/lib/firebase.ts](../../frontend/lib/firebase.ts)):
- `signInWithPopup(auth, googleProvider)`: the Google popup.
- `onAuthStateChanged(auth, cb)`: "call me when the signed-in user changes" (also on page load).
- `user.getIdToken()`: the current ID token (refreshes it if older than ~1 h), sent as `Authorization: Bearer ...` by [lib/api.ts](../../frontend/lib/api.ts).
- `signOut(auth)`.

The ID token is what links the two halves: issued to the browser by Firebase, checked by `verify_id_token` on the backend.

---

## 10. Trying things and debugging

### A Firestore REPL with `await`

`python -m asyncio` starts a REPL where top-level `await` works:

```powershell
cd backend; uv run python -m asyncio
```
```python
from google.cloud import firestore
db = firestore.AsyncClient(project="<your-project-id>")     # .env isn't loaded here, so pass it
snap = await db.document("users/dev-user").get(); snap.to_dict()
[d.id async for d in db.collection("users").document("dev-user").collection("recipes").stream()]
[c.id async for c in db.document("users/dev-user").collections()]
```

Writes here hit the real database: stick to reads, or use a throwaway uid like `scratch-user`.

### Where to look

- **Firebase console → Firestore → Data:** browse paths, edit/delete fields by hand. Italic ids = "no document here, but subcollections below".
- **Firestore → Indexes:** composite indexes and their build status.
- **Firestore → Usage:** reads/writes/deletes per day (spot a loop reading too much).
- **Cloud console → Logs Explorer:** errors from Cloud Run, including Firestore exceptions.

### Errors you'll meet

| Error | Usual cause |
|---|---|
| `NotFound: 404 No document to update` | `update()` on a missing doc: check `exists` first, or use `set(merge=True)` |
| `AlreadyExists: 409` | `create()` on an existing doc |
| `FailedPrecondition: 400 The query requires an index` | composite index needed: follow the link, or filter/sort in Python |
| `PermissionDenied: 403` | ADC is a different account/project, or the Cloud Run SA lacks `roles/datastore.user` |
| `DefaultCredentialsError` | no ADC locally: `gcloud auth application-default login` |
| SSL / `CERTIFICATE_VERIFY_FAILED` / hangs | Norton intercepting TLS: CA bundle, see [gcp-setup-cheatsheet.md](gcp-setup-cheatsheet.md) |
| `TypeError` from `Model(**snap.to_dict())` | `to_dict()` was `None` (doc missing) or the stored shape is old: check `exists`, add a `mode="before"` validator |
| `ValueError: The default Firebase app does not exist` | `firebase_admin` used before `initialize_app()`: go through `_firebase_app()` |

### Limits worth knowing

- Document ≤ 1 MiB (why events and memories are subcollections, not arrays on `users/{uid}`).
- About 1 sustained write per second **per document**: fine for a user's own doc, bad for a global counter.
- `in` / `array_contains_any` ≤ 30 values.
- Map keys must be strings (a `dict[int, ...]` from Python fails on write).

(Optional, not set up: the **Firestore emulator** runs a local fake database via the Firebase CLI (`firebase emulators:start --only firestore`, needs Node + Java); setting `FIRESTORE_EMULATOR_HOST=localhost:8080` points the Python client at it instead of production.)

---

## Cheat sheet

```python
from google.cloud import firestore
db = firestore.AsyncClient()

# references (no network)
ref  = db.collection("users").document(uid).collection("recipes").document(rid)
ref  = db.document(f"users/{uid}/recipes/{rid}")
coll = db.collection("users").document(uid).collection("recipes")

# write
await ref.set(data)                           # create or replace
await ref.set(data, merge=True)               # create or merge
await ref.update({"a.b": 1})                  # change fields; NotFound if missing
await ref.create(data)                        # AlreadyExists if present
_, new_ref = await coll.add(data)             # random id
firestore.Increment(1) / SERVER_TIMESTAMP / ArrayUnion([..]) / ArrayRemove([..]) / DELETE_FIELD

# read one
snap = await ref.get()
snap.exists, snap.id, snap.to_dict(), snap.get("a.b"), snap.reference

# query
q = (coll.where(filter=firestore.FieldFilter("f", "==", v))
         .order_by("created_at", direction=firestore.Query.DESCENDING)
         .limit(10))
[d async for d in q.stream()]
(await q.count().get())[0][0].value
db.collection_group("events")

# delete
await ref.delete()
await db.recursive_delete(ref_or_coll)

# atomic
batch = db.batch(); batch.set(r, d); batch.update(r, d); batch.delete(r); await batch.commit()
@firestore.async_transactional
async def f(tx, ref): snap = await ref.get(transaction=tx); tx.update(ref, {...})
await f(db.transaction(), ref)

# auth (sync → asyncio.to_thread in async code)
from firebase_admin import auth as fb_auth
fb_auth.verify_id_token(token)["uid"]; fb_auth.get_user(uid); fb_auth.delete_user(uid)
```
