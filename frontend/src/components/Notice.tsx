import type { ReactNode } from "react";

const TONES = {
  info:    "border-blue-mid bg-blue-light text-blue",
  warning: "border-amber-mid bg-amber-pale text-amber",
  error:   "border-red-mid bg-red-pale text-red",
  success: "border-green-mid bg-green-pale text-green",
} as const;

export type Tone = keyof typeof TONES;

export function Notice({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`rounded-xl border p-3 text-sm ${TONES[tone]}`}>
      {children}
    </div>
  );
}
