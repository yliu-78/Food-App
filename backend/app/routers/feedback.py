"""POST /feedback: the "I cooked it" and thumbs buttons. Each call appends an event
(the recommender's training data) and updates the recipe's RecipeUserState.

See chats.py for the annotated walkthrough of how a router file is put together.
"""

from fastapi import APIRouter, HTTPException

from backend.app.auth import CurrentUser
from backend.app.deps import EventsDep, RepoDep
from backend.app.errors import errors
from backend.app.events import record_action
from backend.app.models import FeedbackRequest, RecipeUserState

router = APIRouter(tags=["feedback"])


@router.post("/feedback", responses=errors(401, 404))
async def post_feedback(
    body: FeedbackRequest, uid: CurrentUser, repo: RepoDep, events: EventsDep
) -> RecipeUserState:
    """Records what the user thought of a recipe: 👍, 👎, "I cooked it" or a swap.

    User: the buttons on the recipe card; tapping the active one again turns it off.
    Frontend: calls it and redraws the buttons from the returned state.
    Backend: appends an event (the recommender's training data, never edited),
    updates the recipe's user_state and rebuilds user_features.

    To implement (Slice 3, step 5):
        state = await record_action(uid, body.item_id, body.type, repo, events,
                                    detail=body.detail)        # from backend.app.events
        None → raise HTTPException(404, "not_found"); else return state.
    """
    state = await record_action(
            uid=uid, 
            recipe_id=body.item_id, 
            event_type=body.type, 
            repo=repo, 
            events=events, 
            detail=body.detail
        )
    if state is None:
        raise HTTPException(404, "not_found")
    return state
