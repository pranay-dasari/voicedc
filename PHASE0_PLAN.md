# VoiceDC — Phase 0: Inspection and Plan

Date: 2026-12-03. No application code was written. Nothing was overwritten or deleted.

**Review order:** §3 (blocking decisions) first, then §4, then the rest.

---

## 1. What exists

```
voicedc/
├─ IMPLEMENTATION_PROMPT.md                 60,469 bytes
└─ VoiceDC_Claude_Code_Master_Prompt_1.md   60,469 bytes (byte-identical copy, checked with cmp)
```

- No application code, `package.json`, `pyproject.toml` or lockfiles. There is nothing to map onto the §4.1 layout; Phase 1 scaffolds from empty.
- The duplicate prompt file is left in place. Suggest deleting it or ignoring it in git so the two cannot drift. Your call.
- The pitch deck is not in the repo. §1 of the prompt is treated as the only spec.
- **`voicedc/` is not its own git repository.** It sits inside the repo rooted at `/Users/pranaydasari/projects`, which has no commits, no remote shown, and many unrelated projects untracked beside it. Committing from there risks mixing projects. Recommendation: `git init` inside `voicedc/` as the first act of Phase 1 and commit the prompt and these two files (Appendix A step 1).

## 2. Environment and stack feasibility

| Need | Found | Verdict |
|---|---|---|
| Python 3.11+ | `python3` is 3.14.3; `python3.12` is 3.12.13 | OK. Build the venv with **3.12**, to avoid wheel gaps on 3.14 |
| Node 20+ | 24.14.0, npm 11.9.0 | OK |
| Docker + compose | 29.3.1, compose v5.1.1, daemon running, 8.2 GB RAM | OK |
| PostgreSQL 16 | `postgres:16` image **not** present (only 17). Homebrew PostgreSQL 16.14 is installed, running, and has `pg_trgm` | OK, see port clash |
| Port 5432 | **Taken** by Homebrew Postgres. 55432 and 6379 are taken by `trend-radar` containers | Map the VoiceDC container to **host port 5433** (changes the Appendix B `DATABASE_URL`) |
| Ports 8000, 5173 | Nothing listening on the host | OK |
| Make | GNU Make 3.81 | OK, keep the Makefile free of newer features |
| Playwright browsers | No standard browser install seen in the cache | Download needed in Phase 4 |
| ffmpeg | Not installed | Needed only if Phase 9 audio fixtures need conversion |
| `GEMINI_API_KEY` | No Gemini/Google variable names in the shell environment | Needed before Phase 5. `gcloud` is installed |
| Disk | 19 GB free (91% used) | Enough, not generous |

Phase 1 will download Python packages, npm packages and the `postgres:16` image.

### Early note on the Live API (not verified; Phase 5 still does the real check)

