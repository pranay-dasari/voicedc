export type Status =
  | "not_started"
  | "typing"
  | "listening"
  | "checking"
  | "choosing"
  | "confirming"
  | "blocked"
  | "saved"
  | "failed";

const CHIPS: Record<Status, [string, string]> = {
  not_started: ["Not started", "bg-pale text-grey border-border"],
  typing:      ["Typed input", "bg-blue-light text-blue border-blue-mid"],
  listening:   ["Listening…", "bg-green-pale text-green border-green-mid"],
  checking:    ["Checking…", "bg-amber-pale text-amber border-amber-mid"],
  choosing:    ["Choose order", "bg-amber-pale text-amber border-amber-mid"],
  confirming:  ["Confirming", "bg-blue-light text-blue border-blue-mid"],
  blocked:     ["Blocked", "bg-red-pale text-red border-red-mid"],
  saved:       ["Saved ✓", "bg-green-pale text-green border-green-mid"],
  failed:      ["Failed", "bg-red-pale text-red border-red-mid"],
};

export function StatusChip({ status }: { status: Status }) {
  const [label, style] = CHIPS[status];
  return (
    <span
      data-testid="status-chip"
      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${style}`}
    >
      {status === "listening" && (
        <span className="inline-block size-1.5 animate-pulse rounded-full bg-green" />
      )}
      {label}
    </span>
  );
}
