const API_BASE: string = import.meta.env.VITE_API_BASE ?? "http://localhost:8000";

export type ServiceHealth = {
  api: "ok" | "down";
  db: "ok" | "down";
  migration: string | null;
};

async function getJson(path: string): Promise<Record<string, unknown> | null> {
  try {
    const response = await fetch(`${API_BASE}${path}`, { signal: AbortSignal.timeout(8000) });
    return response.ok ? ((await response.json()) as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

export async function fetchHealth(): Promise<ServiceHealth> {
  const [api, db] = await Promise.all([getJson("/health"), getJson("/health/db")]);
  return {
    api: api?.status === "ok" ? "ok" : "down",
    db: db?.db === "ok" ? "ok" : "down",
    migration: typeof db?.migration === "string" ? db.migration : null,
  };
}
