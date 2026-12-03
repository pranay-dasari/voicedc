type Props = { label: string; state: "ok" | "down" | undefined };

const STYLES = {
  ok: ["Connected", "bg-green-pale text-green"],
  down: ["Unavailable", "bg-red-pale text-red"],
  checking: ["Checking…", "bg-amber-pale text-ink"],
} as const;

export function StatusRow({ label, state }: Props) {
  const [text, style] = STYLES[state ?? "checking"];
  return (
    <div className="flex items-center justify-between py-1">
      <span>{label}</span>
      <span className={`rounded-full px-3 py-1 text-sm font-medium ${style}`}>{text}</span>
    </div>
  );
}
