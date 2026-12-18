"""Who is calling? Every route except /healthz depends on `current_user`.

FastAPI runs a dependency before the route body. If the dependency raises (e.g. a
401), the route never runs, so no route has to remember to check auth itself.

How sign-in works end to end (see docs/learning/frontend-skeleton.md):
    browser: "Sign in with Google" → Firebase gives the browser an ID token (a JWT
             signed by Google, valid 1 hour, refreshed automatically by the SDK)
    browser: sends it on every request as `Authorization: Bearer <token>`
    here:    verify_id_token() checks Google's signature, the expiry, and that the
             token was issued for OUR project → returns the user's uid

DEV_AUTH=true (backend/.env, local only, NEVER on Cloud Run): a request with no
Authorization header is treated as "dev-user", so /docs and curl keep working
without signing in. A request that does send a token is always verified.
"""

import asyncio
import os
from typing import Annotated

import firebase_admin
from fastapi import Depends, Header, HTTPException
from firebase_admin import auth as fb_auth


def _firebase_app() -> firebase_admin.App:
    """Initialise firebase_admin once per process, on first use (not at import, so
    importing this module never needs credentials). Uses ADC for credentials and
    GOOGLE_CLOUD_PROJECT (from .env locally, set by Cloud Run) for the project id."""
    try:
        return firebase_admin.get_app()
    except ValueError:  # not initialised yet
        return firebase_admin.initialize_app()


def current_user(authorization: Annotated[str | None, Header()] = None) -> str:
    """Return the caller's Firebase uid, or raise 401 `unauthenticated`.

    `Header()` tells FastAPI to fill `authorization` from the `Authorization` HTTP
    header (FastAPI maps the parameter name to the header name).

    This is a plain `def`, not `async def`: FastAPI runs sync dependencies in a
    thread pool, so the first call's network fetch of Google's public keys doesn't
    block other requests. After that the keys are cached in memory.
    """
    if authorization is None:
        if os.environ.get("DEV_AUTH", "").lower() == "true":
            return "dev-user"
        raise HTTPException(401, "unauthenticated")

    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "unauthenticated")
    token = authorization.removeprefix("Bearer ")
    try:
        claims = fb_auth.verify_id_token(token, app=_firebase_app())
    except Exception:  # expired, wrong project, bad signature, malformed...
        raise HTTPException(401, "unauthenticated")
    return claims["uid"]


# Use it as a parameter type: `def get_me(uid: CurrentUser) -> MeResponse`.
CurrentUser = Annotated[str, Depends(current_user)]


async def delete_auth_user(uid: str) -> None:
    """Delete the Firebase Auth account, the last step of "Delete profile" (Slice 4, step 4).

        try:
            await asyncio.to_thread(fb_auth.delete_user, uid, app=_firebase_app())
        except fb_auth.UserNotFoundError:
            pass   # "dev-user" (DEV_AUTH) has no Auth account; a retry finds it gone

    Why `asyncio.to_thread` (add `import asyncio`): `fb_auth.delete_user` is a plain,
    blocking function that makes an HTTP call to Google. Called directly inside an
    `async def` route it would freeze the server's event loop, and every other
    request, until it returns. `to_thread` runs it in a worker thread and lets the
    route `await` it. (Same reason current_user above is a plain `def`.)

    Unlike verify_id_token (which only needs Google's PUBLIC keys), deleting a user
    is an admin action: the caller's credentials need `firebaseauth.users.delete`.
    Locally that's you (Owner). On Cloud Run it's the service account, which needs
    the "Firebase Authentication Admin" role (guide step 8).
    """
    try:
        await asyncio.to_thread(fb_auth.delete_user, uid, app=_firebase_app())
    except fb_auth.UserNotFoundError:
        pass   # "dev-user" (DEV_AUTH) has no Auth account; a retry finds it gone
