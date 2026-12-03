# VoiceDC — Master Implementation Prompt for Claude Code

> **How to use this file:** save it at the repository root as `IMPLEMENTATION_PROMPT.md`, open Claude Code in that repo, and send:
> *"Read IMPLEMENTATION_PROMPT.md in full. Then execute Phase 0 only and stop for my review."*
> Do not paste the whole file into chat every turn — keep it in the repo and let Claude Code re-read it.

---

## 0. ROLE AND NON-NEGOTIABLE RULES

You are a senior full-stack engineer building a **working hackathon prototype**, not a production ERP.

**Rules that override everything else in this document:**

1. **Inspect first, plan second, implement one phase at a time.** Never build more than the current phase.
2. **Do not begin a phase while the previous phase has a failing critical test.** Fix, re-run the failed test, re-run the regression suite, then proceed.
3. **Stop and report at the end of every phase.** Do not chain phases without my approval.
4. **The source-of-truth spec is Section 1 of this document** (extracted from the VoiceDC pitch deck). Do not redesign the product, do not add features that are not in it.
5. **Never fabricate status.** If something is mocked, label it `MOCK` in the UI, in the API response, and in the action log. Never present mock output as real Gemini output. Never claim a Tally import works unless you have actually tested it.
6. **Gemini never writes to the database.** It requests tools; the backend executes them. A dispatch is committed only after an explicit human confirmation recorded by the backend.
7. **No secrets in frontend code or in git.** API keys live in backend environment variables only.
8. **Verify the Gemini Live API surface against current official documentation before writing integration code** (Phase 5). Do not write the SDK call signature, model ID, audio format, or message schema from memory. If the docs contradict this file, follow the docs and tell me what changed.

---

## 1. FUNCTIONAL SPECIFICATION (extracted from the VoiceDC deck)

### 1.1 Problem and target users

A warehouse ships part of an order — the order books 60 pieces, only 40 are loaded today. That fact travels to accounts on paper, on WhatsApp, or in someone's head, and gets retyped later. Accounts waits, asks, then bills.

- **Primary user:** warehouse dispatch clerk at an Indian SME manufacturer or distributor. Hands busy, phone in hand, noisy bay, speaks English mixed with Hindi / Kannada / Telugu.
- **Secondary user:** accounts team member who bills against dispatches.
- **Tertiary user:** supervisor who audits what the agent did.
- Everything above the example is a **hypothesis to validate**, not a measured finding. Do not hard-code claims about time saved or error rates into the UI.

### 1.2 The product, in one line

A real-time voice agent: the clerk speaks naturally, the agent listens, looks the order up, validates the quantity, **confirms aloud**, and saves only after a spoken "yes".

### 1.3 Reference conversation (deck slide 3)

```
Clerk: "Dispatch 40 pieces against order 1024 for ABC Traders.
        Remaining 20 go tomorrow."
Agent: "Order 1024, ABC Traders. 40 of 60. 20 pending. Save?"
Clerk: "Yes"            → committed
   or  "No, make it 38" → draft updated, re-validated, re-confirmed
```

Resulting draft record:

| Field | Value |
|---|---|
| Order / customer | 1024 / ABC Traders |
| Dispatch now | 40 pieces |
| Pending after save | 20 pieces (**calculated by backend, never spoken-to-trusted**) |
| Note | Balance planned for tomorrow |

### 1.4 The six capabilities (deck slide 4) — these are the scored features

| # | Capability | What it means in code |
|---|---|---|
| 1 | Real-time audio-to-audio | Persistent WebSocket session to Gemini Live API. No record-then-upload. |
| 2 | Interruption handling | Clerk cuts in mid-sentence ("no wait, make it 38"); agent stops speaking, updates the draft, re-validates, re-confirms. |
| 3 | Order lookup and validation | Function calling: model requests the tool, backend queries PostgreSQL and enforces qty ≤ pending. |
| 4 | Spoken confirmation | Agent reads the draft back aloud. Nothing is written without an affirmative. |
| 5 | Multilingual | English code-switched with Hindi / Kannada / Telugu. No forced language picker. |
| 6 | Exception handling | Every failure path in §5 has a defined, tested behaviour. |

Also scored and **frequently forgotten**: noise resilience, **visible latency per agent action**, cost per transaction. The action log in the UI is how latency and agent actions become visible — it is a requirement, not decoration.

### 1.5 Process flow (deck slide 5)

```
1 Listen        → Live API session, audio-to-audio
2 Extract       → Gemini extracts fields
3 Look up       → tool call: find order in DB
4 Validate      → qty ≤ pending? duplicate?
5 Confirm       → agent reads back aloud; clerk says yes
6 Save once     → update pending, appear in accounts list,
                  log action with timestamp and latency
```

Exception branches off steps 2–5 (red paths in the deck):

- **off step 2** — not understood / ambiguous → ask to repeat, or show choices
- **off step 3** — qty > pending → block, state the pending quantity, ask again
- **off step 4/5** — "no" or correction → update draft, re-validate, re-confirm aloud

### 1.6 Exception table (deck slide 5, verbatim)

| Exception | What the agent does | PS 02 requirement |
|---|---|---|
| Order not understood | Asks clerk to repeat or spell it | Mid-sentence correction |
| Multiple orders match | Lists them aloud; clerk picks by number | Tool/API calling |
| Quantity exceeds pending | Blocks and states the pending quantity | Exception handling |
| Clerk says "no" or corrects mid-sentence | Updates draft, re-validates, re-reads back | Interruption handling |
| Clerk cancels | Discards draft; nothing changes in DB | Human-in-the-loop |
| Same dispatch sent twice | Idempotent request ID; flags similar entries | Exception handling |
| No network at start | Queues encrypted audio; processes after reconnect | Offline resilience |

### 1.7 Screens (deck slide 6)

**Phone 1 — Live session.** Header "VoiceDC · Live session". Large headset/mic control. Live partial transcript. Status chip (`Listening…`, green). **Action log** with per-step latency:

```
Extract fields  — 120ms
Order lookup    —  85ms
Qty validation  —  12ms
Read-back       — pending
```
Session timer chip (`Session: 00:08`).

**Phone 2 — Confirm dispatch.** Order 1024 / ABC Traders / Ordered 60 / Dispatch now 40 / Pending after 20. A quoted line: *Agent says: "40 pieces, 20 pending. Save?"*. Green bar **"Say 'Yes' to save"**. Secondary buttons **Correct** (blue outline) and **Cancel** (red outline).

**Accounts panel — "Dispatched, not yet billed".** Table columns: Order | Customer | Qty | Status (`To bill`, `Needs review`). Below it a **supervisor action log**:

```
22:14:03 — Extract: order=1024, qty=40 (120ms)
22:14:03 — Tool: order_lookup(1024) → found (85ms)
22:14:03 — Tool: validate_qty(40, pending=60) → OK (12ms)
22:14:05 — Confirm: clerk said yes → saved (45ms)
```

### 1.8 Architecture (deck slide 7)

```
        Warehouse PWA  ──audio stream──▶  Gemini 3.8 Live API
        (mic, action    ◀──audio reply──   (audio-to-audio,
         log, offline                        function calling)
         queue)                                │        ▲
                                     tool request      tool result
                                               ▼        │
                                   FastAPI on Cloud Run
                                   order_lookup, validate_qty,
                                   save_dispatch
                                               │  SQL  ▲ rows
                                               ▼       │
                                          PostgreSQL
                                   orders, dispatches, request IDs,
                                   audit, pending balances

   Accounts view ──▶ CSV export ──manual, planned──▶ TallyPrime
   (unbilled list)   (built by backend)              (import NOT tested)
```

