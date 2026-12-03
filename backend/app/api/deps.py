"""Shared route dependencies."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.errors import ApiError
from app.services.auth import Identity, read_token

_bearer = HTTPBearer(auto_error=False)


def current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Identity:
    identity = (
        read_token(credentials.credentials, request.app.state.settings) if credentials else None
    )
    if identity is None:
        raise ApiError(401, "unauthorized", "Please sign in.")
    return identity


def require(*roles: str) -> Callable[[Identity], Identity]:
    def check(identity: Annotated[Identity, Depends(current_user)]) -> Identity:
        if identity.role not in roles:
            raise ApiError(403, "forbidden", "Your role cannot do this.")
        return identity

    return check


User = Annotated[Identity, Depends(current_user)]
Clerk = Annotated[Identity, Depends(require("clerk"))]
