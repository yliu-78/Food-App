"""Error responses for the OpenAPI docs (see "Errors" in docs/api-contract.md).

`errors(401, 404)` builds a route's `responses=` dict, so /docs and the generated
TypeScript types know those status codes return an ErrorResponse body.

By default FastAPI's HTTPException returns `{"detail": ...}`, not ErrorResponse. The
handlers below (Slice 5, step 2e) make real errors match this shape.
"""

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.app.models import ErrorResponse

_DESCRIPTIONS = {
    401: "`unauthenticated`: missing or invalid Firebase ID token",
    404: "`not_found`: unknown id, or an id belonging to another user",
    429: "`rate_limited`: daily generation limit reached; `retry_after_seconds` is set",
    502: "`generation_failed`: Gemini error or timeout",
}


def errors(*codes: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse, "description": _DESCRIPTIONS[code]} for code in codes}


NOT_IMPLEMENTED = "Not implemented"


def not_implemented() -> None:
    """Stub dependency for streaming routes. A dependency runs before the stream
    opens, so this still returns a real 501. Raising inside the generator would be
    too late, because the 200 status line has already been sent by then."""
    raise HTTPException(501, NOT_IMPLEMENTED)


# --- Every error in the same shape (Slice 5, feature 4) -----------------------

async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Turns any `raise HTTPException(...)` into our ErrorResponse shape (Slice 5, step 2e).

    Goal: the frontend reads `code` to tell "limit reached" from "not found".
    Called by: FastAPI, whenever a route or dependency raises an HTTPException, and
    for unknown URLs. Like an `except` around every route.

    In:  request  the request that failed (FastAPI always passes it; not needed here)
         exc      the error: `.status_code`, `.detail` (the text) and `.headers`
                  (a dict, or None)
    Out: a JSONResponse with the same status code and an ErrorResponse as its body:
           code                 from the status: 401 "unauthenticated", 404 "not_found",
                                429 "rate_limited", anything else "error"
           message              exc.detail
           retry_after_seconds  the "Retry-After" header as an int; None without one

    What to do: build the ErrorResponse and pass its `.model_dump()` to JSONResponse
    as `content`. Pass `headers=exc.headers` on too, or Retry-After gets lost.
    """
    raise NotImplementedError("Slice 5, step 2e")


async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Same shape for a request body that doesn't fit the model (Slice 5, step 2e).

    Goal: an empty or too long message gives the frontend the usual error shape.
    Called by: FastAPI, when Pydantic rejects the request before the route runs.

    In:  request  not needed here
         exc      Pydantic's complaints, in `exc.errors()`
    Out: a JSONResponse with status 422 and an ErrorResponse: code "validation_error"
         and a fixed, general message.

    Don't send `exc.errors()` back as it is: it quotes what the user typed. The field
    names alone (each error's "loc") are fine if you want them in the message.
    """
    raise NotImplementedError("Slice 5, step 2e")


def install_error_handlers(app: FastAPI) -> None:
    """Tells FastAPI to use the two handlers above (Slice 5, step 2e).

    Goal: without this they exist but never run.
    Called by: main.py, once at import, right after `app = FastAPI(...)`. Add that
    call yourself once both handlers work.

    In:  app, the FastAPI application.
    Out: nothing; it changes `app`.

    What to do: `app.add_exception_handler(<exception class>, <handler>)`, twice:
    StarletteHTTPException → http_error, RequestValidationError → validation_error.
    Use Starlette's class, not FastAPI's: it's the parent, so it also catches the
    404 for an unknown URL, which Starlette raises itself.
    """
    raise NotImplementedError("Slice 5, step 2e")
