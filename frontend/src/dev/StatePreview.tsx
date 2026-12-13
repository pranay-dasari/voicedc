/** Development only (`?preview`): every screen state with made-up data, for screenshots. */
import { useState } from "react";

import { MockChip } from "../components/MockChip";
import { EMPTY_FORM } from "../components/TypedEntry";
import type { ActionRow, Choice, Draft } from "../lib/types";
import { HistoryView } from "../screens/History";
import { Login } from "../screens/Login";
import { SessionView, type Handlers, type View } from "../screens/SessionView";

const nothing = () => undefined;
const openedAt = Date.now();
const handlers: Handlers = {
  toggle: nothing,
  change: nothing,
  clearSelected: nothing,
  submit: nothing,
  pick: nothing,
  backToEntry: nothing,
  useMaximum: nothing,
  save: nothing,
  cancel: nothing,
  another: nothing,
};

const choice = (n: number, order_no: string, item: string, pending: number): Choice => ({
  n,
  order_line_id: n,
  order_no,
  customer: "ABC Traders",
  item,
  ordered_qty: pending,
  pending_qty: pending,
  unit: "pieces",
});

const draft: Draft = {
  status: "ok",
  draft_id: "preview",
  draft_hash: "preview",
  idempotency_key: "preview",
  order_no: "1024",
  customer: "ABC Traders",
  item: "M8 Flange Bolt",
  unit: "pieces",
  ordered_qty: 60,
  already_dispatched: 0,
  dispatch_now: 40,
  pending_after: 20,
  vehicle_no: null,
  note: "Balance planned for tomorrow",
  read_back: "Order 1024, ABC Traders. 40 of 60. 20 pending. Save?",
  similar_recent: false,
  is_mock: true,
};

const actions: ActionRow[] = [
  ["extract", 120],
  ["lookup_order", 85],
  ["validate", 12],
  ["read_back", null],
].map(([action, latency], index) => ({
  seq: index + 1,
  actor: "backend",
  action: action as string,
  detail: {},
  latency_ms: latency as number | null,
  is_mock: true,
  at: "2026-12-03T16:44:03Z",
}));

const VIEWS: Record<string, View> = {
  idle: { name: "idle" },
  entry: { name: "entry" },
  "missing field": { name: "entry", notice: { tone: "warning", text: "Which order?" } },
  "unknown order": {
    name: "entry",
    notice: { tone: "warning", text: "I could not find that order. Please repeat or spell it." },
  },
  loading: { name: "loading", label: "Looking up the order…" },
  ambiguous: {
    name: "choices",
    result: {
      status: "ambiguous",
      reason: "multiple_matches",
      read_back: "I found 2 matching orders. Which one?",
      choices: [choice(1, "1024", "M8 Flange Bolt", 60), choice(2, "1031", "M10 Hex Nut", 25)],
    },
  },
  confirm: { name: "confirm", draft },
  "confirm (voice layout)": { name: "confirm", draft },
  blocked: {
    name: "blocked",
    blocked: {
      status: "blocked",
      reason: "quantity_exceeds_pending",
      order_no: "1011",
      max_allowed: 20,
      pending_qty: 20,
      read_back: "Only 20 pieces are pending on order 1011. Shall I record 20?",
    },
  },
  success: {
    name: "saved",
    result: {
      status: "saved",
      dispatch_id: 1,
      order_no: "1024",
      dispatched_qty: 40,
      pending_qty: 20,
      billing_status: "to_bill",
      is_mock: true,
    },
  },
  failure: {
    name: "failure",
    message: "The save did not complete. It is safe to retry.",
    retry: nothing,
  },
};

const OTHERS = ["login", "listening (voice layout)", "history", "history empty", "history loading"];

export function StatePreview() {
  const [name, setName] = useState(
    () => new URLSearchParams(location.search).get("preview") || "confirm",
  );
  const voice = name.includes("voice layout");
  const view = name.startsWith("listening") ? VIEWS.entry : VIEWS[name];
  return (
    <div className="mx-auto flex min-h-dvh max-w-md flex-col">
      <div className="flex items-center gap-2 bg-amber-pale p-2 text-sm">
        <MockChip />
        <span>Preview, made-up data</span>
        <select
          aria-label="Preview state"
          value={name}
          onChange={(event) => setName(event.target.value)}
          className="min-h-12 flex-1 rounded border bg-white px-2"
        >
          {[...Object.keys(VIEWS), ...OTHERS].map((option) => (
            <option key={option}>{option}</option>
          ))}
        </select>
      </div>
      {view && (
        <SessionView
          session={
            view.name === "idle" ? null : { session_id: "p", mode: "mock", startedAt: openedAt }
          }
          view={view}
          form={name === "missing field" ? { ...EMPTY_FORM, quantity: "40" } : EMPTY_FORM}
          selected={null}
          lines={[{ who: "you", text: "order 1024 · quantity 40" }]}
          actions={view.name === "idle" ? [] : actions}
          voice={voice}
          savedItems={[]}
          on={handlers}
        />
      )}
      {name === "login" && <Login onSignedIn={nothing} />}
      {name === "history" && (
        <HistoryView
          onRefresh={nothing}
          state={{
            rows: [
              {
                id: 1,
                order_no: "1024",
                customer: "ABC Traders",
                item: "M8 Flange Bolt",
                qty: 40,
                unit: "pieces",
                note: null,
                billing_status: "to_bill",
                is_mock: true,
                recorded_at: "2026-12-03T16:44:05Z",
              },
            ],
          }}
        />
      )}
      {name === "history empty" && <HistoryView onRefresh={nothing} state={{ rows: [] }} />}
      {name === "history loading" && <HistoryView onRefresh={nothing} state={{}} />}
    </div>
  );
}
