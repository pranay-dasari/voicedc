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

## Phase 3 — Business logic (2026-12-03)

Phase 2 approved and committed on `build`. No `ordered_qty` trigger added.

1. **Objective:** the dispatch rulebook works with no Gemini involvement. Met at service and
   HTTP level.
2. **Tasks:** lookup; propose / tap confirm / cancel / commit; confirmation gate; idempotency;
   action log; backend read-back in en/hi/kn/te; demo login; session and action endpoints (A1).
3. **Files:** `backend/app/services/*`, `backend/app/api/{auth,sessions,orders,dispatch,deps}.py`,
   `backend/app/schemas/requests.py`, `backend/app/main.py`, `backend/pyproject.toml` (PyJWT),
   `tests/{unit,integration,api}/*`, `tests/support.py`, `tests/conftest.py`, `README.md`.
4. **Instructions:** read-back only from the backend; one canonical hash serialisation;
   `SELECT … FOR UPDATE` on draft, order and order line.
5. **Commands:** `make lint`, `make test`, `make e2e`, `make dev`, `curl` walk-through.
6. **Tests:** backend 172 passed; frontend 2 passed; concurrency tests repeated 3 more times,
   all passed. `make e2e` skipped (Phase 4). Scenarios 1–10, 13 and 18 pass at
   service level, and 1–10, 13, 18 through HTTP. Voice confirmation is covered at service level
   with injected text only; HTTP tests confirm by tap. Scenario 8 over HTTP only proves a request
   without an order is refused and writes nothing; keeping the quantity is tested on the intake
   service, which Phase 6 connects to the conversation.
7. **Result:** met (≥ 20 tests; scenario 18 passes).
8. **Manual:** `curl` transcript below. The scenarios have **not** been walked through by a person
   yet. The dev database was reset to the clean seed afterwards (`alembic downgrade 0001`,
   `make seed`).
9. **Risks / limits:**
   - The gate has never seen real speech. Timing, echo and native-script transcription must be
     re-tested in Phases 5 and 6; it may reject genuine approvals.
   - If the connection drops during the database commit itself the outcome is unknown; the error
     says the save "did not complete" and a retry is safe because of the idempotency key.
   - Action-log write failures are logged server-side and do not undo or fail a save, so the
     audit trail can have a gap in that case.
   - No login rate limit; four-digit demo PINs.
10. **Checklist:** every business rule tested without AI ✔, concurrency test passes ✔, action
    log rows written with latency ✔ (read-back rows have none until audio exists).

### Interpretations to check
- Gate is stricter than D1 in two ways: speech over the read-back that is not an approval (for
  example a correction) also blocks, and a lone trailing "save" within 1.5 s of playback ending
  is treated as echo. The 20 s window is measured from the end of the read-back.
- `ravuru` and `aagidhe` left out of the approval words (D5). Added `nope`, `never`, `cancel`,
  `illa`, `kaadu` and native-script forms to the negatives.
- Approximate lookups (near order number, near customer name, number and name disagreeing) are
  always offered as choices, never selected.
- A blocked proposal also retires the earlier draft.
- Only the `clerk` role can record dispatches.
- HTTP `idempotency_key` on commit must match the draft's key, else `idempotency_key_mismatch`.
- Responses are plain dicts (the Phase 5 tool results), not pydantic response models.

### `curl` transcript (ids shortened, token not shown)

