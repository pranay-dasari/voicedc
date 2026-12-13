import type {
  ActionRow,
  Auth,
  CommitResult,
  ConfirmResult,
  Draft,
  HistoryRow,
  LookupResult,
  ProposeResult,
  VoiceSession,
} from "./types";

const API_BASE: string = import.meta.env.VITE_API_BASE ?? "";

export class ApiFailure extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly status = 0,
  ) {
    super(message);
  }
}

async function request<T>(path: string, token?: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(10000),
    });
  } catch {
    throw new ApiFailure("network", "Cannot reach the server.");
  }
  const payload = (await response.json().catch(() => null)) as
    | (T & { code?: string; message?: string })
    | null;
  if (!response.ok || payload === null) {
    throw new ApiFailure(
      payload?.code ?? "bad_response",
      payload?.message ?? "Unexpected reply from the server.",
      response.status,
    );
  }
  return payload;
}

export const login = (name: string, pin: string) =>
  request<Auth>("/auth/demo-login", undefined, { name, pin });

export function client(token: string) {
  return {
    async startSession(): Promise<VoiceSession> {
      const created = await request<Omit<VoiceSession, "startedAt">>("/api/sessions", token, {});
      return { ...created, startedAt: Date.now() };
    },
    search(sessionId: string, orderRef: string, customer: string) {
      const query = new URLSearchParams({ session_id: sessionId });
      if (orderRef) query.set("order_ref", orderRef);
      if (customer) query.set("customer", customer);
      return request<LookupResult>(`/api/orders/search?${query}`, token);
    },
    propose(body: {
      session_id: string;
      order_line_id: number;
      quantity: string;
      vehicle_no: string | null;
      note: string | null;
    }) {
      return request<ProposeResult>("/api/dispatch/propose", token, body);
    },
    confirm(draft: Draft) {
      return request<ConfirmResult>(`/api/dispatch/${draft.draft_id}/confirm`, token, {
        draft_hash: draft.draft_hash,
      });
    },
    commit(draft: Draft) {
      return request<CommitResult>("/api/dispatch/commit", token, {
        draft_id: draft.draft_id,
        draft_hash: draft.draft_hash,
        idempotency_key: draft.idempotency_key,
      });
    },
    cancel(draft: Draft) {
      return request<{ status: string }>(`/api/dispatch/${draft.draft_id}/cancel`, token, {});
    },
    async actions(sessionId: string) {
      const body = await request<{ actions: ActionRow[] }>(
        `/api/sessions/${sessionId}/actions`,
        token,
      );
      return body.actions;
    },
    async history() {
      return (await request<{ dispatches: HistoryRow[] }>("/api/dispatches", token)).dispatches;
    },
  };
}

export type Client = ReturnType<typeof client>;