A quick web search (summaries only, ai.google.dev not opened) suggests:
- `gemini-3.8-live` is listed as generally available in [Google Cloud's Live API overview](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/live-api), consistent with the deck.
- The older `gemini-live-2.5-flash-native-audio` is listed with a [retirement date of 13 Dec 2026](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/2-5-flash-live-api). Do not fall back to it.
- Model IDs and auth can differ between the Gemini Developer API (API key) and Agent Platform (Google Cloud credentials). The prompt assumes an API key; the deck names Agent Platform. To settle in Phase 5.

---

## 3. Blocking decisions: conflicts beyond §2

§2 says to stop and ask on a tenth conflict. These are the ones that change behaviour. Each has a recommendation; approving the plan accepts them unless you change them.

| # | Problem | Recommendation | Needed by |
|---|---|---|---|
| D1 | **The §4.3 gate lets `commit` fail open.** The read-back ends in "Save?" and `save` is an affirmative, so speaker echo picked up by the mic could confirm itself. "don't save" and "not ok" also contain an affirmative and no listed negative. | Stricter than §4.3: the whole utterance must consist of affirmative phrases plus a small filler list; any other word means `awaiting_confirmation`. Ignore transcript that overlaps agent playback, and drop an utterance that only echoes the read-back. Add don't / do not / not / mat to negatives. Cost: a clerk who says "yes please go ahead" may be asked again. | Phase 3 |
| D2 | **Gate step order breaks scenario 9.** Re-validation (step 4) runs before idempotency (step 5). Retrying a dispatch that used up the pending quantity returns `blocked`, and a retry after 5 minutes returns `draft_expired`, not `duplicate`. | Look up the idempotency key first (inside the transaction, after the row lock), then expiry, hash, confirmation, quantity. | Phase 3 |
| D3 | **A superseded draft stays committable.** After "make it 38", the 40-piece draft still matches its own hash. §4.3 never checks `cancelled_at`. | A new proposal in a session sets `cancelled_at` on earlier open drafts; the gate rejects cancelled drafts. | Phase 3 |
| D4 | **Read-back language.** The backend builds `read_back` in English and the model must say it verbatim, yet §4.6 and scenario 17 require replying in the clerk's language. | Backend templates for en / hi / kn / te, selected by a language argument the backend validates. Numbers and order data always come from the backend. Hindi/Kannada/Telugu wording needs review by a speaker. Alternative: English read-back only, and relax scenario 17. | Phase 3 |
| D5 | **Token lists are Latin-script only.** Input transcription may return Devanagari, Kannada or Telugu script. `ravuru` and `aagidhe` also look doubtful as affirmatives. | Keep both native-script and romanised lists; drop doubtful words until a speaker confirms them. Check real transcription output in Phase 5. | Phase 3 / 5 |
| D6 | **Idempotency key origin.** `commit_dispatch` has no key parameter, while HTTP commit and offline replay (reuse the original key) do. "Flags similar entries" is not defined anywhere. | Key is fixed when the draft is created: client-supplied for offline replay, otherwise derived from session + draft. "Similar" = same order line and quantity within 10 minutes: warn in the read-back, mark the new record `needs_review`, never block. | Phase 3 |
| D7 | **Seed data does not fit the scenarios.** Sc.1 needs 40 pending, but 1024 is seeded with 60 pending. Sc.2 needs 100 pending, but is mapped to 1024 (60). `Shree Metal Works` is meant for sc.5 but has no order. | Keep the seed exactly as written. Tests create their own preconditions (sc.1: prior dispatch of 20; sc.2: use 1019). Sc.5 uses ABC Traders (1024 + 1031). Add no order for Shree Metal Works unless you want a name-ambiguity demo. | Phase 2 |
| D8 | **"Typed instruction" in Phase 4** posts to `/api/dispatch/propose`, which takes `order_line_id`, not free text. The parser (`mock_engine`) arrives in Phase 5. | Phase 4 typed path is structured: search order, pick line, enter quantity. Free-text parsing stays in Phase 5. | Phase 4 |
| D9 | **`pending_qty_after` is not stored.** The CSV needs it per dispatch, and current `pending_qty` is wrong for earlier partials. | Compute in SQL as ordered minus the running sum of `dispatch_lines` up to that row. No schema change. | Phase 7 |
| D10 | **"Zero rows written" (sc.4, and "none" in sc.7/18) conflicts with mandatory action logging.** A failed commit's log row would also be rolled back (sc.13). | "No writes" means no business rows and no draft. Action-log rows are written in a separate transaction. | Phase 3 |

## 4. Smaller ambiguities (defaults I will use unless told otherwise)

| # | Ambiguity | Default |
|---|---|---|
| A1 | No phase builds `/auth/demo-login`, `POST /api/sessions` or `GET …/actions` | Build all three in Phase 3 |
| A2 | Which endpoints and the WebSocket need auth or a role | JWT on all `/api` and `/ws`; accounts and export limited to accounts/supervisor; health and login open |
| A3 | Tap confirm: who commits? | Backend commits on tap and tells the model the result; no wait for a model tool call |
| A4 | Voice transcript source for the gate | Server-side relay only (injected directly in tests). Never accepted from an HTTP client |
| A5 | Input transcript may arrive after the model's `commit_dispatch` call | Decide wait/retry after reading the docs in Phase 5 |
| A6 | Missing-field retention (sc.8): `propose` requires `order_line_id`, no partial-draft store | Hold known fields in server session memory; Phase 3 tests the service, Phase 6 the conversation |
| A7 | Manual entry has no mode: `voice_sessions.mode` is only `live`/`mock` | Manual entry creates a session in the current mode; `dispatches.source='manual'`. Typed entry is real user input, so `is_mock` follows `GEMINI_MODE` only |
| A8 | `needs_review`: does a later session error re-flag earlier dispatches; does `blocked` count as an error | Set at commit time only; `blocked`, `ambiguous` and cancel are not errors |
| A9 | Nothing sets `billing_status='billed'` | Add no endpoint. Unbilled = anything not `billed` |
| A10 | Unit mismatch ("2 boxes" on a pieces line); fractional pieces | Block a mismatched unit with no conversion; whole numbers only for `pieces` |
| A11 | "40 of 60" when some was already dispatched | Say "40 of N pending" in that case; deck wording when nothing was dispatched before |
| A12 | Timezone for `dispatch_date`, "tomorrow", log times | Asia/Kolkata for business dates and display, UTC in the database. "Tomorrow" in the deck line is a note, not the dispatch date |
| A13 | Item names and SKUs for orders 1019, 1011, 1007 | Invent clearly generic sample values |
| A14 | "Extract fields — 120ms": Live API extraction is probably not a separately timeable step | Show only measured intervals, e.g. end of speech to tool call. Define each in the notes. Never invent a split |
| A15 | Cost: no price table or ₹/$ rate | Both in backend config, with source and date, verified in Phase 5. Show model cost only, not the deck's all-in figure |
| A16 | Offline "encrypted audio": key handling; `audio_ref` says bytes stay client-side | WebCrypto non-extractable key in IndexedDB. On reconnect, queued audio is replayed through the WebSocket; `/api/offline/sync` registers the item and handles typed fallback |
| A17 | "No network at start" needs a login and a session ID while offline | Requires an earlier online login; client generates the session ID; an expired token forces login before replay |
| A18 | Test location: root `tests/` vs `backend/pyproject.toml`; `make check` (§3) is absent from the gate | pytest configured from `backend/` pointing at `../tests`; `make check` = lint + test; `make e2e` is a no-op notice before Phase 4 |
| A19 | Phase 9 audio fixtures need recordings in four language mixes | Real recordings from you or teammates. Any synthetic audio is labelled synthetic in the report |
| A20 | Real-phone test over LAN needs a secure context for the mic | Local HTTPS dev certificate or a tunnel; decide in Phase 9 |

---

## 5. Traceability: every §3 row mapped to a phase

"Green in" is the phase where the row's validation first passes in full. Several §3 test names appear in no §6 phase list; they are assigned here.

| §3 row | Built in | Green in | Validation |
|---|---|---|---|
| S2 partial dispatch keeps the order | 2, 3 | 3 | `test_partial_dispatch_preserves_order` |
| S2 pending is computed | 2 | 2 | `test_pending_is_generated_not_stored_input` (with `test_pending_generated`) |
| S3 live audio session | 5 | 5 | `test_ws_relay_forwards_audio` (one test with §6's `test_relay_forwards_audio_frames`), manual |
| S3 draft shown before save | 3, 4 | 4 | `e2e_confirm_screen_matches_draft` |
| S3 saves only after approval | 3 | 3 | `test_commit_rejected_without_confirmation` |
| S4 #1 audio-to-audio | 5 | 5 | live latency assertion < 2 s, run manually and logged |
| S4 #2 interruption | 3 (supersede), 6 | 6 | `test_interruption_updates_draft`, `sc16_interruption` |
| S4 #3 tool lookup + validation | 3, 5 | 5 | `test_tool_lookup_*`, `test_tool_validate_*` |
| S4 #4 read-back | 3, 5 | 5 | `test_read_back_string_matches_draft` (3), spoken check (5) |
| S4 #5 multilingual | 5 | 9 | manual eval, accuracy table. §3 says 3 × 10; Phase 9 says 4 × 10: do 4 |
| S4 #6 exception handling | 3–8 | 9 | full scenario suite |
| S5 six-step order | 3 | 3 | `test_state_machine_transitions` |
| S5 exception table | 3, 6, 8 | 8 | sc 4, 5, 6, 7, 9, 10, 11 |
| S5 "make it 38" → 22 | 3, 6 | 6 | `sc16_interruption` |
| S6 Phone 1 | 4, 5 | 5 | visual check, `test_action_log_has_latency` |
| S6 Phone 2 | 4 | 4 | e2e |
| S6 accounts table | 7 | 7 | `test_unbilled_list_matches_db` |
| S6 supervisor log | 3 (API), 7 (panel) | 7 | `test_session_actions_endpoint` |
| S7 model never writes | 5 | 5 | review + `test_no_direct_model_write_path` |
| S7 CSV, Tally untested | 7 | 7 (README recheck 10) | `test_csv_schema`, wording check |
| S8 stack | 1 | 1, rechecked every phase | `make check` |
| S9 measured cost | 5 | 5 | `test_cost_endpoint_uses_recorded_usage` |
| S10 demo plan | 10 | 10 | dry run |

## 6. Scenarios by phase

| Scenario | Service/API | UI / conversation | Notes |
|---|---|---|---|
| 1, 2, 3 | 3 | 4 | |
| 4, 5, 7, 10 | 3 | 4, 6 | |
| 6, 8 | 3 | 6 | see A6 |
| 9 | 3 | 8 | see D2 |
| 11 | — | 8 | |
| 12 | — | 8 | needs the Phase 5 integration |
| 13 | 3 | 8 | |
| 14, 15 | — | 7 | |
| 16 | 3 (supersede) | 6 | |
| 17 | — | 5 manual, 9 measured | see D4 |
| 18 | 3, again via tools in 5 | 6 | safety test |

## 7. Phase outline

| Phase | Delivers | Needs from you |
|---|---|---|
| 1 Foundation | own git repo, scaffold, compose on 5433, health, errors, PWA shell | plan approval |
| 2 Schema + seed | models, migration, constraints, seed | |
| 3 Business logic | lookup, propose, gate, idempotency, action log, auth, session endpoints | D1–D6, D10 |
| 4 Frontend | screens and states, structured typed path, e2e | |
| 5 Live API | docs check, relay, tools, audio, mock engine, tokens and cost | API key, Developer API vs Agent Platform |
| 6 Correction + confirmation | barge-in, clarification, voice verifier | |
| 7 Accounts + export | dashboard, CSV, Tally XML stub (`untested`) | |
| 8 Offline | encrypted queue, reconnect, failure paths | |
| 9 Testing | 18 scenarios, accuracy, noise, latency reports | recordings, speaker review |
| 10 Demo | reset, README, DEMO.md | |

Per §6, phases run strictly in order with a stop after each.

## 8. Main risks

1. A false confirmation from echo or negated phrases (D1). Test it with real speaker output in Phase 6, not only injected text.
2. Voice confirmation depends on transcription quality and timing in four languages. Tap confirm is the reliable fallback.
3. Live API surface or access differs from the prompt. Phase 5 starts with the docs.
4. Audio behaviour (barge-in under 300 ms, noise, phone mic) can only be proven by manual runs.

## 9. Phase 0 checklist

- [x] Tree listed
- [x] Stack feasibility checked (Gemini key and live access unverified)
- [x] Ambiguities listed
- [x] Plan maps to §3
- [x] Nothing overwritten
