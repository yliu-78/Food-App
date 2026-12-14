"""The user's stated profile (onboarding, Profile page) and the data-and-privacy
actions: export, clear activity history, delete everything.

See chats.py for the annotated walkthrough of how a router file is put together.
"""

from fastapi import APIRouter, HTTPException

from backend.app.auth import CurrentUser
from backend.app.errors import NOT_IMPLEMENTED, errors
from backend.app.models import DataExport, ProfileUpdate, UserProfile
from backend.app.deps import ProfileDep

# Every route's path is relative to the prefix, so "" is /profile itself.
router = APIRouter(prefix="/profile", tags=["profile"])


@router.put("", responses=errors(401))
async def put_profile(body: ProfileUpdate, uid: CurrentUser, profiles: ProfileDep) -> UserProfile:
    """Saves the user's profile: allergies, diets, tastes, kitchen, "About me".

    User: onboarding form → "Finish" creates it and takes them to chat; later,
    Profile page → "Save changes" updates it. From the next message on, the agent
    cooks for this profile.
    Frontend: keeps every field in the browser, sends them in one request, then
    goes to chat (onboarding) or shows "Saved" (profile page). Chip ids come from
    GET /vocab, so a 422 here means a frontend bug.
    Backend: writes users/{uid} (the whole profile + timestamps). Main reads it on
    every chat message and turns it into the agent's prompt.
    """
    return await profiles.put_profile(uid, body)


@router.get("/export", responses=errors(401))
def export_profile(uid: CurrentUser) -> DataExport:
    """Downloads everything the app stores about the user.

    User: Profile → Data and privacy → "Request download"; the browser saves
    food-app-export.json.
    Frontend: calls it and lets the browser save the response as a file.
    Backend: gathers the profile, memory notes, chats with messages, recipes and
    events for this uid.
    """
    # TODO: set `Content-Disposition: attachment; filename=food-app-export.json` so the browser downloads it.
    raise HTTPException(501, NOT_IMPLEMENTED)


# 204 No Content: success with an empty body, hence the `-> None` return type.
@router.delete("/activity", status_code=204, responses=errors(401))
def clear_activity(uid: CurrentUser) -> None:
    """Wipes the user's activity history (what they viewed, saved, rated, cooked).

    User: Profile → Data and privacy → "Clear history" → confirm. Saved recipes
    and the profile stay; recommendations start learning from scratch.
    Frontend: calls it and shows a confirmation; nothing on screen needs reloading.
    Backend: deletes this uid's events and user_features. 204, no body.
    """
    raise HTTPException(501, NOT_IMPLEMENTED)


@router.delete("", status_code=204, responses=errors(401))
def delete_profile(uid: CurrentUser) -> None:
    """Deletes the account and everything in it.

    User: Profile → Data and privacy → "Delete profile" → confirm. They're signed
    out; signing in again starts fresh at onboarding.
    Frontend: calls it, then signs out and returns to the sign-in screen.
    Backend: deletes users/{uid} with its memories, chats and recipes, plus events,
    features, usage, and finally the Firebase Auth user. 204, no body.
    """
    raise HTTPException(501, NOT_IMPLEMENTED)
