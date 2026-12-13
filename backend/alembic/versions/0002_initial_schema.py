"""Initial schema, DDL as written in IMPLEMENTATION_PROMPT.md 4.4.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | None = None
depends_on: str | None = None

STATEMENTS = (
    """
CREATE TABLE users (
  id            BIGSERIAL PRIMARY KEY,
  name          TEXT NOT NULL,
  role          TEXT NOT NULL CHECK (role IN ('clerk','accounts','supervisor')),
  pin_hash      TEXT NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
)
    """,
    """
CREATE TABLE customers (
  id            BIGSERIAL PRIMARY KEY,
  name          TEXT NOT NULL,
  aliases       TEXT[] NOT NULL DEFAULT '{}',
  phone         TEXT,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
)
    """,
    """
CREATE INDEX customers_name_trgm ON customers USING gin (name gin_trgm_ops)
    """,
    """
CREATE TABLE items (
  id            BIGSERIAL PRIMARY KEY,
  sku           TEXT UNIQUE NOT NULL,
  name          TEXT NOT NULL,
  unit          TEXT NOT NULL DEFAULT 'pieces'
)
    """,
    """
CREATE TABLE sales_orders (
  id            BIGSERIAL PRIMARY KEY,
  order_no      TEXT UNIQUE NOT NULL,
  customer_id   BIGINT NOT NULL REFERENCES customers(id),
  order_date    DATE NOT NULL,
  status        TEXT NOT NULL DEFAULT 'open'
                CHECK (status IN ('open','part_dispatched','closed','cancelled')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
)
    """,
    """
CREATE TABLE order_lines (
  id             BIGSERIAL PRIMARY KEY,
  order_id       BIGINT NOT NULL REFERENCES sales_orders(id) ON DELETE CASCADE,
  item_id        BIGINT NOT NULL REFERENCES items(id),
  ordered_qty    NUMERIC(12,3) NOT NULL CHECK (ordered_qty > 0),
  dispatched_qty NUMERIC(12,3) NOT NULL DEFAULT 0 CHECK (dispatched_qty >= 0),
  unit           TEXT NOT NULL DEFAULT 'pieces',
  pending_qty    NUMERIC(12,3) GENERATED ALWAYS AS (ordered_qty - dispatched_qty) STORED,
  CONSTRAINT no_over_dispatch CHECK (dispatched_qty <= ordered_qty)
)
    """,
    """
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
)
    """,
    """
CREATE TABLE agent_actions (
  id            BIGSERIAL PRIMARY KEY,
  session_id    UUID NOT NULL REFERENCES voice_sessions(id) ON DELETE CASCADE,
  seq           INTEGER NOT NULL,
  actor         TEXT NOT NULL CHECK (actor IN ('model','backend','clerk','system')),
  action        TEXT NOT NULL,
  detail        JSONB NOT NULL DEFAULT '{}',
  latency_ms    INTEGER,
  is_mock       BOOLEAN NOT NULL DEFAULT false,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (session_id, seq)
)
    """,
    """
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
)
    """,
    """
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
)
    """,
    """
CREATE TABLE dispatch_lines (
  id             BIGSERIAL PRIMARY KEY,
  dispatch_id    BIGINT NOT NULL REFERENCES dispatches(id) ON DELETE CASCADE,
  order_line_id  BIGINT NOT NULL REFERENCES order_lines(id),
  qty            NUMERIC(12,3) NOT NULL CHECK (qty > 0),
  unit           TEXT NOT NULL DEFAULT 'pieces'
)
    """,
    """
CREATE TABLE offline_submissions (
  id              UUID PRIMARY KEY,
  user_id         BIGINT NOT NULL REFERENCES users(id),
  idempotency_key TEXT UNIQUE NOT NULL,
  captured_at     TIMESTAMPTZ NOT NULL,
  audio_ref       TEXT,
  typed_fallback  TEXT,
  status          TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending','processing','awaiting_confirmation','committed','failed','discarded')),
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
)
    """,
)

# Creation order; dropped in reverse so foreign keys never block a downgrade.
TABLES = (
    "users",
    "customers",
    "items",
    "sales_orders",
    "order_lines",
    "voice_sessions",
    "agent_actions",
    "dispatch_drafts",
    "dispatches",
    "dispatch_lines",
    "offline_submissions",
)


def upgrade() -> None:
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
