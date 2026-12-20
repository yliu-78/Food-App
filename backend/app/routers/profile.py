"""The user's stated profile (onboarding, Profile page), the memory notes, and the
data-and-privacy actions: export, clear activity history, delete everything.

See chats.py for the annotated walkthrough of how a router file is put together.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException

from backend.app.auth import CurrentUser, delete_auth_user
from backend.app.errors import errors
from backend.app.models import ChatDetail, DataExport, ProfileUpdate, UserProfile
from backend.app.models.memory import MemoryEntry
from backend.app.deps import EventsDep, ProfileDep, RepoDep, UsageDep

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


# --- Memory notes ("What the assistant remembers") ---------------------------

@router.get("/memories", responses=errors(401))
async def list_memories(uid: CurrentUser, profiles: ProfileDep) -> list[MemoryEntry]:
    """Every note the assistant saved about the user.

    User: Profile → "What the assistant remembers": one row per note ("Cooks in
    grams, not cups."), grouped under its section, each with a delete button.
    Frontend: loads it with the profile page; groups by `section` itself.
    Backend: reads users/{uid}/memories (oldest first).

    To implement (Slice 4, step 2): `return await profiles.list_memories(uid)`.
    """
    memories = await profiles.list_memories(uid=uid)
    return memories


@router.delete("/memories/{memory_id}", status_code=204, responses=errors(401, 404))
async def delete_memory(memory_id: str, uid: CurrentUser, profiles: ProfileDep) -> None:
    """Deletes one memory note.

    User: Profile → "What the assistant remembers" → the delete button on a note.
    The agent no longer sees it from the next message on.
    Frontend: calls it and removes the row.
    Backend: deletes users/{uid}/memories/{memory_id}. Unknown id → 404.

    To implement (Slice 4, step 2):
        if not await profiles.delete_memory(uid, memory_id): raise HTTPException(404, "not_found")
    (delete_memory already returns False when the note doesn't exist.)
    """
    deleted = await profiles.delete_memory(uid=uid, memory_id=memory_id)
    if not deleted:
        raise HTTPException(404, "not_found")


# --- Data and privacy ---------------------------------------------------------

@router.get("/export", responses=errors(401))
async def export_profile(
    uid: CurrentUser, profiles: ProfileDep, repo: RepoDep, events: EventsDep
) -> DataExport:
    """Downloads everything the app stores about the user.

    User: Profile → Data and privacy → "Request download"; the browser saves
    food-app-export.json.
    Frontend: fetches it (with the token), turns the JSON into a file and lets the
    browser save it under that name.
    Backend: gathers the profile, memory notes, chats with messages, recipes and
    events for this uid.

    To implement (Slice 4, step 5):
        chats = await repo.list_chats(uid)
        details = [ChatDetail(chat=c, messages=await repo.list_messages(uid, c.id)) for c in chats]
        return DataExport(exported_at=datetime.now(UTC), uid=uid, email=None,
                          profile=await profiles.get_profile(uid),
                          memories=await profiles.list_memories(uid), chats=details,
                          recipes=await repo.list_recipes(uid),
                          events=await events.list_events(uid))
    `email=None`: current_user only returns the uid (the email is in the token's
    claims; not needed for the pilot).

    To add (Slice 5, step 3c): `runs=await events.list_runs(uid)`, after adding the
    field `runs: list[AgentTrace] = []` to DataExport (models/export.py). Runs hold
    the user's own text, so the download has to include them.
    """
    profile = await profiles.get_profile(uid=uid)
    memories = await profiles.list_memories(uid=uid)
    chats = await repo.list_chats(uid=uid)
    chat_details = [
        ChatDetail(chat=c, messages=await repo.list_messages(uid, c.id)) for c in chats
    ]
    recipes = await repo.list_recipes(uid=uid)
    event_list = await events.list_events(uid=uid)

    return DataExport(
        exported_at=datetime.now(UTC),
        uid=uid,
        email=None,
        profile=profile,
        memories=memories,
        chats=chat_details,
        recipes=recipes,
        events=event_list,
    )


# 204 No Content: success with an empty body, hence the `-> None` return type.
@router.delete("/activity", status_code=204, responses=errors(401))
async def clear_activity(uid: CurrentUser, events: EventsDep) -> None:
    """Wipes the user's activity history (what they viewed, saved, rated, cooked).

    User: Profile → Data and privacy → "Clear history" → confirm. Saved recipes
    and the profile stay; recommendations start learning from scratch.
    Frontend: calls it and shows a confirmation; nothing on screen needs reloading.
    Backend: deletes this uid's events and user_features. 204, no body.

    To implement (Slice 4, step 4): `await events.delete_all(uid)`.
    The recipes' `user_state` (Saved, 👍...) is left as it is (api-contract.md).
    """
    await events.delete_all(uid)


@router.delete("", status_code=204, responses=errors(401))
async def delete_profile(uid: CurrentUser, profiles: ProfileDep, events: EventsDep,
                         usage: UsageDep) -> None:
    """Deletes the account and everything in it.

    User: Profile → Data and privacy → "Delete profile" → confirm. They're signed
    out; signing in again starts fresh at onboarding.
    Frontend: calls it, then signs out and returns to the sign-in screen.
    Backend: deletes users/{uid} with its memories, chats and recipes, plus events,
    features, usage, and finally the Firebase Auth user. 204, no body.

    To implement (Slice 4, step 4), in this order:
        await events.delete_all(uid)      # events + user_features/{uid}
        await profiles.delete_user(uid)   # users/{uid} and every subcollection
        await delete_auth_user(uid)       # the sign-in account, LAST
    Auth last: if a Firestore delete fails, the user can still sign in and press
    the button again. Auth first would leave data nobody can reach to delete.

    To add (Slice 5, step 2d): `await usage.delete_all(uid)`, before delete_auth_user.
    The daily counters live outside users/{uid}, so delete_user doesn't reach them.
    """
    await events.delete_all(uid)
    await profiles.delete_user(uid)
    await delete_auth_user(uid)
