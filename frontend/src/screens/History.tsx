import { useCallback, useEffect, useState } from "react";

import { Button } from "../components/Button";
import { Header } from "../components/Header";
import { MockChip } from "../components/MockChip";
import { Notice } from "../components/Notice";
import { ApiFailure, type Client } from "../lib/api";
import type { HistoryRow } from "../lib/types";

const BILLING = {
  to_bill:      ["To bill", "border-amber-mid bg-amber-pale text-amber"],
  needs_review: ["Needs review", "border-red-mid bg-red-pale text-red"],
  billed:       ["Billed", "border-green-mid bg-green-pale text-green"],
} as const;

const when = new Intl.DateTimeFormat("en-IN", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Asia/Kolkata",
});

export type HistoryState = { rows?: HistoryRow[]; error?: string };

export function HistoryView({ state, onRefresh }: { state: HistoryState; onRefresh: () => void }) {
  return (
    <div className="flex min-h-screen flex-col bg-pale">
      <Header title="History" subtitle="Recorded dispatches" />
      <main className="flex flex-1 flex-col gap-3 p-4">
        {state.error && <Notice tone="error">{state.error}</Notice>}
        {!state.error && !state.rows && <Notice tone="info">Loading history…</Notice>}
        {state.rows?.length === 0 && (
          <div className="mt-8 text-center">
            <p className="text-grey">No dispatches recorded yet.</p>
          </div>
        )}
        <ul className="flex flex-col gap-2">
          {state.rows?.map((row) => (
            <li key={row.id} className="rounded-xl border border-border bg-surface p-4">
              <div className="mb-1 flex items-start justify-between gap-2">
                <div>
                  <span className="font-medium text-ink">Order {row.order_no}</span>
                  <span className="text-grey"> · {row.customer}</span>
                </div>
                <span className={`shrink-0 rounded-full border px-2 py-0.5 text-xs font-medium ${BILLING[row.billing_status][1]}`}>
                  {BILLING[row.billing_status][0]}
                </span>
              </div>
              <p className="text-sm text-ink">
                {row.qty} {row.unit} · {row.item}
              </p>
              <p className="mt-1.5 flex items-center gap-2 text-xs text-grey">
                {when.format(new Date(row.recorded_at))}
                {row.is_mock && <MockChip />}
              </p>
              {row.note && <p className="mt-1 text-xs text-grey">{row.note}</p>}
            </li>
          ))}
        </ul>
        <Button kind="outline" onClick={onRefresh} className="mt-1">
          Refresh
        </Button>
      </main>
    </div>
  );
}

export function History({ api, onExpired }: { api: Client; onExpired: () => void }) {
  const [state, setState] = useState<HistoryState>({});

  const load = useCallback(
    () =>
      api.history().then(
        (rows) => setState({ rows }),
        (error: unknown) => {
          if (error instanceof ApiFailure && error.status === 401) onExpired();
          else setState({ error: error instanceof ApiFailure ? error.message : "Unexpected error." });
        },
      ),
    [api, onExpired],
  );

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <HistoryView
      state={state}
      onRefresh={() => {
        setState({});
        void load();
      }}
    />
  );
}
