import type { Draft } from "../lib/types";

export function DraftCard({ draft }: { draft: Draft }) {
  const rows: [string, string | number, boolean?][] = [
    ["Order", `${draft.order_no} · ${draft.customer}`],
    ["Item", draft.item],
    ["Ordered", draft.ordered_qty],
    ...(draft.already_dispatched > 0
      ? [["Already sent", draft.already_dispatched] as [string, number]]
      : []),
    ["Dispatch now", draft.dispatch_now, true],
    ["Remaining after", draft.pending_after, true],
    ...(draft.vehicle_no ? [["Vehicle", draft.vehicle_no] as [string, string]] : []),
    ...(draft.note ? [["Note", draft.note] as [string, string]] : []),
  ];
  return (
    <div className="rounded-xl border-2 border-blue-mid bg-surface">
      <div className="border-b border-blue-mid bg-blue-light px-4 py-2">
        <p className="text-xs font-semibold uppercase tracking-wide text-blue">Draft · pending confirmation</p>
        <p className="font-mono text-xs text-grey">#{draft.draft_id.slice(0, 8)}</p>
      </div>
      <dl className="divide-y divide-border px-4">
        {rows.map(([label, value, strong]) => (
          <div key={label} className="flex items-baseline justify-between gap-4 py-2.5">
            <dt className="text-xs text-grey">{label}</dt>
            <dd className={strong ? "text-lg font-bold text-blue" : "text-sm font-medium text-ink text-right"}>
              {value}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
