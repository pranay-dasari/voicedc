# VoiceDC — Implementation Notes

Appended after every phase.

## Phase 0 — Inspection and plan (2026-12-03)

1. **Objective:** know what exists before touching it. Met.
2. **Tasks:** listed the tree; looked for existing code; checked the toolchain; read the whole prompt; listed ambiguities beyond §2.
3. **Files changed:** `IMPLEMENTATION_NOTES.md` (new), `PHASE0_PLAN.md` (new). No source files.
4. **Instructions followed:** nothing overwritten or deleted.
5. **Commands:** `ls -la`, `git log`, `git rev-parse --show-toplevel`, `cmp` on the two prompt files, version checks for Python, Node, npm, Docker, compose, psql, make; `lsof` on dev ports; `docker ps`, `docker images`; extension and cache listings.
6. **Tests:** none (none required).
7. **Result:** plan with every §3 row mapped to a phase.
8. **Manual validation:** pending your review of `PHASE0_PLAN.md`.
9. **Risks found:** see plan §3 and §8.
10. **Checklist:** tree listed, stack checked, ambiguities listed, plan maps to §3, nothing overwritten.

**Passed:** inspection tasks. **Failed:** nothing. **Not run:** the universal gate (`make lint/test/e2e/dev`), since no code or Makefile exists yet; `README.md` not created, as Phase 0 limits changes to the two files above.

### Findings

- Folder held only the prompt and a byte-identical copy of it.
- `voicedc/` has no git repo of its own; it falls under `/Users/pranaydasari/projects` (no commits).
- Python 3.12.13 and 3.14.3, Node 24.14.0, Docker 29.3.1 (running), Homebrew PostgreSQL 16.14 occupying port 5432.
- No `postgres:16` image locally. No Gemini/Google environment variable names in the shell.
- Live API model availability only skimmed through web search; not verified. Phase 5 does the documentation check.
- Ten decisions (D1–D10) and twenty defaults (A1–A20) are open in `PHASE0_PLAN.md`.

## Phase 1 — Foundation (2026-12-03)

Plan approved with recommended decisions D1–D10 and defaults A1–A20.

1. **Objective:** both apps start, talk to each other and to Postgres. Met.
2. **Tasks:** own git repo; `backend/` and `frontend/` scaffold; compose with PostgreSQL 16;
   pydantic-settings; `/health`, `/health/db`; CORS; `{code,message}` errors; Makefile;
   env examples; PWA manifest and service worker; theme tokens.
3. **Files:** `docker-compose.yml`, `Makefile`, `README.md`, `.gitignore`, `.claude/launch.json`,
   `backend/**`, `frontend/**`, `tests/**`.
4. **Instructions:** no credential literals in tracked config; `.env` files gitignored.
5. **Commands:** `make lint`, `make test`, `make e2e`, `docker compose up -d db`, `make dev`.
6. **Tests:** backend 7 passed: the four required (`test_health_ok`, `test_health_db_ok`,
   `test_unknown_route_404_shape`, `test_error_handler_hides_internals`) plus
   `test_health_db_down_returns_safe_503`, `test_cors_rejects_unlisted_origin`,
   `test_pg_trgm_installed`. Frontend 2 passed. Lint and type checks clean.
   `make e2e`: skipped (no Playwright tests until Phase 4).
7. **Result:** `GET /health/db` → `{"db":"ok","migration":"0001"}`. Migration up, down, up clean.
8. **Manual (built-in browser, 390×844 and 375×812):** shell loads, both services "Connected";
   database stopped → "Unavailable" and API returns a safe 503; production build registers the
   service worker, manifest and icons load, button is 48 px, no horizontal scroll; with the
   preview server stopped the shell still loaded from cache. Not tried on a physical phone.
