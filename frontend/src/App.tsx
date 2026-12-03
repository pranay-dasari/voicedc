import { useCallback, useEffect, useState } from "react";

import { StatusRow } from "./components/StatusRow";
import { fetchHealth, type ServiceHealth } from "./lib/api";

export function App() {
  const [health, setHealth] = useState<ServiceHealth | null>(null);

  const check = useCallback(() => {
    setHealth(null);
    void fetchHealth().then(setHealth);
  }, []);

  useEffect(() => {
    void fetchHealth().then(setHealth);
  }, []);

  return (
    <div className="mx-auto flex min-h-dvh max-w-md flex-col">
      <header className="bg-blue px-4 py-4 text-white">
        <h1 className="text-xl font-semibold">VoiceDC</h1>
      </header>
      <main className="flex flex-1 flex-col gap-4 p-4">
        <section className="rounded-xl bg-pale p-4" aria-live="polite">
          <h2 className="mb-2 font-semibold">System status</h2>
          <StatusRow label="Server" state={health?.api} />
          <StatusRow label="Database" state={health?.db} />
          {health?.migration && (
            <p className="mt-2 text-sm text-grey">Schema version {health.migration}</p>
          )}
        </section>
        <button
          type="button"
          onClick={check}
          disabled={health === null}
          className="min-h-12 rounded-lg bg-blue font-medium text-white active:bg-blue-deep disabled:opacity-60"
        >
          Check again
        </button>
        <p className="text-sm text-grey">Voice dispatch is not available in this build yet.</p>
      </main>
    </div>
  );
}