> Deck footnote, carry it into the code comments: *"Function calling: Gemini requests a tool (e.g. order_lookup); FastAPI executes it and returns the result. The model never writes to the database directly."*

### 1.9 Technology (deck slide 8)

| Technology | Why | Deck status |
|---|---|---|
| Gemini 3.8 Live API | Native audio-to-audio with function calling, over WebSocket | Planned |
| Function calling | Model requests tool execution; app runs it, returns result | Planned |
| Mobile-friendly PWA | Mic streaming, action log, offline audio queue | Planned |
| FastAPI (Python) on Cloud Run | Tool endpoints: `order_lookup`, `validate_qty`, `save_dispatch` | Planned |
| PostgreSQL on Cloud SQL | Orders, dispatches, balances, request IDs, audit log | Planned |
| CSV export | For review; Excel/XML import into TallyPrime **to be tested** | Planned |

Platform framing: Gemini Enterprise Agent Platform (formerly Vertex AI). ADK is **optional** — adopt only if organisers require a registered agent.

### 1.10 Business value (deck slide 9)

Cost per dispatch is a scored artefact. The deck's model: ~4,500 audio input tokens + ~200 text output tokens per 90-second session ⇒ ~$0.0144 (₹1.2) of Gemini cost per dispatch; ₹2.2–₹3.7 all-in at 2,000–5,000 dispatches/month.

**Implementation requirement:** the backend must record, per session, the real token counts and the real wall-clock latency of each step, so the demo can show measured cost instead of a slide estimate. Expose it at `GET /api/sessions/{id}/cost`.

---

## 2. CONTRADICTIONS FOUND — RESOLVE THESE BEFORE CODING

My build brief and the deck disagree in nine places. **These resolutions are decided; implement them as stated.** If you find a tenth, stop and ask before inventing a workflow.

| # | Conflict | Resolution (implement this) |
|---|---|---|
| C1 | Brief says "press and hold or tap a microphone to record"; deck says real-time audio-to-audio streaming | **Live API streaming wins.** The big control starts/stops a *session*, not a *recording*. Audio streams continuously while the session is open. No record-then-upload path in the primary flow. |
| C2 | Brief says "select the appropriate language"; deck says code-switched Hinglish/Kannada/Telugu handled natively | **No mandatory language picker.** Model handles code-switching. Provide an *optional* language-hint chip for testing accuracy per language, defaulted to "auto". |
| C3 | Brief says "CSV compatible with the Tally workflow"; TallyPrime's documented import formats are Excel / XML / JSON — **CSV is not a documented Tally import format** | Build **CSV for human review** (that is what the deck shows), and additionally a **Tally XML export stub** behind a clearly-labelled `untested` flag. Never state in UI, README, or demo that Tally import works. |
| C4 | Brief says "Gemini interprets, backend validates, user confirms"; Live API lets the model drive tool calls, including a save tool | **Two-tool split with a confirmation gate.** `propose_dispatch` creates a draft only. `commit_dispatch` refuses unless a human confirmation is already recorded against that exact draft hash. See §4.3. |
| C5 | Brief omits the action log; deck and PS 02 require visible latency and agent actions | **Action log is mandatory** in the clerk screen and the supervisor panel, with per-step latency in ms. |
| C6 | Deck shows spoken "Yes"; brief implies button confirmation | **Accept both.** Backend records `confirmed_via = 'voice' | 'tap'`. Voice confirmation is verified against the input transcript by the backend, not asserted by the model. |
| C7 | Deck slide 2 cites GST invoice timing | Keep GST out of the application. It is pitch framing, not product logic. No legal text in the UI. |
| C8 | Deck says "queues encrypted audio; processes after reconnect"; brief says never pretend Gemini processed it offline | Queue audio + any typed fallback in IndexedDB, flagged `pending sync`. On reconnect, replay through the **normal** propose → confirm → commit path **with the clerk present**. Never auto-commit a queued item. |
| C9 | Deck says Cloud Run + Cloud SQL; this is a local prototype | Run locally via `docker compose` (Postgres) + uvicorn + vite. Keep the code cloud-portable (12-factor config), but **do not** spend phase time on deployment. Cloud Run is a Phase 10 optional note. |

---

## 3. TRACEABILITY MATRIX

Every row must end up green before the prototype is called complete.

| Deck slide / element | Product requirement | Component or screen | Validation method |
|---|---|---|---|
| S2 — 60 ordered / 40 loaded | Partial dispatch must not overwrite the order | `order_lines.ordered_qty` immutable; `dispatch_lines` append-only | `test_partial_dispatch_preserves_order` |
| S2 — "20 still pending" | Pending computed, never spoken-to-trusted | Generated column `pending_qty` | `test_pending_is_generated_not_stored_input` |
| S3 — live conversation | Audio-to-audio session | `/ws/voice` relay + `LiveSession` store | Manual: speak, hear reply; `test_ws_relay_forwards_audio` |
| S3 — draft record table | Draft shown before save | Confirm screen | Playwright `e2e_confirm_screen_matches_draft` |
| S3 — USP box | Saves only after spoken approval | `commit_dispatch` confirmation gate | `test_commit_rejected_without_confirmation` |
| S4 #1 | Real-time audio-to-audio | Live API relay | Latency assertion < 2s first audio reply (live mode) |
| S4 #2 | Interruption handling | Barge-in: stop playback, re-propose | `test_interruption_updates_draft`; e2e scenario 16 |
| S4 #3 | Tool calling for lookup + validation | `lookup_order`, `validate_dispatch` | `test_tool_lookup_*`, `test_tool_validate_*` |
| S4 #4 | Spoken read-back and confirmation | `read_back` string from backend | `test_read_back_string_matches_draft` |
| S4 #5 | Multilingual | Language-hint chip + eval set | Manual eval: 3 languages × 10 utterances, accuracy table |
| S4 #6 | Exception handling | §5 scenarios | Full scenario suite |
| S5 — 6 steps | The flow order | Session state machine | `test_state_machine_transitions` |
| S5 — exception table (7 rows) | All seven behaviours | Backend + UI states | Scenarios 4,5,6,7,10,9,11 |
| S5 — "make it 38" callout | Mid-sentence correction recalculates pending to 22 | `propose_dispatch` re-run | Scenario 16 |
| S6 — Phone 1 | Status chip, partial transcript, action log with ms, session timer | `LiveSessionScreen` | Visual check vs deck + `test_action_log_has_latency` |
| S6 — Phone 2 | Order/customer/ordered/now/after + Correct + Cancel | `ConfirmScreen` | e2e |
| S6 — accounts table | Order, Customer, Qty, Status | `AccountsDashboard` | `test_unbilled_list_matches_db` |
| S6 — supervisor log | Timestamped actions with latency | `ActionLogPanel` | `test_session_actions_endpoint` |
| S7 — architecture | Model never writes to DB | No DB session in tool-declaration layer; only backend handlers | Code review + `test_no_direct_model_write_path` |
| S7 — CSV → Tally dashed box | CSV built by backend; Tally untested | `/api/export/unbilled.csv` + `untested` banner | `test_csv_schema`; README wording check |
| S8 — technology table | Stack as listed | repo structure | `make check` passes |
| S9 — cost model | Real token + latency capture | `/api/sessions/{id}/cost` | `test_cost_endpoint_uses_recorded_usage` |
| S10 — demo plan | Correction, multilingual, real backend action, exception path, visible latency, action log | Demo script in README | Phase 10 dry run |

---

## 4. TECHNICAL DESIGN (build exactly this)

### 4.1 Stack and repository layout

