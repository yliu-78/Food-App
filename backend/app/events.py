"""Event logging (HANDOFF §5 layer 2): "something happened to a recipe" → one Event row.

Who logs what (Slice 3):
    Main.handle_message       impression   a recipe card was shown in chat
    GET /recipes/{id}         view         the full recipe was opened
    PUT|DELETE /recipes/{id}/save   save / unsave   } through record_action(), which also
    POST /feedback            thumbs_up/down, cooked, swap   } updates user_state + features

The pure helpers (item_features, new_event) build the row; EventRepo
(databases/firebase.py) stores it. Events are append-only: nothing here updates or
deletes one. The current button state (StoredRecipe.user_state) is only a cached
summary of the log, computed with RecipeUserState.apply().

Tests: tests/unit/test_events.py
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from backend.app import features
from backend.app.databases.firebase import ChatRepo, EventRepo
from backend.app.models import Event, Recipe, RecipeUserState, StoredRecipe
from backend.app.models.event import EventType

# `Event.source`: which system produced the item. Every recipe today comes from the
# LLM pipeline; a recommender-picked item would say "heuristic_v1" etc., so later we
# can compare how users react to each source.
SOURCE_LLM = "llm_v1"


def item_features(recipe: Recipe) -> dict[str, Any]:
    """The recipe's attributes, snapshotted into every event about it (Slice 3, step 3).

    Recipes are one-offs (nobody else will ever see this exact recipe), so the
    recommender can't learn "user likes recipe X". It learns over attributes
    ("likes thai", "dislikes coriander"), and these must be copied into the event
    because the recipe may later be deleted (Clear session) or change shape.

    Return exactly these keys:
        "cuisine_id":          recipe.cuisine_id
        "main_ingredient_ids": list(recipe.main_ingredient_ids)
        "ingredient_ids":      every `ingredient_id` in recipe.ingredients that isn't
                               None, duplicates removed, first-seen order kept
                               (tip: `list(dict.fromkeys(...))`)
        "total_minutes":       prep_minutes + cook_minutes
        "spice_level":         recipe.spice_level
        "difficulty":          recipe.difficulty
        "dietary_tags":        list(recipe.dietary_tags)

    Only plain types (str/int/list) so Firestore can store it.
    """
    ids = [i.ingredient_id for i in recipe.ingredients if i.ingredient_id is not None]
    return {
        "cuisine_id": recipe.cuisine_id,
        "main_ingredient_ids": list(recipe.main_ingredient_ids),
        "ingredient_ids": list(dict.fromkeys(ids)),  # dedupe, keep first-seen order
        "total_minutes": recipe.prep_minutes + recipe.cook_minutes,
        "spice_level": recipe.spice_level,
        "difficulty": recipe.difficulty,
        "dietary_tags": list(recipe.dietary_tags),
    }


def new_event(
    uid: str,
    event_type: EventType,
    recipe: StoredRecipe,
    *,
    request_id: str | None = None,
    source: str = SOURCE_LLM,
    position: int | None = None,
    context: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> Event:
    """Build (don't store) one Event about `recipe` (Slice 3, step 3).

    Fill in:
        event_id      uuid.uuid4().hex
        uid, type     from the arguments (`type=event_type`)
        ts            `now`, or datetime.now(UTC) if None (tests pass a fixed time)
        item_type     "recipe"
        item_id       recipe.id
        item_features item_features(recipe.recipe)   (note: .recipe, the inner Recipe)
        context       `context or {}`
        request_id, source, position   from the arguments

    The keyword-only `*` means callers must write `position=0`, not a bare 0: with
    this many optional arguments that prevents mix-ups.
    """
    return Event(
        event_id=uuid.uuid4().hex,
        uid=uid,
        ts=now or datetime.now(UTC),
        type=event_type,
        item_type="recipe",
        item_id=recipe.id,
        item_features=item_features(recipe.recipe),
        context=context or {},
        request_id=request_id,
        source=source,
        position=position,
    )


async def record_action(
    uid: str,
    recipe_id: str,
    event_type: EventType,
    repo: ChatRepo,
    events: EventRepo,
    *,
    detail: str | None = None,
) -> RecipeUserState | None:
    """One button tap on a recipe card, end to end (Slice 3, step 5).

    Used by save_recipe, unsave_recipe and post_feedback, so the three routes are
    one-liners and all follow the same order:

    1. recipe = await repo.get_recipe(uid, recipe_id). None → return None (the
       route turns that into a 404).
    2. event = new_event(uid, event_type, recipe,
                         context={"detail": detail} if detail else None)
    3. await events.add_event(event). The log is written FIRST: it is the source of
       truth, user_state is a cache of it. If writing the state (item 5) fails, a
       rebuild still sees the tap.
    4. state = recipe.user_state.apply(event_type, event.ts)
    5. Only if `state != recipe.user_state` (Pydantic models compare field by field):
         await repo.set_user_state(uid, recipe_id, state)
         await features.rebuild(uid, events)
       A repeated "save" or a "swap" changes nothing, so it skips both writes.
    6. return state

    The event is logged on EVERY call, even when nothing changed (api-contract:
    "Every call appends an event either way"). Replaying a duplicate "save" gives the
    same state, so it doesn't distort the features.

    The rebuild is awaited before the response, not run in the background: Cloud
    Run may throttle the CPU once a response is sent, and a rebuild takes
    milliseconds at pilot scale.
    """
    recipe = await repo.get_recipe(uid, recipe_id)
    if recipe is None:
        return None
    event = new_event(uid, event_type, recipe,
                      context={"detail": detail} if detail else None)
    await events.add_event(event)  # the log first: it's the truth
    state = recipe.user_state.apply(event_type, event.ts)
    if state != recipe.user_state:  # a repeat save or a swap changes nothing
        await repo.set_user_state(uid, recipe_id, state)
        await features.rebuild(uid, events)
    return state
