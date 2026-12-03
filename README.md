# VoiceDC

Voice dispatch recording for warehouse clerks. Hackathon prototype; the spec is
[IMPLEMENTATION_PROMPT.md](IMPLEMENTATION_PROMPT.md).

## Status: Phase 1 (foundation)

Working: the API, PostgreSQL, health checks, and an installable PWA shell that shows whether
both are reachable.

**Not built yet:** database schema, dispatch logic, login, screens, voice, Gemini, accounts view,
export, offline queue. Playwright tests start in Phase 4.

## Requirements

Python 3.12 (3.11+), Node 22+, Docker with compose, make.

## Run

```bash
make dev
```

This creates local env files with random secrets on first run, installs dependencies, starts
PostgreSQL, applies migrations, and serves:

- PWA: http://localhost:5173
- API: http://localhost:8000 (`/health`, `/health/db`)
- PostgreSQL: `127.0.0.1:5440` (not 5432/5433, which other local servers may hold)

Service-worker behaviour only exists in the production build:

```bash
cd frontend && npm run build && npm run preview
```

## Checks

| Command | Does |
|---|---|
| `make test` | backend tests (own `voicedc_test` database) and frontend tests |
| `make lint` | ruff, mypy, tsc, eslint |
| `make check` | lint + test |
| `make e2e` | prints SKIPPED until Phase 4 |
| `make seed` | fails on purpose until Phase 2 |

## Configuration

`make env` writes `backend/.env` (from `backend/.env.example`) and `.env` (the database password
for compose). Both are gitignored. The password is stored in the database volume on first start:
if you delete the env files, also run `docker compose down -v` (this erases local data).

The frontend reads `VITE_API_BASE` (default `http://localhost:8000`). Opening the app from a phone
over the LAN is not set up yet.

## Known limitations

- `npm audit` reports 4 moderate findings in build-time tooling (`glob`/`minimatch` via
  `vite-plugin-pwa`). `npm audit --omit=dev` reports none.
- Python dependencies have minimum versions only; there is no lock file.
- App icons are placeholders.
