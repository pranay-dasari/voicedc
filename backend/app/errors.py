"""Every error leaves the API as {code, message}. Details stay in the server log."""

import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

logger = logging.getLogger("voicedc")


class ApiError(Exception):
    """An expected failure with a client-safe code and message."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"code": code, "message": message}, status_code=status_code)


class CatchUnhandledMiddleware(BaseHTTPMiddleware):
    """Catches unexpected errors inside the CORS layer.

    FastAPI's own `Exception` handler runs outside all user middleware, so its 500
    responses carry no CORS headers and the browser cannot read them.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        try:
            return await call_next(request)
        except Exception:
            logger.exception("Unhandled error on %s %s", request.method, request.url.path)
            return error_response(500, "internal_error", "Something went wrong. Please retry.")


async def _api_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)  # noqa: S101 - narrows the type
    return error_response(exc.status_code, exc.code, exc.message)


async def _http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, HTTPException)  # noqa: S101 - narrows the type
    status = HTTPStatus(exc.status_code)
    response = error_response(exc.status_code, status.name.lower(), status.phrase)
    response.headers.update(exc.headers or {})
    return response


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101 - narrows the type
    # Field paths only: never echo submitted values back.
    fields = sorted({".".join(str(p) for p in err["loc"]) for err in exc.errors()})
    return error_response(422, "validation_error", f"Invalid request: {', '.join(fields)}")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
