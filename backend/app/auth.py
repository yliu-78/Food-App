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