```text
$ curl -X POST /api/sessions -d '{}'
{"session_id":"a058b351…","mode":"mock"}

$ curl -X GET /api/orders/search?customer=ABC%20Traders&session_id=a058b351…
{"status":"ambiguous","reason":"multiple_matches","choices":[{"n":1,"order_line_id":1,"order_no":"1024","customer":"ABC Traders","item":"M8 Flange Bolt","ordered_qty":60,"pending_qty":60,"unit":"pieces"},{"n":2,"order_line_id":2,"order_no":"1031","customer":"ABC Traders","item":"M10 Hex Nut","ordered_qty":25,"pending_qty":25,"unit":"pieces"}],"read_back":"I found 2 matching orders: order 1024, ABC Traders, with 60 pending, or order 1031, ABC Traders, with 25 pending. Which one?"}

$ curl -X GET /api/orders/search?order_ref=9999&session_id=a058b351…
{"status":"not_found","reason":"not_found","choices":[],"read_back":"I could not find that order. Please repeat or spell the order number or customer name."}

$ curl -X GET /api/orders/search?order_ref=1011&session_id=a058b351…
{"status":"found","reason":null,"choices":[{"n":1,"order_line_id":4,"order_no":"1011","customer":"Sample Co B","item":"Sample Bracket","ordered_qty":20,"pending_qty":20,"unit":"pieces"}],"read_back":"Order 1011. Sample Co B."}

$ curl -X POST /api/dispatch/propose -d '{"session_id":"a058b351…","order_line_id":4,"quantity":40}'
{"status":"blocked","reason":"quantity_exceeds_pending","order_no":"1011","max_allowed":20,"pending_qty":20,"read_back":"Only 20 pieces are pending on order 1011. Shall I record 20?"}

$ curl -X POST /api/dispatch/propose -d '{"session_id":"a058b351…","order_line_id":1,"quantity":40,"note":"Balance planned for tomorrow"}'
{"status":"ok","draft_id":"ac49fd44…","draft_hash":"sha256:7367ad08…","idempotency_key":"a058b351…-ac49fd44…-v1","order_no":"1024","customer":"ABC Traders","item":"M8 Flange Bolt","order_line_id":1,"unit":"pieces","ordered_qty":60,"already_dispatched":0,"pending_qty":60,"dispatch_now":40,"pending_after":20,"vehicle_no":null,"dispatch_date":"2026-12-03","note":"Balance planned for tomorrow","language":"en","read_back":"Order 1024, ABC Traders. 40 of 60. 20 pending. Save?","similar_recent":false,"expires_at":"2026-12-03T17:57:23Z","is_mock":true}

$ curl -X POST /api/dispatch/commit -d '{"draft_id":"ac49fd44…","draft_hash":"sha256:7367ad08…"}'
{"status":"awaiting_confirmation","reason":"no_read_back"}

$ curl -X POST /api/dispatch/propose -d '{"session_id":"a058b351…","order_line_id":1,"quantity":38,"note":"Balance planned for tomorrow"}'
{"status":"ok","draft_id":"054108e1…","draft_hash":"sha256:7c7212a2…","idempotency_key":"a058b351…-054108e1…-v1","order_no":"1024","customer":"ABC Traders","item":"M8 Flange Bolt","order_line_id":1,"unit":"pieces","ordered_qty":60,"already_dispatched":0,"pending_qty":60,"dispatch_now":38,"pending_after":22,"vehicle_no":null,"dispatch_date":"2026-12-03","note":"Balance planned for tomorrow","language":"en","read_back":"Order 1024, ABC Traders. 38 of 60. 22 pending. Save?","similar_recent":false,"expires_at":"2026-12-03T17:57:23Z","is_mock":true}

$ curl -X POST /api/dispatch/ac49fd44…/confirm -d '{"draft_hash":"sha256:7367ad08…"}'
{"status":"draft_cancelled"}

$ curl -X POST /api/dispatch/054108e1…/confirm -d '{"draft_hash":"sha256:7c7212a2…"}'
{"status":"confirmed","draft_id":"054108e1…","confirmed_via":"tap"}

$ curl -X POST /api/dispatch/commit -d '{"draft_id":"054108e1…","draft_hash":"sha256:7c7212a2…"}'
{"status":"saved","dispatch_id":2,"order_no":"1024","dispatched_qty":38,"pending_qty":22,"billing_status":"to_bill","confirmed_via":"tap","committed_at":"2026-12-03T17:52:23Z","language":"en","is_mock":true}

$ curl -X POST /api/dispatch/commit -d '{"draft_id":"054108e1…","draft_hash":"sha256:7c7212a2…"}'
{"status":"duplicate","dispatch_id":2,"order_no":"1024","dispatched_qty":38,"pending_qty":22,"billing_status":"to_bill","language":"en","is_mock":true}

# action log
1 2026-12-03T17:52:23Z backend lookup_order ambiguous 5ms MOCK
2 2026-12-03T17:52:23Z backend lookup_order not_found 7ms MOCK
3 2026-12-03T17:52:23Z backend lookup_order found 2ms MOCK
4 2026-12-03T17:52:23Z backend validate quantity_exceeds_pending 3ms MOCK
5 2026-12-03T17:52:23Z backend propose_dispatch blocked 11ms MOCK
6 2026-12-03T17:52:23Z backend validate ok 5ms MOCK
7 2026-12-03T17:52:23Z backend propose_dispatch ok 17ms MOCK
8 2026-12-03T17:52:23Z backend read_back  - MOCK
9 2026-12-03T17:52:23Z backend commit_dispatch awaiting_confirmation 9ms MOCK
10 2026-12-03T17:52:23Z backend validate ok 2ms MOCK
11 2026-12-03T17:52:23Z backend propose_dispatch ok 7ms MOCK
12 2026-12-03T17:52:23Z backend read_back  - MOCK
13 2026-12-03T17:52:23Z clerk confirm draft_cancelled 5ms MOCK
14 2026-12-03T17:52:23Z clerk confirm confirmed 7ms MOCK
15 2026-12-03T17:52:23Z backend commit_dispatch saved 22ms MOCK
16 2026-12-03T17:52:23Z backend commit_dispatch duplicate 11ms MOCK
```

