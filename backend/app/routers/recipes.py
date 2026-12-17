"""Recipes the user has generated: the Saved page, Home's "Recent recipes", and
the Save / un-save button. Generation itself happens in chats.py (send_message).

See chats.py for the annotated walkthrough of how a router file is put together.
"""

from fastapi import APIRouter, HTTPException, Query

from backend.app.auth import CurrentUser
from backend.app.deps import EventsDep, RepoDep
from backend.app.errors import NOT_IMPLEMENTED, errors
from backend.app.events import new_event, record_action
from backend.app.models import Page, RecipeSummary, RecipeUserState, StoredRecipe

router = APIRouter(prefix="/recipes", tags=["recipes"])


# Parameters that aren't in the path and aren't a Pydantic model become query
# parameters: GET /recipes?saved=true&limit=3&cursor=... `Query(...)` adds
# validation; a value outside 1..100 gets an automatic 422.
@router.get("", responses=errors(401))
async def list_recipes(
    uid: CurrentUser,
    repo: RepoDep,
    saved: bool | None = None,  # None = all recipes, saved or not
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = None,  # `next_cursor` from the previous page (not used for the pilot)
) -> Page[RecipeSummary]:
    """The user's recipes as cards, newest first.

    User: the Saved page (`?saved=true`) and "Recent recipes" on Home (`?limit=3`).
    Frontend: renders a card per item; the Saved page's search and filters
    (Cooked, Under 30 min, Vegetarian, Liked) run in the browser on this list.
    Backend: reads users/{uid}/recipes as short RecipeSummary items, not full recipes.

    To implement (Slice 4, step 1):
        recipes = await repo.list_recipes(uid, saved=saved, limit=limit)
        return Page(items=[RecipeSummary.from_stored(r) for r in recipes])
    `next_cursor` stays None: no pagination for the pilot (dozens of recipes per user).
    """
    all_recipes = await repo.list_recipes(uid=uid, saved=saved, limit=limit)
    recipe_summaries = [RecipeSummary.from_stored(recipe) for recipe in all_recipes]
    # The return type is Page[RecipeSummary], so wrap the list: {"items": [...], "next_cursor": null}.
    return Page(items=recipe_summaries)


@router.get("/{recipe_id}", responses=errors(401, 404))
async def get_recipe(
    recipe_id: str, uid: CurrentUser, repo: RepoDep, events: EventsDep
) -> StoredRecipe:
    """One full recipe.

    User: Saved page → tap a card → the full recipe (ingredients, method, notes,
    sources).
    Frontend: renders the same recipe card as in chat, with its saved / cooked /
    rating state.
    Backend: reads users/{uid}/recipes/{id}, including generation metadata, and
    logs a `view` event. Unknown id → 404.

    To implement (Slice 3, step 5):
        recipe = await repo.get_recipe(uid, recipe_id)
        None → raise HTTPException(404, "not_found")
        await events.add_event(new_event(uid, "view", recipe))   # from backend.app.events
        return recipe
    A view changes no button state, so no record_action and no rebuild.
    """
    recipe = await repo.get_recipe(uid, recipe_id)
    if recipe is None:
        raise HTTPException(404, "not_found")
    await events.add_event(new_event(uid, "view", recipe))
    return recipe


# Save is modelled as a resource you PUT (create) or DELETE, rather than a toggle,
# so a retried request can't flip the state back.
@router.put("/{recipe_id}/save", responses=errors(401, 404))
async def save_recipe(
    recipe_id: str, uid: CurrentUser, repo: RepoDep, events: EventsDep
) -> RecipeUserState:
    """Saves a recipe to the user's collection.

    User: recipe card → "Save"; the button turns into "Saved" and the recipe shows
    up on the Saved page.
    Frontend: calls it and redraws the button from the returned state. Safe to
    retry: saving twice = saving once.
    Backend: logs a `save` event, marks the recipe saved (user_state), rebuilds
    user_features.

    To implement (Slice 3, step 5):
        state = await record_action(uid, recipe_id, "save", repo, events)
        None → raise HTTPException(404, "not_found"); else return state.
    """
    state = await record_action(uid, recipe_id, "save", repo, events)
    if state is None:
        raise HTTPException(404, "not_found")
    return state


@router.delete("/{recipe_id}/save", responses=errors(401, 404))
async def unsave_recipe(
    recipe_id: str, uid: CurrentUser, repo: RepoDep, events: EventsDep
) -> RecipeUserState:
    """Removes a recipe from the user's collection.

    User: recipe card → tap "Saved" again; it disappears from the Saved page (it
    stays in its chat).
    Frontend: calls it and redraws the button from the returned state.
    Backend: logs an `unsave` event, marks the recipe not saved (user_state),
    rebuilds user_features.

    To implement (Slice 3, step 5): same as save_recipe with "unsave".
    """
    state = await record_action(uid, recipe_id, "unsave", repo, events)
    if state is None:
        raise HTTPException(404, "not_found")
    return state
