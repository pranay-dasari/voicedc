# VoiceDC

Voice dispatch recording for warehouse clerks. Hackathon prototype; the spec is
[IMPLEMENTATION_PROMPT.md](IMPLEMENTATION_PROMPT.md).

## Status: Phase 3 (dispatch rules, no AI yet)

Working: the API, PostgreSQL, health checks, an installable PWA shell that shows whether
both are reachable, the database schema, demo seed data, and the whole dispatch rulebook as an
API: login, order lookup, draft, confirmation gate, idempotent save and action log.

**Not built yet:** screens, voice, Gemini, accounts view,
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
| `make migrate` | applies database migrations |
| `make seed` | inserts missing demo data; safe to re-run, does not reset anything |

## Data

Run `make seed` once after the first start.

| Order | Customer | Item | Ordered | Dispatched | Pending |
|---|---|---|---|---|---|
| 1024 | ABC Traders | M8 Flange Bolt | 60 | 0 | 60 |
| 1031 | ABC Traders | M10 Hex Nut | 25 | 0 | 25 |
| 1019 | Sample Co A | Sample Washer | 100 | 0 | 100 |
| 1011 | Sample Co B | Sample Bracket | 20 | 0 | 20 |
| 1007 | Shree Metals | Sample Clamp | 50 | 50 | 0 (closed) |

Order 1007 has one seed history dispatch, marked `billed`.

### Demo logins (demo only, public by design)

| User | PIN |
|---|---|
| clerk | 1111 |
| accounts | 2222 |
| supervisor | 3333 |

PINs come from `DEMO_PINS` and are stored as scrypt hashes. Four-digit PINs are not real
authentication, and login attempts are not rate limited.

### How partial dispatch is represented

`ordered_qty` is written once and never updated. Each dispatch appends rows to `dispatch_lines`
and increments `order_lines.dispatched_qty` inside the same transaction. `pending_qty` is a
generated column, so it cannot be set directly, and the `no_over_dispatch` check makes a negative
pending physically impossible at the database level, independent of any application bug or model
hallucination. Two partial dispatches of 30 and 20 against 100 leave two `dispatches` rows, two
`dispatch_lines` rows, `dispatched_qty = 50`, `pending_qty = 50`.

(The immutability of `ordered_qty` is
guarded in application code only; the schema does not forbid a raw SQL update.)

## API

All `/api` routes need `Authorization: Bearer <token>` from `/auth/demo-login`.

| Method | Path | Who |
|---|---|---|
| POST | `/auth/demo-login` `{name, pin}` | anyone |
| POST | `/api/sessions` | clerk |
| GET | `/api/sessions/{id}/actions` | the clerk who owns it, accounts, supervisor |
| GET | `/api/orders/search?order_ref=&customer=&item=&language=&session_id=` | signed in |
| POST | `/api/dispatch/propose` | clerk |
| POST | `/api/dispatch/{draft_id}/confirm` `{draft_hash}` | the draft's clerk |
| POST | `/api/dispatch/{draft_id}/cancel` | the draft's clerk |
| POST | `/api/dispatch/commit` | the draft's clerk |

Business outcomes come back as HTTP 200 with a `status` field (`ok`, `blocked`, `ambiguous`,
`awaiting_confirmation`, `duplicate`, …). Errors are `{code, message}`.

## How a dispatch gets saved

1. A proposal creates a **draft** and retires earlier drafts of that session. The backend writes
   the read-back sentence.
2. A human confirms: a **tap**, or a spoken approval found by the backend in its own transcript.
   HTTP callers cannot send a transcript or claim a confirmation.
3. Commit re-checks everything in one transaction. A replay returns the existing record.

Voice approval is deliberately strict: the whole utterance must be an approval ("yes",
"save it", "haan ji"), spoken after the read-back finishes. Any correction, objection or other
speech needs a fresh read-back. **No audio is involved yet**; this is tested with injected text.

## Configuration

`make env` writes `backend/.env` (from `backend/.env.example`) and `.env` (the database password
for compose). Both are gitignored. The password is stored in the database volume on first start:
if you delete the env files, also run `docker compose down -v` (this erases local data).

The frontend reads `VITE_API_BASE` (default `http://localhost:8000`). Opening the app from a phone
over the LAN is not set up yet.

## Known limitations

- Hindi, Kannada and Telugu sentences and approval words are **not reviewed by a speaker**.
- Missing-field memory is held in server memory and is lost on restart.
- The database does not stop a raw SQL update of `ordered_qty`, or a dispatch line that points
  at a different order from its dispatch. Both must be enforced by application code.
- `npm audit` reports 4 moderate findings in build-time tooling (`glob`/`minimatch` via
  `vite-plugin-pwa`). `npm audit --omit=dev` reports none.
- Python dependencies have minimum versions only; there is no lock file.
- App icons are placeholders.
