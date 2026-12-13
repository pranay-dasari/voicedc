"""Create local env files with random secrets. Existing files are never overwritten."""

import secrets
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
BACKEND_ENV = BACKEND / ".env"
COMPOSE_ENV = BACKEND.parent / ".env"


def main() -> int:
    present = [p for p in (BACKEND_ENV, COMPOSE_ENV) if p.exists()]
    if len(present) == 2:
        return 0
    if present:
        # The two files share the database password, so one cannot be regenerated alone.
        print(f"Only {present[0]} exists. Restore the other file or remove this one.")
        return 1

    password = secrets.token_urlsafe(24)
    template = (BACKEND / ".env.example").read_text()
    filled = template.replace("__DB_PASSWORD__", password)
    filled = filled.replace("__APP_SECRET__", secrets.token_urlsafe(48))
    for path, content in ((BACKEND_ENV, filled), (COMPOSE_ENV, f"POSTGRES_PASSWORD={password}\n")):
        path.touch(mode=0o600)
        path.write_text(content)
        print(f"created {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