## Phase 4 — Core frontend (2026-12-03)

Phase 3 approved and committed on `build`. Playwright's headless Chromium (about 206 MB on disk,
plus FFmpeg about 3 MB) was downloaded from `cdn.playwright.dev` into
`~/Library/Caches/ms-playwright`.

1. **Objective:** the §1.7 screens work end to end against the Phase 3 API with typed input.
2. **Tasks:** login; session screen (session control, status chip, transcript, action log with
   ms, timer); confirm screen; blocked / ambiguous / missing-field / success / failure /
   loading / empty states; History; typed search → pick line → quantity (D8); dev state switcher.
3. **Files:** `frontend/src/{screens,components,dev}/*`,
   `frontend/src/lib/{api,types,storage}.ts`, `frontend/src/{App,main}.tsx`, `frontend/e2e/*`,
   `frontend/playwright.config.ts`, frontend package and tool configs,
   `backend/app/api/accounts.py`, `backend/app/main.py`, `backend/scripts/e2e_server.py`,
   `tests/api/test_history.py`, `Makefile`, `README.md`. Removed `StatusRow.tsx` and
   `tests/e2e/.gitkeep`.
4. **Instructions:** mobile first, §4.7 tokens, every state reachable from the switcher.
5. **Commands:** `make lint`, `make test`, `make e2e`, `make dev`, production build.
6. **Tests:** backend 175 passed; frontend 9 passed (`DraftCard`, `ActionLog`, `OrderPicker`,
   app); Playwright 8 passed: `e2e_typed_happy_path` (includes the 48 px target check on entry
   and confirm), `e2e_confirm_screen_matches_draft`, `e2e_blocked_state`, `e2e_ambiguous_pick`,
   `e2e_cancel`, correct-then-save, missing/unknown keeps the quantity, failed save retries.
7. **Result:** met (the four named e2e tests are green at 390×844).
8. **Manual:** walked by Claude by typing in the built-in browser at 390×844, then checked in the
   database. Not yet walked by a person, and not on a real phone.

   | Scenario | Typed | Seen |
   |---|---|---|
   | 5 two matches | ABC Traders, 5 | 1024 and 1031 offered; picked 1031; confirm 5 of 25 |
   | 10 cancel | Cancel on that draft | "Cancelled. Nothing was saved.", empty form, no new row |
   | 7 over pending | 1011, 40 | blocked, "Only 20 pieces are pending", offers Use 20; no row |
   | 2 partial | 1019, 40 | pending 60; saved; History shows it as To bill, MOCK |
   | 1 completes order | 1024, 20 (setup), then 40 | already dispatched 20, pending 0; order `closed` |

   Missing-field, failure, loading, empty history and the voice layouts were viewed through the
   switcher. A tab opened afterwards on those previews logged no console errors; the older tab
   held Vite hot-reload errors (503, connection refused). The API log showed no errors. The dev
   database was then reset to the clean seed.

   **Against §1.7:** the header, session control, status chip, timer, action log, confirm
   figures, quoted line, green save bar and Correct / Cancel are present. Differences:
   - The real app says "Tap to save" and "Read-back (text only, not spoken yet)", and never shows
     "Listening…", because there is no audio. The deck wording exists in the voice layout previews.
   - No live partial transcript and no "Extract fields" row in the real app: nothing is heard or
     extracted. The preview shows that row with made-up timings.
   - The quoted sentence is the backend template (D4), "Order 1024, ABC Traders. 40 of 60. 20
     pending. Save?", not the deck's shorter "40 pieces, 20 pending. Save?".
   - With the typed form on screen, the action log is below the fold at 390×844. Revisit when
     voice replaces the form as the main input.
   - No language chip yet.
9. **Risks / limits:**
   - Scenario 8 keeps the typed fields in the browser; the server-side intake memory is still
     not wired to HTTP (Phase 6).
   - Lookup responses carry no `is_mock` field; Phase 5 requires it on every response.
   - The 48 px check covers the entry and confirm screens only.
10. **Checklist:** all 7 UI states ✔, matches deck ✔ with the differences above, typed path
    works ✔, 48 px targets ✔ on entry and confirm.

### Deviations to check
- `GET /api/dispatches` (history list only) was added now; filters, unbilled and detail stay in
  Phase 7.
- Playwright specs live in `frontend/e2e`, not `tests/e2e` (§4.1), so Node can resolve modules.
- `accounts` and `supervisor` see only History.