```
voicedc/
├─ IMPLEMENTATION_PROMPT.md        (this file)
├─ README.md
├─ IMPLEMENTATION_NOTES.md         (append after every phase)
├─ docker-compose.yml              (postgres 16 only)
├─ Makefile                        (dev, test, lint, seed, e2e)
├─ backend/
│  ├─ pyproject.toml
│  ├─ .env.example
│  ├─ alembic/
│  └─ app/
│     ├─ main.py                   FastAPI app, CORS, routers
│     ├─ config.py                 pydantic-settings
│     ├─ db.py                     async engine, session factory
│     ├─ models/                   SQLAlchemy 2.0 ORM
│     ├─ schemas/                  pydantic v2 request/response
│     ├─ api/
│     │  ├─ health.py  auth.py  orders.py  dispatch.py
│     │  ├─ accounts.py  export.py  sessions.py  offline.py
│     ├─ services/
│     │  ├─ order_service.py       lookup, matching, fuzzy name
│     │  ├─ dispatch_service.py    propose / confirm / commit, idempotency
│     │  ├─ action_log.py          timed() context manager
│     │  └─ cost_service.py        token + latency accounting
│     ├─ live/
│     │  ├─ relay.py               /ws/voice ⇄ Gemini Live WebSocket
│     │  ├─ tools.py               tool declarations + dispatcher
│     │  ├─ prompts.py             system instruction
│     │  └─ mock_engine.py         deterministic offline engine
│     └─ seed/seed_data.py
├─ frontend/
│  ├─ package.json  vite.config.ts  (vite-plugin-pwa)
│  └─ src/
│     ├─ screens/  LiveSession.tsx  Confirm.tsx  History.tsx
│     │             Accounts.tsx     DispatchDetail.tsx  Login.tsx
│     ├─ components/ MicControl.tsx StatusChip.tsx ActionLog.tsx
│     │               DraftCard.tsx  OrderPicker.tsx OfflineBanner.tsx
│     ├─ audio/   capture.worklet.ts  player.ts  resample.ts
│     ├─ lib/     ws.ts  api.ts  idb.ts  sync.ts
│     └─ theme.css
└─ tests/
   ├─ unit/  api/  db/  integration/  e2e/  fixtures/audio/
```

**Versions:** Python 3.11+, FastAPI, SQLAlchemy 2.0 (async) + Alembic, asyncpg, pydantic v2, pytest + pytest-asyncio + httpx, ruff, mypy. React 18 + TypeScript + Vite + Tailwind, vitest, Playwright. PostgreSQL 16.

### 4.2 Why a server-side relay (do not deviate)

The PWA does **not** talk to Gemini directly. It opens `wss://<backend>/ws/voice` and FastAPI holds the upstream Live API connection.

Reasons: the API key never reaches the browser; tool calls need a DB transaction; the action log and token accounting need one trusted place to be written; and offline queueing needs a server-side replay path. A client-direct design with ephemeral tokens cannot execute `lookup_order` against PostgreSQL, so it is wrong for this product.

```
Browser ──PCM16 16kHz frames──▶ FastAPI relay ──▶ Gemini Live API
Browser ◀──PCM16 24kHz frames── FastAPI relay ◀── Gemini Live API
                                     │
                                     ├── toolCall intercepted
                                     ├── handler runs in a DB transaction
                                     ├── action_log row written with latency_ms
                                     └── toolResponse sent upstream
```

**Audio:** capture with an `AudioWorklet` (not `MediaRecorder` — it emits webm/opus containers, not raw PCM). Downsample to 16 kHz mono 16-bit little-endian PCM. Play the reply through a queued `AudioContext` buffer source at the model's output rate. **Confirm both sample rates and the frame encoding against current Live API docs in Phase 5** before writing the worklet.

**Client→server control frames** (JSON on the same socket):
`{"type":"start","session_id":...,"language_hint":"auto"}`, `{"type":"audio","seq":n,"pcm":"<base64>"}`, `{"type":"barge_in"}`, `{"type":"tap_confirm","draft_id":...}`, `{"type":"cancel"}`, `{"type":"end"}`

**Server→client frames:**
`{"type":"status","state":"connecting|listening|thinking|speaking|reconnecting"}`, `{"type":"transcript","role":"user|agent","text":...,"final":bool}`, `{"type":"audio","pcm":"<base64>"}`, `{"type":"action","action":...,"latency_ms":...,"detail":...,"mock":bool}`, `{"type":"draft","draft":{...}}`, `{"type":"committed","dispatch_id":...}`, `{"type":"blocked","reason":...,"max_allowed":...}`, `{"type":"choices","orders":[...]}`, `{"type":"error","code":...,"message":...}`

### 4.3 The confirmation gate (the heart of the product — get this right)

Three tools are declared to the model. **There is no "save" tool the model can fire on its own authority.**

```jsonc
// 1
{"name":"lookup_order",
 "description":"Find candidate sales orders by order number and/or customer name.",
 "parameters":{"type":"object","properties":{
   "order_ref":{"type":"string","description":"Order number as heard, digits only if possible"},
   "customer_name":{"type":"string"},
   "item_hint":{"type":"string"}},
   "required":[]}}

// 2
{"name":"propose_dispatch",
 "description":"Validate a dispatch and create a DRAFT. Does NOT save anything. Returns a read-back sentence to speak to the clerk.",
 "parameters":{"type":"object","properties":{
   "order_line_id":{"type":"integer"},
   "quantity":{"type":"number"},
   "unit":{"type":"string"},
   "vehicle_no":{"type":"string"},
   "dispatch_date":{"type":"string","format":"date"},
   "note":{"type":"string"}},
   "required":["order_line_id","quantity"]}}

// 3
{"name":"commit_dispatch",
 "description":"Commit a previously proposed draft. Fails unless the clerk has already confirmed THIS draft.",
 "parameters":{"type":"object","properties":{
   "draft_id":{"type":"string"},
   "draft_hash":{"type":"string"}},
   "required":["draft_id","draft_hash"]}}
```

`commit_dispatch` handler logic — implement exactly:

```
1. Load draft by draft_id. Missing or expired (>5 min) → {"status":"draft_expired"}  [no write]
2. draft_hash != sha256(canonical_draft_json) → {"status":"draft_changed"}          [no write]
3. Look for a confirmation record for this draft_id:
     a. tap_confirm frame received for this draft_id, OR
     b. an affirmative token in the clerk's INPUT transcript, timestamped
        AFTER the read_back was emitted and within CONFIRM_WINDOW_SECONDS (default 20)
   Affirmatives: yes, yeah, yep, ok, okay, correct, save, done, haan, haan ji,
                 sahi, theek hai, thik hai, save karo, sari, sari madi, aagidhe,
                 avunu, sare, cheyyi, ravuru  (extend during language testing)
   Negatives short-circuit the whole gate: no, nahi, beda, vadhu, wait, ruko, stop
   No confirmation → {"status":"awaiting_confirmation"}                             [no write]
4. Re-validate against live DB inside the transaction (pending may have moved).
   qty > pending now → {"status":"blocked","max_allowed":N}                         [no write]
5. Idempotency: UNIQUE(idempotency_key). Conflict → return the EXISTING dispatch,
   {"status":"duplicate","dispatch_id":existing}                                    [no second write]
6. Commit: insert dispatch + dispatch_lines, increment order_lines.dispatched_qty,
   all in ONE transaction. Write action_log rows. Return {"status":"saved", ...}
```

**The model's assertion that the clerk said yes is never sufficient.** The backend checks the transcript itself. Write a test that proves it: `test_model_claiming_confirmation_without_transcript_is_rejected`.

### 4.4 Database schema

