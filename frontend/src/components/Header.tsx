import { MockChip } from "./MockChip";

export function Header({ title, mock, subtitle }: { title: string; mock?: boolean; subtitle?: string }) {
  return (
    <header className="flex items-center justify-between gap-3 border-b border-border bg-surface px-4 py-3">
      <div>
        <h1 className="text-base font-semibold text-ink">{title}</h1>
        {subtitle && <p className="text-xs text-grey">{subtitle}</p>}
      </div>
      {mock && <MockChip />}
    </header>
  );
}