9. **Risks / issues met:**
   - Port 5433 was taken during the phase by a PostgreSQL belonging to another local project
     (`memoory`), so the VoiceDC container could not restart. Moved to **5440** and changed the
     URL host to `127.0.0.1` so it cannot resolve to a different server on `::1`. The other
     process was not touched. This replaces the 5433 default in the Phase 0 plan.
   - Something on this machine polls `GET /api/v1/health` on port 8000 and gets 404. VoiceDC
     does not request that path. Another local app may expect port 8000.
   - FastAPI's catch-all exception handler would send 500s without CORS headers; unexpected
     errors are caught by middleware inside the CORS layer instead.
   - CORS does not cover WebSockets: Phase 5 must check `Origin` on `/ws/voice`.
10. **Checklist:** both start ✔, health green ✔, no secrets ✔, theme tokens ✔, lint clean ✔.

Choices beyond the letter of the plan: migration `0001` only enables `pg_trgm` (so `/health/db`
has a head); the Phase 2 schema will be `0002`. `app/errors.py` was added to the §4.1 layout.
TypeScript is held at 5.9 because `typescript-eslint` does not support 7.

## Phase 2 — Schema and seed data (2026-12-03)

Phase 1 approved and committed on a new branch, `build`; `main` holds only the Phase 0 commit.

1. **Objective:** the §4.4 data model exists, with constraints that reject bad states. Met, with
   the two gaps listed under risks.
2. **Tasks:** SQLAlchemy 2.0 models; migration `0002`; idempotent seed; scrypt PIN hashing.
3. **Files:** `backend/app/models/*`, `backend/alembic/versions/0002_initial_schema.py`,
   `backend/alembic/env.py`, `backend/app/seed/seed_data.py`, `backend/app/security.py`,
   `Makefile` (`seed`), `backend/.env.example` (`DEMO_PINS`), `tests/conftest.py`, `tests/db/*`,
   `tests/api/test_health.py` (expects the current migration head), `README.md`.
4. **Instructions:** `pending_qty` is generated; nothing updates `ordered_qty`. Migration DDL was
   extracted from §4.4 programmatically (comments removed).
5. **Commands:** `make migrate`, `make seed` (twice), `make lint`, `make test`, `make e2e`,
   `docker compose up -d db`, `make dev`.
6. **Tests:** backend 27 passed, including the six required (`test_pending_generated`,
   `test_no_over_dispatch_constraint`, `test_negative_qty_rejected`, `test_order_no_unique`,
   `test_idempotency_key_unique`, `test_seed_counts`), `test_pending_is_generated_not_stored_input`
   (§3), migration up/down/up on a scratch database, and a model-vs-database drift check.
   Frontend 2 passed. `make e2e` skipped (Phase 4).
   First run had 2 failures, both wrong expectations in new tests: the database rejected the
   write through a different constraint than the test named. Tests corrected, suite re-run.
7. **Result:** met.
8. **Manual (psql, dev database):** seed table as specified; 5 customers; 3 users with scrypt
   hashes; 1 billed history dispatch; version 0002. A direct over-dispatch `UPDATE` was rejected
   by `no_over_dispatch`. PWA shows both services connected, schema version 0002.
9. **Risks / gaps:**
   - `ordered_qty` immutability is an ORM guard only. Raw SQL or a bulk `update()` bypasses it.
     A database trigger would close this but goes beyond the §4.4 schema.
   - §4.4 allows a `dispatch_lines` row whose order line belongs to another order than its
     dispatch. Phase 3's commit must guarantee the match.
   - `dispatches.dispatch_date` defaults to the database's `CURRENT_DATE` (UTC). Phase 3 must set
     it explicitly in Asia/Kolkata (A12).
10. **Checklist:** migration up+down clean ✔, constraints proven by rejected writes ✔,
    seed idempotent ✔.

Choices beyond the spec: sample item names and SKUs for 1019, 1011, 1007 (A13); fixed order dates;
a billed history dispatch behind 1007 so `dispatched_qty` equals the sum of its lines;
`app/security.py` added to the layout.
