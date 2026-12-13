export type Line = { who: "you" | "voicedc"; text: string };

export function Transcript({ lines }: { lines: Line[] }) {
  if (lines.length === 0) return null;
  return (
    <section className="rounded-xl border border-border bg-surface p-3" aria-label="Transcript" aria-live="polite">
      <p className="mb-2 text-xs font-medium uppercase tracking-wide text-grey">Transcript</p>
      <ul className="space-y-2">
        {lines.slice(-4).map((line, index) => (
          <li key={index} className={`flex gap-2 text-sm ${line.who === "voicedc" ? "flex-row-reverse" : ""}`}>
            <span className={`rounded-lg px-3 py-1.5 leading-snug ${
              line.who === "you"
                ? "bg-pale text-ink"
                : "bg-blue text-white"
            }`}>
              {line.text}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
