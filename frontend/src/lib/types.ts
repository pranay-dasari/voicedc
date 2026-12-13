export type Role = "clerk" | "accounts" | "supervisor";
export type Auth = { token: string; name: string; role: Role };
export type VoiceSession = { session_id: string; mode: "mock" | "live"; startedAt: number };

export type Choice = {
  n: number;
  order_line_id: number;
  order_no: string;
  customer: string;
  item: string;
  ordered_qty: number;
  pending_qty: number;
  unit: string;
};

export type LookupResult = {
  status: "found" | "ambiguous" | "not_found" | "nothing_pending";
  reason: string | null;
  choices: Choice[];
  read_back: string;
};

export type Draft = {
  status: "ok";
  draft_id: string;
  draft_hash: string;
  idempotency_key: string;
  order_no: string;
  customer: string;
  item: string;
  unit: string;
  ordered_qty: number;
  already_dispatched: number;
  dispatch_now: number;
  pending_after: number;
  vehicle_no: string | null;
  note: string | null;
  read_back: string;
  similar_recent: boolean;
  is_mock: boolean;
};

export type Blocked = {
  status: "blocked";
  reason: string;
  order_no: string;
  max_allowed: number;
  pending_qty: number;
  read_back: string;
};

export type Recorded = {
  status: "saved" | "duplicate";
  dispatch_id: number;
  order_no: string;
  dispatched_qty: number;
  pending_qty: number;
  billing_status: string;
  is_mock: boolean;
};

export type ProposeResult = Draft | Blocked | Recorded | { status: "not_found"; read_back: string };

export type CommitResult =
  | Recorded
  | Blocked
  | {
      status:
        | "draft_expired"
        | "draft_changed"
        | "draft_cancelled"
        | "awaiting_confirmation"
        | "idempotency_key_mismatch";
    };

export type ConfirmResult =
  | Recorded
  | { status: "confirmed" }
  | { status: "draft_expired" | "draft_changed" | "draft_cancelled" };

export type ActionRow = {
  seq: number;
  actor: string;
  action: string;
  detail: { outcome?: string; type?: string };
  latency_ms: number | null;
  is_mock: boolean;
  at: string;
};

export type SavedItem = {
  seq: number;
  order_no: string;
  item: string;
  qty: number;
  unit: string;
};

export type HistoryRow = {
  id: number;
  order_no: string;
  customer: string;
  item: string;
  qty: number;
  unit: string;
  note: string | null;
  billing_status: "to_bill" | "needs_review" | "billed";
  is_mock: boolean;
  recorded_at: string;
};