```sql
-- identity ------------------------------------------------------------
CREATE TABLE users (
  id            BIGSERIAL PRIMARY KEY,
  name          TEXT NOT NULL,
  role          TEXT NOT NULL CHECK (role IN ('clerk','accounts','supervisor')),
  pin_hash      TEXT NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- master data ---------------------------------------------------------
CREATE TABLE customers (
  id            BIGSERIAL PRIMARY KEY,
  name          TEXT NOT NULL,
  aliases       TEXT[] NOT NULL DEFAULT '{}',   -- "ABC", "ABC Trading"
  phone         TEXT,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX customers_name_trgm ON customers USING gin (name gin_trgm_ops);

CREATE TABLE items (
  id            BIGSERIAL PRIMARY KEY,
  sku           TEXT UNIQUE NOT NULL,
  name          TEXT NOT NULL,
  unit          TEXT NOT NULL DEFAULT 'pieces'
);

CREATE TABLE sales_orders (
  id            BIGSERIAL PRIMARY KEY,
  order_no      TEXT UNIQUE NOT NULL,
  customer_id   BIGINT NOT NULL REFERENCES customers(id),
  order_date    DATE NOT NULL,
  status        TEXT NOT NULL DEFAULT 'open'
                CHECK (status IN ('open','part_dispatched','closed','cancelled')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ordered_qty is IMMUTABLE. dispatched_qty is maintained in-transaction.
-- pending_qty is GENERATED, so it can never be written or go negative.
CREATE TABLE order_lines (
  id             BIGSERIAL PRIMARY KEY,
  order_id       BIGINT NOT NULL REFERENCES sales_orders(id) ON DELETE CASCADE,
  item_id        BIGINT NOT NULL REFERENCES items(id),
  ordered_qty    NUMERIC(12,3) NOT NULL CHECK (ordered_qty > 0),
  dispatched_qty NUMERIC(12,3) NOT NULL DEFAULT 0 CHECK (dispatched_qty >= 0),
  unit           TEXT NOT NULL DEFAULT 'pieces',
  pending_qty    NUMERIC(12,3) GENERATED ALWAYS AS (ordered_qty - dispatched_qty) STORED,
  CONSTRAINT no_over_dispatch CHECK (dispatched_qty <= ordered_qty)
);

-- voice session + audit ----------------------------------------------
CREATE TABLE voice_sessions (
  id            UUID PRIMARY KEY,
  user_id       BIGINT NOT NULL REFERENCES users(id),
  mode          TEXT NOT NULL CHECK (mode IN ('live','mock')),
  language_hint TEXT NOT NULL DEFAULT 'auto',
  started_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  ended_at      TIMESTAMPTZ,
  audio_in_tokens  INTEGER NOT NULL DEFAULT 0,
  audio_out_tokens INTEGER NOT NULL DEFAULT 0,
  text_in_tokens   INTEGER NOT NULL DEFAULT 0,
  text_out_tokens  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE agent_actions (
  id            BIGSERIAL PRIMARY KEY,
  session_id    UUID NOT NULL REFERENCES voice_sessions(id) ON DELETE CASCADE,
  seq           INTEGER NOT NULL,
  actor         TEXT NOT NULL CHECK (actor IN ('model','backend','clerk','system')),
  action        TEXT NOT NULL,            -- extract | lookup_order | propose_dispatch
                                          -- | validate | read_back | confirm
                                          -- | commit_dispatch | error | barge_in
  detail        JSONB NOT NULL DEFAULT '{}',
  latency_ms    INTEGER,
  is_mock       BOOLEAN NOT NULL DEFAULT false,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (session_id, seq)
);

-- drafts (not business records) ---------------------------------------
CREATE TABLE dispatch_drafts (
  id            UUID PRIMARY KEY,
  session_id    UUID NOT NULL REFERENCES voice_sessions(id) ON DELETE CASCADE,
  payload       JSONB NOT NULL,
  draft_hash    TEXT NOT NULL,
  read_back     TEXT NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  expires_at    TIMESTAMPTZ NOT NULL,
  confirmed_at  TIMESTAMPTZ,
  confirmed_via TEXT CHECK (confirmed_via IN ('voice','tap')),
  cancelled_at  TIMESTAMPTZ
);

-- business records -----------------------------------------------------
CREATE TABLE dispatches (
  id              BIGSERIAL PRIMARY KEY,
  order_id        BIGINT NOT NULL REFERENCES sales_orders(id),
  dispatch_date   DATE NOT NULL DEFAULT CURRENT_DATE,
  vehicle_no      TEXT,
  note            TEXT,
  recorded_by     BIGINT NOT NULL REFERENCES users(id),
  session_id      UUID REFERENCES voice_sessions(id),
  source          TEXT NOT NULL DEFAULT 'voice'
                  CHECK (source IN ('voice','manual','offline_sync')),
  idempotency_key TEXT UNIQUE NOT NULL,
  billing_status  TEXT NOT NULL DEFAULT 'to_bill'
                  CHECK (billing_status IN ('to_bill','needs_review','billed')),
  is_mock         BOOLEAN NOT NULL DEFAULT false,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE dispatch_lines (
  id             BIGSERIAL PRIMARY KEY,
  dispatch_id    BIGINT NOT NULL REFERENCES dispatches(id) ON DELETE CASCADE,
  order_line_id  BIGINT NOT NULL REFERENCES order_lines(id),
  qty            NUMERIC(12,3) NOT NULL CHECK (qty > 0),
  unit           TEXT NOT NULL DEFAULT 'pieces'
);

-- offline ---------------------------------------------------------------
CREATE TABLE offline_submissions (
  id              UUID PRIMARY KEY,
  user_id         BIGINT NOT NULL REFERENCES users(id),
  idempotency_key TEXT UNIQUE NOT NULL,
  captured_at     TIMESTAMPTZ NOT NULL,
  audio_ref       TEXT,          -- path/key; audio bytes stay client-side in the prototype
  typed_fallback  TEXT,
  status          TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending','processing','awaiting_confirmation','committed','failed','discarded')),
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

**How partial dispatch is represented (state this in the README):** `ordered_qty` is written once and never updated. Each dispatch appends rows to `dispatch_lines` and increments `order_lines.dispatched_qty` inside the same transaction. `pending_qty` is a generated column, so it cannot be set directly and the `no_over_dispatch` check makes a negative pending physically impossible at the database level, independent of any application bug or model hallucination. Two partial dispatches of 30 and 20 against 100 leave two `dispatches` rows, two `dispatch_lines` rows, `dispatched_qty = 50`, `pending_qty = 50`.

### 4.5 API contract

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | liveness |
| GET | `/health/db` | DB connectivity + migration head |
| POST | `/auth/demo-login` | `{name, pin}` → JWT (demo only, documented) |
| WS | `/ws/voice` | Live relay (§4.2) |
| POST | `/api/sessions` | start a session → `{session_id, mode}` |
| GET | `/api/sessions/{id}/actions` | action log with latencies |
| GET | `/api/sessions/{id}/cost` | recorded tokens + computed ₹ cost |
| GET | `/api/orders/search` | `?order_ref=&customer=` → candidates |
| POST | `/api/dispatch/propose` | manual / mock path into the same draft logic |
| POST | `/api/dispatch/{draft_id}/confirm` | tap confirmation |
| POST | `/api/dispatch/{draft_id}/cancel` | discard draft |
| POST | `/api/dispatch/commit` | commit (same handler the tool uses) |
| GET | `/api/dispatches` | `?unbilled=true&q=&from=&to=` |
| GET | `/api/dispatches/{id}` | detail incl. originating session |
| GET | `/api/export/unbilled.csv` | CSV |
| GET | `/api/export/unbilled.tally.xml` | XML stub, `untested` banner in response headers and README |
| POST | `/api/offline/sync` | replay a queued submission into propose (never commit) |

**Sample payloads.**

`POST /api/dispatch/propose`
```json
{ "session_id":"8f1c…","order_line_id":42,"quantity":40,"unit":"pieces",
  "vehicle_no":null,"dispatch_date":"2026-12-03","note":"Balance planned for tomorrow" }
