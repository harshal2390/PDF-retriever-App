"""One error format for the whole API (D-014): {"detail": "...", "fields"?: {...}}.

- Services raise AppError(status, detail) for expected problems (409 email taken, 404 ...).
- FastAPI's own errors (404 unknown route, 405 ...) keep their status but get the same shape.
- Validation errors (422) list a readable message per field, so the frontend can show it
  under the input.
- Anything unexpected becomes a 500 with a generic message; the real error goes to the log
  only, so internals never leak to the user.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("documind")


class AppError(Exception):
    """An expected error with a status code and a message the user can read."""

    def __init__(self, status_code: int, detail: str, fields: dict[str, str] | None = None):
        self.status_code = status_code
        self.detail = detail
        self.fields = fields


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        body: dict = {"detail": exc.detail}
        if exc.fields:
            body["fields"] = exc.fields
        # 401 must say how to authenticate (HTTP standard).
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        return JSONResponse(status_code=exc.status_code, content=body, headers=headers)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return JSONResponse(status_code=exc.status_code, content={"detail": detail})

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields: dict[str, str] = {}
        for error in exc.errors():
            # loc looks like ("body", "email"); keep the field name only.
            location = [str(part) for part in error["loc"] if part not in ("body", "query", "path")]
            name = ".".join(location) or "request"
            # pydantic prefixes custom messages with "Value error, "; users don't need that.
            fields.setdefault(name, str(error["msg"]).removeprefix("Value error, "))
        return JSONResponse(
            status_code=422,
            content={"detail": "Please check the highlighted fields", "fields": fields},
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unexpected error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Something went wrong. Please try again."})
