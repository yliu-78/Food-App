"""GET /me: the app shell's one call on load (sidebar, greeting, onboarding redirect).

See chats.py for the annotated walkthrough of how a router file is put together.
"""

from datetime import datetime, timezone

from fastapi import APIRouter

from backend.app.auth import CurrentUser
from backend.app.deps import ProfileDep, RepoDep
from backend.app.errors import errors
from backend.app.models import MeResponse, UsageInfo

# No prefix: the full path is written on the route. `tags` groups it on /docs.
router = APIRouter(tags=["me"])


@router.get("/me", responses=errors(401))
async def get_me(uid: CurrentUser, profiles: ProfileDep, repo: RepoDep) -> MeResponse:
    """App start: decides where a signed-in user lands and fills the app shell.

    User: right after "Continue with Google" (and on every page load). A new user
    lands on the onboarding form; a returning user lands in chat, with their name,
    "Saved 12" and "Recipes left today 27 / 30" in the sidebar.
    Frontend: calls this once after sign-in. `profile: null` → redirect to
    /onboarding; otherwise show the app and read the name and counts from here.
    Backend: reads users/{uid}; the email comes from the sign-in token.
    """
    return MeResponse(
        uid=uid,
        email=None,  # TODO: from the token claims
        auth_provider="google",
        profile=await profiles.get_profile(uid),  # None → frontend sends to onboarding
        usage=UsageInfo(used=0, limit=30, resets_at=datetime.now(timezone.utc)),  # TODO: Slice 5
        saved_count=await repo.count_saved(uid),  # the "Saved 12" badge in the sidebar
    )

