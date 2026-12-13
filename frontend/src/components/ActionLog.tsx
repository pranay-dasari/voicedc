import type { ActionRow } from "../lib/types";

const LABELS: Record<string, string> = {
  extract: "Extract fields",
  lookup_order: "Order lookup",
  validate: "Qty validation",
  propose_dispatch: "Draft",
  read_back: "Read-back",
  confirm: "Confirm",
  commit_dispatch: "Save",
  barge_in: "Interrupted",
  error: "Error",
};

function latency(row: ActionRow): string {
  if (row.latency_ms !== null) return `${row.latency_ms}ms`;
  return row.action === "read_back" ? "pending" : "—";
}

export function ActionLog({ actions }: { actions: ActionRow[] }) {
  if (actions.length === 0) return null;
  return (
    <section className="rounded-xl border border-border bg-surface p-3" aria-label="Action log">
      <p className="mb-2 text-xs font-medium uppercase tracking-wide text-grey">Action log</p>
      <ol className="space-y-1">
        {actions.map((row) => (
          <li key={row.seq} className="flex items-baseline justify-between gap-2 text-xs">
            <span className={row.action === "error" ? "text-red" : "text-ink"}>
              {LABELS[row.action] ?? row.action}
              {(row.detail.outcome ?? row.detail.type) && (
                <span className="text-grey">
                  {" "}· {(row.detail.outcome ?? row.detail.type)!.replaceAll("_", " ")}
                </span>
              )}
              {row.is_mock && (
                <span className="ml-1.5 rounded-full border border-green-mid bg-green-pale px-1.5 py-0.5 text-[10px] font-semibold text-green">
                  MOCK
                </span>
              )}
            </span>
            <span className="shrink-0 font-mono text-grey">{latency(row)}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
