/**
 * VoiceSocket — WebSocket client for the /ws/voice relay (spec §4.2).
 *
 * Usage:
 *   const sock = new VoiceSocket(wsBase, token, sessionId);
 *   sock.onDraft = (d) => setView({name:"confirm", draft:d});
 *   sock.connect("auto");
 */

import type { ActionRow, Blocked, Choice, Draft, Recorded } from "./types";

const WS_BASE: string =
  import.meta.env.VITE_WS_BASE ??
  `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}`;

export type WsStatus = "connecting" | "listening" | "thinking" | "speaking" | "reconnecting" | "idle";

export class VoiceSocket {
  // Outgoing-event callbacks
  onStatus?: (state: WsStatus, mock: boolean) => void;
  onTranscript?: (role: "user" | "agent", text: string, final: boolean) => void;
  onDraft?: (draft: Draft) => void;
  onCommitted?: (result: Recorded) => void;
  onBlocked?: (blocked: Blocked) => void;
  onChoices?: (orders: Choice[]) => void;
  onAction?: (row: Omit<ActionRow, "seq" | "at"> & { action: string }) => void;
  onAudio?: (b64: string) => void;
  onCancelled?: () => void;
  onError?: (code: string, message: string) => void;
  onClose?: () => void;

  private _ws: WebSocket | null = null;
  private _seq = 0;
  private _sessionId: string;
  private _token: string;
  private _closed = false;

  constructor(sessionId: string, token: string) {
    this._sessionId = sessionId;
    this._token = token;
  }

  connect(languageHint = "auto"): void {
    if (this._ws) return;
    const url = `${WS_BASE}/ws/voice?token=${encodeURIComponent(this._token)}`;
    const ws = new WebSocket(url);
    this._ws = ws;

    ws.onopen = () => {
      this._send({ type: "start", session_id: this._sessionId, language_hint: languageHint });
    };

    ws.onmessage = (e: MessageEvent) => {
      let frame: Record<string, unknown>;
      try {
        frame = JSON.parse(e.data as string) as Record<string, unknown>;
      } catch {
        return;
      }
      this._dispatch(frame);
    };

    ws.onclose = () => {
      this._ws = null;
      if (!this._closed) this.onClose?.();
    };

    ws.onerror = () => {
      this.onError?.("ws_error", "Connection error.");
    };
  }

  /** Send typed text (mock mode primary input path). */
  sendText(text: string): void {
    this._send({ type: "text", text });
  }

  /** Send a raw 16-bit PCM chunk as base64 (live mode). */
  sendAudio(pcm: ArrayBuffer): void {
    const bytes = new Uint8Array(pcm);
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    this._send({ type: "audio", seq: this._seq++, pcm: btoa(bin) });
  }

  bargeIn(): void {
    this._send({ type: "barge_in" });
  }

  tapConfirm(draftId: string): void {
    this._send({ type: "tap_confirm", draft_id: draftId });
  }

  cancel(): void {
    this._send({ type: "cancel" });
  }

  end(): void {
    this._closed = true;
    this._send({ type: "end" });
    this._ws?.close();
    this._ws = null;
  }

  get connected(): boolean {
    return this._ws?.readyState === WebSocket.OPEN;
  }

  // -------------------------------------------------------------------------

  private _send(obj: unknown): void {
    if (this._ws?.readyState === WebSocket.OPEN) {
      this._ws.send(JSON.stringify(obj));
    }
  }

  private _dispatch(frame: Record<string, unknown>): void {
    switch (frame.type) {
      case "status":
        this.onStatus?.(frame.state as WsStatus, Boolean(frame.mock));
        break;
      case "transcript":
        this.onTranscript?.(
          frame.role as "user" | "agent",
          String(frame.text),
          Boolean(frame.final),
        );
        break;
      case "draft":
        this.onDraft?.(frame.draft as Draft);
        break;
      case "committed":
        this.onCommitted?.(frame as unknown as Recorded);
        break;
      case "blocked":
        this.onBlocked?.(frame as unknown as Blocked);
        break;
      case "choices":
        this.onChoices?.(frame.orders as Choice[]);
        break;
      case "action":
        this.onAction?.(frame as never);
        break;
      case "audio":
        this.onAudio?.(String(frame.pcm));
        break;
      case "cancelled":
        this.onCancelled?.();
        break;
      case "error":
        this.onError?.(String(frame.code ?? "unknown"), String(frame.message ?? "Error."));
        break;
    }
  }
}

export function makeSocket(sessionId: string, token: string): VoiceSocket {
  return new VoiceSocket(sessionId, token);
}
