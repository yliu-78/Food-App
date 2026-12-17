# One 👍 tap, end to end (Slice 3)

How a button tap on a recipe card flows through the backend. Each part is explained in four layers: **overview** (trigger, chain, goals, files, data flow) → **inputs/outputs** → **how, in words** → **syntax**. `(step N)` = the step of [guides/slice3-feedback-and-events.md](../guides/slice3-feedback-and-events.md) where that piece is written.

Example throughout: user `u1` taps 👍 on recipe `r42` (a Thai green curry, already saved, no rating yet).

## The start: browser → route → record_action
```text
browser: 👍 tapped → POST /feedback {"item_id": "r42", "type": "thumbs_up"}
  → routers/feedback.py  post_feedback       FastAPI has filled body, uid, repo, events
  → events.py            record_action       does the work, returns the new button state
  ← post_feedback returns it → JSON → the card redraws
```
`post_feedback` (step 5b) is one call: `state = await record_action(uid, body.item_id, body.type, repo, events, detail=body.detail)`; `None` → 404. Save and Unsave call the same `record_action`, so the logic lives once.

`record_action` (step 5a, [events.py](../../backend/app/events.py)) is a **coordinator** with three jobs:

| Job | Docstring lines | Runs |
|---|---|---|
| 0. Find the recipe (`repo.get_recipe`; missing → return `None`) | 1 | every tap |
| 1. Append to the log | 2–3 | every tap |
| 2. Update the buttons | 4–5a | only if the state changed |
| 3. Update the taste scores | 5b | only if the state changed |
| Return the new state | 6 | |

---

## Job 1: append to the log
### Overview
```text
record_action
  → new_event         BUILD the Event object in memory (who, what, when, recipe attributes)
  → EventRepo.add_event   STORE it in Firestore
```
| Function | Goal | File | Step |
|---|---|---|---|
| `new_event` (+ `item_features`) | Fill in the log entry; no Firestore | [events.py](../../backend/app/events.py) | 3 |
| `add_event` | Write it to Firestore | [databases/firebase.py](../../backend/app/databases/firebase.py) `EventRepo` | 2 |

Data: the recipe from job 0 → `new_event` → an `Event` → `add_event` → `users/u1/events/{event_id}`.

Where it lands: the user's own `events` subcollection, `users/u1/events/`, one document per event. Reading one user's events is just reading that subcollection in `ts` order. All users' events can still be read in one go for a training export with `db.collection_group("events")`, which is why each event also keeps `uid` as a field. (Until 2026-12-17 events were a top-level collection; see [guides/events-per-user.md](../guides/events-per-user.md) for why they moved.)

### Inputs / outputs
| Function | In | Out |
|---|---|---|
| `new_event` | `uid`, `event_type`, the `StoredRecipe` (+ optional request_id, position, context) | an `Event` |
| `item_features` | the inner `Recipe` | a dict: cuisine, main ingredients, all ingredient ids, total minutes, spice, difficulty, diet tags |
| `add_event` | an `Event` | nothing (writes) |

