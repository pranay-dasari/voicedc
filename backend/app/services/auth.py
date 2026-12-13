"""Demo-grade authentication: a four-digit PIN exchanged for a signed token (spec 7)."""

from dataclasses import dataclass
from datetime import timedelta

import jwt

from app.config import Settings
from app.services.common import utcnow

TOKEN_LIFETIME = timedelta(hours=12)
_ALGORITHM = "HS256"


@dataclass(frozen=True)
class Identity:
    user_id: int
    name: str
    role: str


def issue_token(identity: Identity, settings: Settings) -> str:
    claims = {
        "sub": str(identity.user_id),
        "name": identity.name,
        "role": identity.role,
        "exp": utcnow() + TOKEN_LIFETIME,
    }
    return jwt.encode(claims, settings.app_secret.get_secret_value(), algorithm=_ALGORITHM)


def read_token(token: str, settings: Settings) -> Identity | None:
    try:
        claims = jwt.decode(
            token,
            settings.app_secret.get_secret_value(),
            algorithms=[_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
        return Identity(int(claims["sub"]), claims["name"], claims["role"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