```
```json
{ "draft_id":"3b9e…","draft_hash":"sha256:91af…",
  "order_no":"1024","customer":"ABC Traders","item":"M8 Flange Bolt",
  "ordered_qty":60,"already_dispatched":0,"dispatch_now":40,"pending_after":20,
  "read_back":"Order 1024, ABC Traders. 40 of 60. 20 pending. Save?",
  "status":"ok","expires_at":"2026-12-03T22:52:10Z","is_mock":false }
```

Blocked (scenario 7):
```json
{ "status":"blocked","reason":"quantity_exceeds_pending",
  "max_allowed":20,"pending_qty":20,
  "read_back":"Only 20 pieces are pending on order 1024. Shall I record 20?" }
```

Ambiguous (scenario 5):
```json
{ "status":"ambiguous","choices":[
   {"n":1,"order_no":"1024","customer":"ABC Traders","item":"M8 Flange Bolt","pending_qty":60},
   {"n":2,"order_no":"1031","customer":"ABC Traders","item":"M10 Hex Nut","pending_qty":25}],
  "read_back":"I found two open orders for ABC Traders. Order 1024 with 60 pending, or order 1031 with 25 pending. Which one?" }
```

`POST /api/dispatch/commit`
```json
{ "draft_id":"3b9e…","draft_hash":"sha256:91af…","idempotency_key":"8f1c…-3b9e…-v1" }
```
```json
{ "status":"saved","dispatch_id":118,"order_no":"1024",
  "dispatched_qty":40,"pending_qty":20,"billing_status":"to_bill",
  "confirmed_via":"voice","committed_at":"2026-12-03T22:14:05Z" }
```

**CSV columns** (stable, in this order):
`dispatch_id, dispatch_date, order_no, customer_name, item_sku, item_name, dispatched_qty, unit, pending_qty_after, vehicle_no, note, recorded_by, billing_status, recorded_at`
RFC 4180 quoting, UTF-8 **with BOM** (Excel on Windows mangles Indian-language notes otherwise), dates as `YYYY-MM-DD`, quantities with 3 decimals and no thousands separators, empty fields as empty strings not `None`.

### 4.6 System instruction for the model (starting point — tune in Phase 5)

```
You are VoiceDC, a dispatch recording assistant in an Indian warehouse.
The clerk speaks English mixed with Hindi, Kannada or Telugu. Reply in the
language the clerk used, briefly — one or two short sentences.

Your job: capture ONE dispatch against ONE sales order line, then stop.

Rules:
- Use lookup_order before you assume any order exists. Never invent an order
  number, a customer, or a pending quantity.
- Quantities and pending balances come only from tool results. Never compute
  a pending balance yourself.
- Call propose_dispatch to create a draft, then read its read_back field aloud
  VERBATIM and wait.
- Call commit_dispatch only after the clerk has clearly agreed. If it returns
  awaiting_confirmation, ask again — do not retry in a loop.
- If the clerk interrupts or corrects you, stop talking, call propose_dispatch
  again with the corrected values, and read the NEW read_back aloud.
- If a tool returns blocked or ambiguous, say exactly what it tells you and ask
  the clerk to choose or correct.
- Never say a dispatch is saved unless commit_dispatch returned status "saved".
```

### 4.7 Visual language (match the deck)

| Token | Hex | Use |
|---|---|---|
| Blue | `#1A3FD1` | primary, headers, active |
| Deep blue | `#0D47A1` | pressed |
| Ink | `#202729` | body text |
| Grey | `#5F6368` | secondary text |
| Pale | `#EEF2FD` | cards, log background |
| Green / pale green | `#137333` / `#E6F4EA` | success, "Say Yes to save" |
| Red / pale red | `#C5221F` / `#FCE8E6` | blocked, cancel |
| Amber | `#FEF3E0` | warnings, pending |

Font: Google Sans if available, else Inter, else system sans. Mobile-first, 390×844 design target, tap targets ≥ 48 px. No decorative animation beyond a recording pulse and a 150 ms state fade.

---

## 5. SCENARIOS — BUILD AND TEST EVERY ONE

For each: **Input → Expected behaviour → Expected DB change → Expected UI → Test ID → Pass/fail criterion.** A scenario is done only when its automated test passes *and* it has been walked through manually once.

| # | Scenario | Input | Expected behaviour | DB change | UI | Test ID | Pass criterion |
|---|---|---|---|---|---|---|---|
| 1 | Full dispatch | Order 1024, 40 pending, clerk says 40 | lookup → propose → read back → yes → commit | +1 dispatch, +1 line, `dispatched_qty` 60, `pending_qty` 0, order `closed` | success state, pending 0 | `sc01_full_dispatch` | pending = 0, exactly 1 dispatch row |
| 2 | Partial | 100 pending, says 40 | same path | `dispatched_qty` 40, `pending_qty` 60, `ordered_qty` unchanged, status `part_dispatched` | "Pending after 60" | `sc02_partial` | `ordered_qty` byte-identical to before |
| 3 | Two partials | 30 then 20 against 100 | two independent sessions | 2 dispatch rows, `pending_qty` 50 | history shows both | `sc03_multi_partial` | second does not overwrite first; sum = 50 |
| 4 | Unknown order | "order 9999" | `lookup_order` returns none; agent asks to repeat or spell | **none** | retry prompt, no draft | `sc04_unknown_order` | zero rows written anywhere |
| 5 | Ambiguous | "for ABC Traders" matching 2 orders | agent lists both aloud, numbered; waits | none until chosen | choice list, tappable | `sc05_ambiguous` | no auto-pick; commit impossible before choice |
| 6 | Misheard qty | says 40, extracted 14 | read-back says 14; clerk corrects; re-propose | only corrected value saved | corrected draft shown before save | `sc06_misheard` | DB qty = 40, never 14 |
| 7 | Qty > pending | 20 pending, says 40 | `blocked`, states max 20, asks again | none | red state, "Only 20 pending" | `sc07_over_qty` | `pending_qty >= 0` always; DB check constraint also proven |
| 8 | Missing fields | "dispatch 40 pieces" (no order) | asks only for the missing field; keeps qty=40 | none | prompt shows retained fields | `sc08_missing_field` | qty retained across the clarification turn |
| 9 | Duplicate | same draft committed twice / retry after timeout | second returns existing record | **no second row** | "Already recorded" | `sc09_idempotent` | exactly 1 row for the key; 2nd response `duplicate` |
| 10 | Cancel | clerk says "no, cancel" | draft discarded | none; draft `cancelled_at` set | returns to idle, clean | `sc10_cancel` | no dispatch row; draft not committable afterwards |
| 11 | Network loss | socket drops mid-session | queue audio + state in IndexedDB, flag pending sync; on reconnect replay to **propose**, require confirmation | none until confirmed | offline banner + queued count | `sc11_offline` | no commit without a post-reconnect confirmation |
| 12 | Gemini failure | upstream 5xx / timeout | useful error, keep clerk input, offer retry or manual entry | none | error + "Type it instead" | `sc12_api_failure` | no partial dispatch row, input preserved |
| 13 | DB failure | commit raises mid-transaction | rollback, no false success | none (atomic) | failure state, retry safe | `sc13_db_failure` | `dispatched_qty` unchanged after failure |
| 14 | Accounts visibility | after scenario 2 | record appears unbilled with right qty and balance | read only | accounts row correct | `sc14_accounts_view` | API list matches DB exactly |
| 15 | CSV export | export unbilled | only intended rows, stable columns, quoting, BOM | none | download | `sc15_csv` | re-import into a CSV parser round-trips, incl. a note containing a comma, a quote and Devanagari text |
| 16 | **Mid-sentence interruption** | agent reading back; clerk cuts in "no wait, make it 38" | playback stops within 300 ms, `barge_in` logged, re-propose at 38, pending recalculated to 22, new read-back | none until new confirm | draft updates live | `sc16_interruption` | old draft hash invalid; only 38 committable |
| 17 | **Language code-switch** | "Order 1024 ke against 40 piece bhej diya" | same flow, reply in same language | normal | normal | `sc17_code_switch` | field extraction equal to English control utterance |
| 18 | **Model asserts false confirmation** | model calls `commit_dispatch` with no clerk assent | backend returns `awaiting_confirmation` | **none** | agent re-asks | `sc18_false_confirm` | zero writes; action log records the refusal |

