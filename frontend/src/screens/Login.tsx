import { useState } from "react";

import { Button } from "../components/Button";
import { Notice } from "../components/Notice";
import { ApiFailure, login } from "../lib/api";
import type { Auth } from "../lib/types";

export function Login({ onSignedIn, notice }: { onSignedIn: (a: Auth) => void; notice?: string }) {
  const [name, setName] = useState("");
  const [pin, setPin] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      onSignedIn(await login(name.trim(), pin));
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : "Unexpected error.");
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-pale">
      {/* Top bar */}
      <div className="border-b border-border bg-surface px-5 py-4">
        <div className="flex items-center gap-2">
          <div className="flex size-7 items-center justify-center rounded-lg bg-blue">
            <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="white" strokeWidth="2.5">
              <path d="M4 14v-2a8 8 0 0 1 16 0v2" />
              <rect x="3" y="13" width="4" height="7" rx="1.5" />
              <rect x="17" y="13" width="4" height="7" rx="1.5" />
            </svg>
          </div>
          <span className="text-base font-semibold text-ink">VoiceDC</span>
        </div>
      </div>

      {/* Card */}
      <div className="flex flex-1 flex-col items-center justify-center px-4 py-8">
        <div className="w-full max-w-sm rounded-2xl border border-border bg-surface p-6 shadow-sm">
          <h2 className="mb-1 text-xl font-semibold text-ink">Sign in</h2>
          <p className="mb-5 text-sm text-grey">Warehouse clerk access</p>

          {notice && <div className="mb-4"><Notice tone="warning">{notice}</Notice></div>}
          {error && <div className="mb-4"><Notice tone="error">{error}</Notice></div>}

          <form
            className="flex flex-col gap-4"
            onSubmit={(event) => {
              event.preventDefault();
              void submit();
            }}
          >
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium uppercase tracking-wide text-grey">Name</label>
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                autoCapitalize="none"
                autoComplete="username"
                placeholder="e.g. Ravi Kumar"
                required
                className="h-11 rounded-lg border border-border bg-pale px-3 text-sm text-ink placeholder-grey/60 focus:border-blue focus:outline-none focus:ring-2 focus:ring-blue/20"
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-medium uppercase tracking-wide text-grey">PIN</label>
              <input
                type="password"
                inputMode="numeric"
                value={pin}
                onChange={(event) => setPin(event.target.value)}
                autoComplete="current-password"
                placeholder="4-digit PIN"
                required
                className="h-11 rounded-lg border border-border bg-pale px-3 text-sm text-ink placeholder-grey/60 focus:border-blue focus:outline-none focus:ring-2 focus:ring-blue/20"
              />
            </div>
            <Button type="submit" disabled={busy} className="mt-1 h-11 text-sm">
              {busy ? "Signing in…" : "Sign in"}
            </Button>
          </form>

          <p className="mt-4 text-center text-xs text-grey">Demo credentials: clerk / 1111</p>
        </div>
      </div>
    </div>
  );
}
