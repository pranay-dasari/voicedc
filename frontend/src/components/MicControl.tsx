type Props = { active: boolean; listening?: boolean; busy?: boolean; onToggle: () => void };

export function MicControl({ active, listening, busy, onToggle }: Props) {
  return (
    <div className="flex flex-col items-center gap-3 py-2">
      {/* Waveform or idle indicator */}
      <div className="flex h-10 items-center justify-center gap-[3px]">
        {listening ? (
          Array.from({ length: 11 }, (_, i) => (
            <span
              key={i}
              className="wave-bar inline-block w-[3px] rounded-full bg-blue"
              style={{ height: "8px" }}
            />
          ))
        ) : (
          <span className="text-sm text-grey">{active ? "Agent is processing…" : "Ready to start"}</span>
        )}
      </div>

      {/* Mic button */}
      <button
        type="button"
        onClick={onToggle}
        disabled={busy}
        aria-label={active ? "End session" : "Start session"}
        className={`flex size-20 items-center justify-center rounded-full transition-all duration-200 disabled:opacity-50 ${
          active
            ? "border-2 border-red-mid bg-red-pale text-red hover:bg-red/10"
            : "bg-blue text-white shadow-md hover:bg-blue-deep"
        } ${busy ? "" : "active:scale-95"}`}
      >
        {active ? (
          <svg viewBox="0 0 24 24" className="size-8" fill="none" stroke="currentColor" strokeWidth="2">
            <rect x="6" y="6" width="12" height="12" rx="2" />
          </svg>
        ) : (
          <svg viewBox="0 0 24 24" className="size-9" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M4 14v-2a8 8 0 0 1 16 0v2" />
            <rect x="3" y="13" width="4" height="7" rx="1.5" />
            <rect x="17" y="13" width="4" height="7" rx="1.5" />
          </svg>
        )}
      </button>

      <div className="text-center">
        <span className="text-sm font-medium text-ink">
          {active ? "End session" : "Start session"}
        </span>
        {!active && (
          <p className="mt-0.5 text-xs text-grey">Tap to begin recording dispatches</p>
        )}
        {active && !listening && (
          <p className="mt-0.5 text-xs text-grey">Use form below or speak (if mic is on)</p>
        )}
      </div>
    </div>
  );
}