Scenarios 16–18 are not in my original brief — they come from the deck and from PS 02, and 18 is the single most important safety test in the project.

---

## 6. PHASED PLAN — EXECUTE IN ORDER, STOP AFTER EACH

Every phase has the same ten sections. Produce all ten in your end-of-phase report.

**Universal end-of-phase gate (run every time):**
```
make lint        # ruff + mypy + tsc + eslint
make test        # unit + api + db + integration
make e2e         # Playwright, from Phase 4 onward
docker compose up -d db && make dev   # app actually starts
```
then: inspect logs for errors/warnings, walk the user journey manually, confirm nothing previously working broke, append to `IMPLEMENTATION_NOTES.md`, update `README.md`, and report **what passed and what failed**. Do not open the next phase.

---

### Phase 0 — Inspection and plan *(no application code)*
1. **Objective:** know what exists before touching it.
2. **Tasks:** list the repo tree; identify any existing framework/files/functionality; read `package.json`/`pyproject.toml`/lockfiles; check Python, Node, Docker, Postgres availability; read §1–§5 of this file; list every ambiguity you find beyond §2.
3. **Files changed:** `IMPLEMENTATION_NOTES.md` (new), `PHASE0_PLAN.md` (new). **No source files.**
4. **Instructions:** do not overwrite or delete anything without listing it first. If the repo is non-empty, map existing code onto the target layout in §4.1 rather than wiping it.
5. **Commands:** `ls -la`, `git log --oneline -20`, `python --version`, `node --version`, `docker --version`.
6. **Tests:** none.
7. **Expected result:** a plan mapping each §3 traceability row to a phase.
8. **Manual validation:** I read `PHASE0_PLAN.md` and approve.
9. **Risks:** silently discarding existing work; inventing requirements.
10. **Checklist:** ☐ tree listed ☐ stack feasible ☐ ambiguities listed ☐ plan maps to §3 ☐ nothing overwritten.

### Phase 1 — Foundation
1. **Objective:** both apps start, talk to each other, and to Postgres.
2. **Tasks:** scaffold `backend/` and `frontend/` per §4.1; `docker-compose.yml` with Postgres 16 + `pg_trgm`; `config.py` from env; `/health`, `/health/db`; CORS; a global exception handler returning `{code,message}` without stack traces or secrets; `Makefile`; `.env.example`; PWA manifest + service worker registration.
3. **Files:** `docker-compose.yml`, `Makefile`, `backend/app/{main,config,db}.py`, `backend/app/api/health.py`, `backend/.env.example`, `frontend/` scaffold, `theme.css` with §4.7 tokens.
4. **Instructions:** pydantic-settings only; no literal credentials anywhere; `.env` in `.gitignore`.
5. **Commands:** `docker compose up -d db`, `make dev`.
6. **Tests:** `test_health_ok`, `test_health_db_ok`, `test_unknown_route_404_shape`, `test_error_handler_hides_internals`.
7. **Expected:** 4 passing; `GET /health/db` returns `{"db":"ok","migration":"<head>"}`.
8. **Manual:** open the PWA on a phone viewport; it loads and shows the VoiceDC shell.
9. **Risks:** CORS misconfiguration later blocking the WebSocket; forgetting `pg_trgm`.
10. **Checklist:** ☐ both start ☐ health green ☐ no secrets ☐ theme tokens in place ☐ lint clean.

### Phase 2 — Schema and seed data
1. **Objective:** the data model from §4.4 exists, with constraints that make bad states impossible.
2. **Tasks:** SQLAlchemy models; Alembic initial migration; seed script.
3. **Seed data (use exactly this — the demo depends on it):**
   - Customers: `ABC Traders` (aliases `ABC`, `A B C Traders`), `Sample Co A`, `Sample Co B`, `Shree Metals`, `Shree Metal Works` *(deliberate near-duplicate for scenario 5)*
   - Order `1024` / ABC Traders / M8 Flange Bolt / ordered 60 / dispatched 0 → **scenario 1, 2, 6, 16**
   - Order `1031` / ABC Traders / M10 Hex Nut / ordered 25 → **scenario 5 (ambiguous by customer)**
   - Order `1019` / Sample Co A / ordered 100 / dispatched 0 → **scenario 3 (two partials)**
   - Order `1011` / Sample Co B / ordered 20 / dispatched 0 → **scenario 7 (over-qty)**
   - Order `1007` / Shree Metals / ordered 50 / dispatched 50 → closed, for a "nothing pending" path
   - Users: `clerk/1111`, `accounts/2222`, `supervisor/3333` (PIN hashes, documented in README as demo-only)
4. **Instructions:** never make `pending_qty` writable; keep `ordered_qty` out of every UPDATE statement in the codebase.
5. **Commands:** `make migrate`, `make seed`.
6. **Tests:** `test_pending_generated`, `test_no_over_dispatch_constraint` (expect `IntegrityError`), `test_negative_qty_rejected`, `test_order_no_unique`, `test_idempotency_key_unique`, `test_seed_counts`.
7. **Expected:** 6 passing, including two that assert the DB *rejects* bad writes.
8. **Manual:** `psql` → `SELECT order_no, ordered_qty, dispatched_qty, pending_qty FROM …` shows the seed table above.
9. **Risks:** maintaining `dispatched_qty` outside a transaction; forgetting `ON DELETE` behaviour.
10. **Checklist:** ☐ migration up+down clean ☐ constraints proven by failing tests ☐ seed idempotent.

### Phase 3 — Business logic *(no AI yet)*
1. **Objective:** the whole dispatch rulebook works with zero Gemini involvement.
2. **Tasks:** `order_service.lookup` (exact order_no → fuzzy order_no → customer+alias trigram → multi-match); `dispatch_service.propose` (validate, compute pending_after, build `read_back`, hash, persist draft with TTL); `.confirm` (tap); `.commit` (the §4.3 gate, in one transaction); idempotency; `action_log.timed()` context manager writing `latency_ms`.
3. **Files:** `services/*`, `api/orders.py`, `api/dispatch.py`, `schemas/*`.
4. **Instructions:** `read_back` is generated **by the backend**, never by the model. One canonical JSON serialisation for hashing (sorted keys, no whitespace). `SELECT … FOR UPDATE` on the order line inside commit.
5. **Commands:** `make test`.
6. **Tests:** all of scenarios 1,2,3,4,5,6,7,8,9,10,13,18 at service + API level — **before any AI code exists**; plus `test_read_back_string_matches_draft`, `test_draft_hash_changes_on_edit`, `test_draft_expiry`, `test_concurrent_commits_one_wins`.
7. **Expected:** ≥ 20 tests passing. Scenario 18 passes here already, because the gate is backend-side.
8. **Manual:** drive the full flow with `curl` only; record the transcript in `IMPLEMENTATION_NOTES.md`.
9. **Risks:** computing pending in Python instead of reading the generated column; race between two commits.
10. **Checklist:** ☐ every business rule tested without AI ☐ concurrency test passes ☐ action log rows written with latency.