### How, in words
`new_event` fills every `Event` field (fresh id, the current time, `item_type="recipe"`, a snapshot of the recipe's attributes). `add_event` writes it as a new document named by its id.

### Syntax
```python
uuid.uuid4().hex                                   # a fresh id
datetime.now(UTC)
list(dict.fromkeys(ids))                           # remove duplicates, keep order
await self._events().document(event.event_id).set(event.model_dump())
```

---

## Job 2: update the buttons
### Overview
```text
record_action
  → RecipeUserState.apply      new button state from the old one
  → compare old vs new         did anything change?
  → ChatRepo.set_user_state    if yes: save it onto the recipe
  → return the new state       → route → browser → redraw
```
| Function | Goal | File | Step |
|---|---|---|---|
| `apply` | "Buttons were like this, user tapped 👍: how should they look now?" | [models/recipe.py](../../backend/app/models/recipe.py) | 1 |
| `set_user_state` | Save the new state on the recipe so a reload shows it | [databases/firebase.py](../../backend/app/databases/firebase.py) `ChatRepo` | 2 |

Data: `recipe.user_state` (from job 0) + event type + time → `apply` → new state → `set_user_state` → `users/u1/recipes/r42` field `user_state`; the same state is returned to the browser.

### Inputs / outputs
| Function | In | Out |
|---|---|---|
| `apply` | `self` (current state), `event_type`, `ts` | a new `RecipeUserState` |
| `set_user_state` | `uid`, `recipe_id`, `state` | nothing (writes) |

### How, in words
- `apply`: check which event it is; for a button event return a copy with the changed fields; otherwise return the state unchanged.
- Compare: Pydantic objects are equal when every field is equal. Equal → skip the write.
- `set_user_state`: overwrite only the recipe document's `user_state` field.

### Syntax
```python
self.model_copy(update={"rating": "up"})   # a copy with one field changed
if state != recipe.user_state: ...
await self._recipes(uid).document(recipe_id).update({"user_state": state.model_dump()})
#   .update = only these fields; model_dump() because Firestore needs a dict
```

---

## Job 3: update the taste scores
### Overview
```text
record_action
  → features.rebuild              read the log → calculate → save
      → EventRepo.list_events     all this user's log entries
      → compute_features          entries → scores per cuisine / ingredient
          → apply (per recipe)    replay its taps → what's true now
          → item_score            points for that final state
      → EventRepo.put_features    save the scores
```
| Function | Goal | File | Step |
|---|---|---|---|
| `rebuild` | Recalculate this user's tastes from scratch | [features.py](../../backend/app/features.py) | 4 |
| `list_events` | Fetch every log entry for this user, oldest first | [databases/firebase.py](../../backend/app/databases/firebase.py) `EventRepo` | 2 |
| `compute_features` | Log → "thai 0.99, italian −0.1, rejects coriander" | [features.py](../../backend/app/features.py) | 4 |
| `item_score` | How much did the user like one recipe (saved +1, cooked +2, 👍 +1.5, 👎 −2) | [features.py](../../backend/app/features.py) | 4 |
| `put_features` | Save the scores | [databases/firebase.py](../../backend/app/databases/firebase.py) `EventRepo` | 2 |

Data: `uid` → `list_events` → `list[Event]` → `compute_features` → `UserFeatures` → `put_features` → `user_features/u1`. Nothing goes to the browser; the scores are used when the agent's prompt is built (step 7: `load_profile_context` → `features_summary` → "Liked cuisines: thai").

### Inputs / outputs
| Function | In | Out |
|---|---|---|
| `rebuild` | `uid`, `events` (EventRepo) | `UserFeatures` |
| `list_events` | `uid` | `list[Event]`, oldest first |
| `compute_features` | `uid`, events, `now` | `UserFeatures` |
| `item_score` | one recipe's final `RecipeUserState` | a number, e.g. `2.5` |
| `put_features` | `UserFeatures` | nothing (writes) |

### How, in words
- `list_events`: read `users/{uid}/events` ordered by time, turn each document into an `Event`.
- `compute_features`: group events by recipe → replay each recipe's events through `apply` from a blank state → score the final state → shrink it by age (half every 30 days) → add it to the recipe's cuisine and each main ingredient → squash totals into −1..1 → ingredients below −0.5 are "rejected".
- `item_score`: add up the points for what's true; total 0 → −0.1 (shown, no reaction).
- `put_features`: write the whole scores document, replacing the old one.
- `rebuild`: list → compute → put.

### Syntax
```python
query = self._events(uid).order_by("ts")        # users/{uid}/events
evs = [Event.model_validate(d.to_dict()) async for d in query.stream()]

by_item = defaultdict(list); by_item[e.item_id].append(e)
age_days = (now - last.ts).total_seconds() / 86400
score * 0.5 ** (age_days / HALF_LIFE_DAYS)
math.tanh(total)

await self._features().document(features.uid).set(features.model_dump())   # .set = replace
```

---

## Checking it yourself
- Firestore console after one tap: a new doc in `users/u1/events`; `user_state.rating` on `users/u1/recipes/r42`; `user_features/u1.rebuilt_at` changed.
- VS Code debugger: breakpoint in `record_action`, call `POST /feedback` from `/docs`, step through and watch `recipe.user_state` vs `state`.