### Phase 4 — Core frontend *(mock data, no Gemini)*
1. **Objective:** every screen in §1.7 works end-to-end against the Phase 3 API.
2. **Tasks:** Login; Live session shell (mic control, status chip, transcript area, **action log with ms**, session timer); Confirm screen exactly as the deck; blocked / ambiguous / missing-field / success / failure / loading / empty states; History; a **typed-instruction input** that posts to `/api/dispatch/propose` so the whole journey is demonstrable without audio.
3. **Files:** `screens/*`, `components/*`, `lib/api.ts`.
4. **Instructions:** mobile-first; follow §4.7 exactly; every state reachable from a dev state-switcher for screenshots.
5. **Commands:** `make dev`, `make e2e`.
6. **Tests:** vitest component tests for `DraftCard`, `ActionLog`, `OrderPicker`; Playwright `e2e_typed_happy_path`, `e2e_blocked_state`, `e2e_ambiguous_pick`, `e2e_cancel`.
7. **Expected:** 4 e2e green at 390×844.
8. **Manual:** walk scenarios 1,2,5,7,10 by typing. Compare screens against §1.7 side by side.
9. **Risks:** building a generic admin dashboard; losing the action log because it "looks technical" — it is scored, keep it.
10. **Checklist:** ☐ all 7 UI states ☐ matches deck ☐ typed path works ☐ 48 px targets.

### Phase 5 — Gemini Live API integration
1. **Objective:** real audio-to-audio with function calling, through the relay.
2. **Tasks:** **first, read the current official Live API documentation** and record in `IMPLEMENTATION_NOTES.md` the exact model ID, SDK + version, session-setup message, audio in/out encodings and sample rates, tool-declaration schema, tool-response schema, input-transcription flag, and interruption/`interrupted` semantics. Then: `live/relay.py`, `live/tools.py` (the three tools in §4.3 wired to Phase 3 services), `live/prompts.py`, AudioWorklet capture + resample, playback queue, token accounting into `voice_sessions`, `live/mock_engine.py` (deterministic regex/rule parser over typed text or fixture transcripts) selected by `GEMINI_MODE`.
3. **Files:** `backend/app/live/*`, `frontend/src/audio/*`, `frontend/src/lib/ws.ts`.
4. **Instructions:** the model gets **no DB handle**. Every tool result is a plain dict from a Phase 3 service. Every tool invocation writes an `agent_actions` row with `latency_ms`. In mock mode set `is_mock=true` on every action row, every API response, and show a `MOCK` chip in the UI.
5. **Commands:** `GEMINI_MODE=mock make test`, then `GEMINI_MODE=live make dev`.
6. **Tests:** `test_tool_declarations_match_schema`, `test_tool_dispatcher_routes`, `test_mock_engine_scenarios_1_to_10`, `test_relay_forwards_audio_frames`, `test_malformed_tool_args_rejected`, `test_model_cannot_commit_without_gate` (scenario 18 again, now through the tool path), `test_token_usage_recorded`.
7. **Expected:** full mock suite green; live mode produces an audible reply and a populated action log.
8. **Manual:** speak scenario 1 in English, then scenario 17 code-switched. Record both action logs in notes.
9. **Risks:** writing SDK calls from memory; using `MediaRecorder`; sample-rate mismatch producing chipmunk audio; leaking the key to the client.
10. **Checklist:** ☐ docs read and cited in notes ☐ audio both ways ☐ tools fire ☐ mock labelled ☐ no key in browser bundle (`grep` the built assets).

### Phase 6 — Clarification, correction, confirmation
1. **Objective:** the human-in-the-loop behaviours that make this PS 02 and not a dictation app.
2. **Tasks:** clarification loop preserving already-known fields; multi-match selection by spoken number or tap; mid-sentence **barge-in** (stop playback, send `barge_in`, invalidate draft hash, re-propose); correct/cancel; the voice-confirmation verifier (affirmative/negative token lists per §4.3, window-bounded, transcript-based).
3. **Files:** `live/relay.py`, `services/dispatch_service.py`, `screens/LiveSession.tsx`.
4. **Instructions:** barge-in must stop audio playback client-side immediately, not wait for the server. A negative token inside the window cancels the gate even if an affirmative follows later in the same breath — require a fresh read-back.
5. **Commands:** `make test`, `make e2e`.
6. **Tests:** scenarios 5, 6, 8, 10, 16, 18 end-to-end in mock mode; `test_barge_in_latency_under_300ms`; `test_negative_then_positive_requires_new_readback`.
7. **Expected:** all exception scenarios from §5 that do not need network/AI failure injection are green.
8. **Manual:** speak the deck's exact line, then interrupt with "no wait, make it 38". Pending must become 22.
9. **Risks:** accepting the model's claim of confirmation (forbidden); losing extracted fields on each clarification turn.
10. **Checklist:** ☐ 38/22 works by voice ☐ choices work by voice and tap ☐ fields retained ☐ gate unbreakable.

### Phase 7 — Accounts dashboard and export
1. **Objective:** the record reaches the people who bill it.
2. **Tasks:** unbilled list (Order | Customer | Qty | Status); search by order/customer and date filter; detail view linking to the originating session's action log; CSV export per §4.5; Tally XML stub behind an `untested` label; supervisor `ActionLogPanel`.
3. **Files:** `api/accounts.py`, `api/export.py`, `screens/Accounts.tsx`, `screens/DispatchDetail.tsx`, `components/ActionLogPanel.tsx`.
4. **Instructions:** the list is a projection of the DB — never cache or recompute quantities in the frontend. `needs_review` = any dispatch whose session logged an error or that was committed from an offline replay.
5. **Commands:** `make test`, `make e2e`.
6. **Tests:** scenarios 14, 15; `test_csv_quoting_special_chars` (comma, double-quote, newline, Devanagari, empty field), `test_csv_only_unbilled`, `test_filter_by_date_range`, `test_detail_links_session_actions`.
7. **Expected:** CSV parses byte-identically after a round-trip through `csv.DictReader`.
8. **Manual:** record a dispatch by voice, refresh accounts, export, open in a spreadsheet app.
9. **Risks:** claiming Tally compatibility; floating-point drift in quantities (use `Decimal` end to end).
10. **Checklist:** ☐ list matches DB ☐ CSV robust ☐ Tally labelled untested in UI **and** README ☐ supervisor log visible.

### Phase 8 — Offline and resilience
1. **Objective:** nothing is lost, and nothing is saved behind the clerk's back.
2. **Tasks:** IndexedDB queue (audio blob + typed fallback + captured_at + idempotency key); offline banner with queued count; reconnect/backoff on the WebSocket; `/api/offline/sync` replaying into **propose** only; Gemini failure → preserve input + offer manual entry; DB failure → rollback + safe retry; duplicate suppression after reconnect.
3. **Files:** `lib/idb.ts`, `lib/sync.ts`, `components/OfflineBanner.tsx`, `api/offline.py`, `services/dispatch_service.py`.
4. **Instructions:** a queued item becomes `awaiting_confirmation`, never `committed`, without a fresh human confirmation. Reuse the original idempotency key so a replay cannot double-write.
5. **Commands:** `make test`, `make e2e` with network throttling/offline in Playwright.
6. **Tests:** scenarios 11, 12, 13, 9; `test_replay_reuses_idempotency_key`, `test_queued_item_never_auto_commits`, `test_ws_reconnect_backoff`.
7. **Expected:** offline → reconnect → confirm → exactly one dispatch row.
8. **Manual:** turn off Wi-Fi mid-session, speak, reconnect, confirm.
9. **Risks:** auto-committing on reconnect (fails the brief and the deck); unbounded retry loops.
10. **Checklist:** ☐ no duplicates ☐ no unapproved commits ☐ input preserved ☐ banner accurate.

### Phase 9 — End-to-end testing
1. **Objective:** prove all 18 scenarios, in both modes.
2. **Tasks:** complete the suite (unit, API, DB, integration, e2e); a multilingual accuracy harness (fixture audio or transcripts: 10 utterances × English / Hinglish / Kannada-mix / Telugu-mix → extraction accuracy table); a noise test (clean vs. background-noise fixture); latency measurement per step written into the notes; regression run.
3. **Files:** `tests/**`, `tests/fixtures/audio/*`, `REPORTS/accuracy.md`, `REPORTS/latency.md`.
4. **Instructions:** report failures honestly — a measured 78% on Telugu is a better hackathon artefact than an unmeasured claim of 97%.
5. **Commands:** `make test && make e2e && make report`.
6. **Tests:** all 18 scenarios + full regression.
7. **Expected:** all critical scenarios pass; accuracy and latency tables exist with real numbers.
8. **Manual:** mobile viewport pass; one full run on a real phone over LAN if possible.
9. **Risks:** flaky audio e2e — gate CI on mock mode, keep live-mode runs manual and logged.
10. **Checklist:** ☐ 18/18 ☐ accuracy table ☐ latency table ☐ no regressions.

### Phase 10 — Demo readiness
1. **Objective:** a stranger can run the demo from a cold start.
2. **Tasks:** reset-and-seed command; documented demo login; `GEMINI_MODE` switch documented with a visible `MOCK` chip; a scripted 100-second demo sequence; human-readable error states; README with setup, run, demo script, known limitations, and what is *not* implemented.
3. **Files:** `README.md`, `DEMO.md`, `Makefile` (`make demo-reset`).
4. **Instructions:** the README's limitations section must state plainly: Tally import untested, impact numbers unmeasured, Cloud Run deployment not performed, accuracy figures are from the Phase 9 harness only.
5. **Commands:** `make demo-reset && make dev` from a clean clone.
6. **Tests:** `test_demo_reset_idempotent`; full e2e after reset.
7. **Expected:** cold start → working demo with no undocumented steps.
8. **Manual:** wipe the DB volume, clone fresh, follow README verbatim, time it.
9. **Risks:** demo depending on a hand-made DB state.
10. **Checklist:** ☐ cold start works ☐ demo script timed ☐ limitations honest ☐ mock/live switch obvious.

---

## 7. SECURITY AND DATA INTEGRITY

- API keys in backend env only; `grep -r "AIza\|GEMINI" frontend/dist` must return nothing.
- Validate every request with pydantic; reject unknown fields.
- All quantity validation server-side; the generated column + check constraint are the last line of defence.
- One transaction per commit, `SELECT … FOR UPDATE` on the order line.
- `UNIQUE` idempotency key; replays return the existing record.
- Never trust model-supplied `order_id`, `pending_qty`, or confirmation claims — re-read from the DB.
- Accounts endpoints return only fields the CSV needs; no phone numbers or unrelated customer data in the clerk app.
- Errors return `{code, message}`; stack traces and env values never reach the client.
- Demo auth: PIN + JWT, clearly documented as demo-grade in the README. Do not present it as production auth.

---

## 8. FINAL ACCEPTANCE CRITERIA

The prototype is complete only when this journey works end to end:

1. Clerk opens VoiceDC on a phone → 2. starts a session and speaks naturally → 3. Gemini interprets via the Live API → 4. backend finds the order by tool call → 5. backend validates quantity against pending → 6. the draft is shown **and read back aloud** → 7. clerk corrects if needed (including mid-sentence) → 8. clerk confirms by voice or tap → 9. backend commits in one transaction → 10. pending updates correctly → 11. accounts sees the unbilled record → 12. CSV exports cleanly → 13. the action log shows every step with latency.

Plus all of: partial dispatch, multiple partials, unknown order, ambiguous order, qty over pending, misheard-quantity correction, mid-sentence interruption, duplicate prevention, cancellation, network loss and recovery, Gemini failure, DB failure, false-confirmation refusal.

**A feature with a UI but no tested behaviour is not complete.** Say so in the report rather than marking it done.

---

## APPENDIX A — How to drive this with Claude Code

1. Save this file as `IMPLEMENTATION_PROMPT.md` at the repo root and commit it.
2. Turn 1: *"Read IMPLEMENTATION_PROMPT.md fully. Execute Phase 0 only. Stop and report."*
3. Review `PHASE0_PLAN.md`. Correct anything wrong **before** code exists — it is cheapest here.
4. Turn N: *"Execute Phase N. Run the universal gate. Stop and report what passed and what failed."*
5. On a failure: *"Do not proceed. Explain the failure, find the root cause, fix it, re-run that test plus the regression suite, and report."*
6. If it drifts into unrequested features: *"That is not in §1 of IMPLEMENTATION_PROMPT.md. Revert it and continue the current phase."*
7. Before Phase 5, confirm `GEMINI_API_KEY` is set and remind it of rule 8 (read the live docs, do not write the SDK from memory).
8. Keep `IMPLEMENTATION_NOTES.md` under version control — it is your evidence trail for the judges.

**Phase order:** strictly 0 → 10. The only safe parallelism is Phase 4 frontend work alongside Phase 3 backend work, and only if Phase 3's API contract is frozen first.

## APPENDIX B — Environment and prerequisites checklist

| Variable | Where | Example / note |
|---|---|---|
| `DATABASE_URL` | backend | `postgresql+asyncpg://voicedc:voicedc@localhost:5432/voicedc` |
| `GEMINI_API_KEY` | backend only | never in frontend, never committed |
| `GEMINI_MODE` | backend | `mock` \| `live` |
| `GEMINI_LIVE_MODEL` | backend | pin the exact ID from the docs in Phase 5 |
| `AUDIO_IN_SAMPLE_RATE` / `AUDIO_OUT_SAMPLE_RATE` | backend+frontend | confirm against docs |
| `DRAFT_TTL_SECONDS` | backend | `300` |
| `CONFIRM_WINDOW_SECONDS` | backend | `20` |
| `MAX_SESSION_SECONDS` | backend | `180` (cost guard) |
| `APP_SECRET` | backend | JWT signing |
| `DEMO_PINS` | backend | documented demo-only |
| `ALLOWED_ORIGINS` | backend | include the vite dev origin |
| `LOG_LEVEL` | backend | `INFO` |
| `VITE_API_BASE` / `VITE_WS_BASE` | frontend | no secrets |

Prerequisites: Docker + compose, Python 3.11+, Node 20+, a Gemini API key with Live API access, a phone or mobile emulator with microphone permission, HTTPS or `localhost` (getUserMedia requires a secure context).

## APPENDIX C — What must be demonstrated live

1. A real voice dispatch, start to saved record, with the action log visible on screen.
2. A **mid-sentence correction** ("no wait, make it 38") with pending recalculating to 22.
3. A **multilingual** utterance — English code-switched with Hindi, Kannada or Telugu.
4. A **real backend action** — the accounts list updating from the database, not a mock.
5. An **exception path** — quantity over pending, blocked with the pending quantity spoken aloud.
6. **Visible latency** per step and the agent action log.
7. The cost figure for that session, taken from recorded tokens rather than the slide estimate.
8. CSV export opening cleanly — described as "for review", with Tally import stated as untested.

Items 2–6 are the PS 02 demo requirements verbatim. A demo missing any of them loses points that the build has already earned.
