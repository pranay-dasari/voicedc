import { useCallback, useEffect, useRef, useState } from "react";

import { PcmPlayer } from "../audio/player";
import type { Line } from "../components/Transcript";
import { EMPTY_FORM, type Form } from "../components/TypedEntry";
import { ApiFailure, type Client } from "../lib/api";
import type {
  ActionRow,
  Choice,
  CommitResult,
  Draft,
  LookupResult,
  ProposeResult,
  Recorded,
  SavedItem,
  VoiceSession,
} from "../lib/types";
import { makeSocket, type VoiceSocket } from "../lib/ws";
import { SessionView, type View } from "./SessionView";

const QUANTITY = /^\d{1,9}(\.\d{1,3})?$/;
const STALE = "That draft can no longer be saved. Check the order again.";

type Props = { api: Client; token: string; onExpired: () => void };

export function LiveSession({ api, token, onExpired }: Props) {
  const [session, setSession] = useState<VoiceSession | null>(null);
  const [view, setView] = useState<View>({ name: "idle" });
  const [form, setForm] = useState<Form>(EMPTY_FORM);
  const [selected, setSelected] = useState<Choice | null>(null);
  const [lines, setLines] = useState<Line[]>([]);
  const [actions, setActions] = useState<ActionRow[]>([]);
  const [voice, setVoice] = useState(false);

  const [savedItems, setSavedItems] = useState<SavedItem[]>([]);
  const draftRef = useRef<Draft | null>(null);

  const wsRef = useRef<VoiceSocket | null>(null);
  // Mic-related refs (live mode)
  const micRef = useRef<MediaStream | null>(null);
  const workletRef = useRef<AudioWorkletNode | null>(null);
  const ctxRef = useRef<AudioContext | null>(null);
  const playerRef = useRef<PcmPlayer | null>(null);
  // true while the agent is streaming audio; cleared on barge-in or stop
  const agentSpeakingRef = useRef(false);

  const say = (who: Line["who"], text: string) => setLines((all) => [...all, { who, text }]);

  const addToLog = (result: Recorded, draft: Draft | null) => {
    setSavedItems((prev) => [
      ...prev,
      {
        seq: prev.length + 1,
        order_no: result.order_no,
        item: draft?.item ?? "—",
        qty: result.dispatched_qty,
        unit: draft?.unit ?? "",
      },
    ]);
  };

  const refreshLog = useCallback(
    async (sid: string) => {
      try {
        setActions(await api.actions(sid));
      } catch {
        // log refresh must never disturb the main flow
      }
    },
    [api],
  );

  // -------------------------------------------------------------------------
  // WebSocket wiring — opened when a session starts, closed when it ends.
  // -------------------------------------------------------------------------

  function wireSocket(sock: VoiceSocket, _sid: string, sessionMode: "mock" | "live") {
    sock.onStatus = (_state, _mock) => {
      // Status chip is driven by the view state machine; transcript/actions drive the log.
    };
    sock.onTranscript = (role, text, _final) => {
      say(role === "user" ? "you" : "voicedc", text);
    };
    sock.onAction = (a) => {
      setActions((prev) => [
        ...prev,
        {
          seq: prev.length + 1,
          actor: "model",
          action: a.action,
          detail: (a as unknown as { detail: ActionRow["detail"] }).detail ?? {},
          latency_ms: (a as unknown as { latency_ms: number }).latency_ms ?? null,
          is_mock: Boolean((a as unknown as { mock: boolean }).mock),
          at: new Date().toISOString(),
        },
      ]);
    };
    sock.onAudio = (b64) => {
      agentSpeakingRef.current = true;
      playerRef.current?.enqueue(b64);
    };
    sock.onDraft = (draft) => {
      draftRef.current = draft;
      setView({ name: "confirm", draft });
    };
    sock.onCommitted = (result) => {
      addToLog(result, draftRef.current);
      draftRef.current = null;
      reset();
      entry();
    };
    sock.onBlocked = (blocked) => {
      say("voicedc", blocked.read_back);
      setView({ name: "blocked", blocked });
    };
    sock.onChoices = (orders) => {
      const result: LookupResult = {
        status: "ambiguous",
        reason: "multiple_matches",
        choices: orders,
        read_back: "",
      };
      setView({ name: "choices", result });
    };
    sock.onCancelled = () => {
      reset();
      entry("Cancelled. Nothing was saved.", "info");
    };
    sock.onError = (code, message) => {
      if (code === "unauthorized") return onExpired();
      setView({ name: "failure", message, retry: () => { /* user re-submits */ } });
    };
    sock.onClose = () => {
      wsRef.current = null;
    };

    // Live-mode mic + player setup
    if (sessionMode === "live") {
      const player = new PcmPlayer();
      player.start();
      playerRef.current = player;
      void startMic(sock);
    }
  }

  async function startMic(sock: VoiceSocket) {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false });
      micRef.current = stream;
      const ctx = new AudioContext();
      ctxRef.current = ctx;
      await ctx.audioWorklet.addModule(
        // Vite resolves this via ?url import at build time; for dev the proxy handles /ws.
        new URL("../audio/capture.worklet.ts", import.meta.url),
      );
      const src = ctx.createMediaStreamSource(stream);
      const worklet = new AudioWorkletNode(ctx, "voice-capture");
      worklet.port.onmessage = (e: MessageEvent) => {
        // Barge-in: if the agent is speaking, interrupt playback on the first clerk audio chunk.
        if (agentSpeakingRef.current) {
          agentSpeakingRef.current = false;
          playerRef.current?.interrupt();
          sock.bargeIn();
        }
        sock.sendAudio((e.data as { pcm: ArrayBuffer }).pcm);
      };
      src.connect(worklet);
      workletRef.current = worklet;
      setVoice(true);
    } catch {
      // Mic not available — fall back to typed input silently.
    }
  }

  function stopMic() {
    workletRef.current?.disconnect();
    workletRef.current = null;
    ctxRef.current?.close();
    ctxRef.current = null;
    micRef.current?.getTracks().forEach((t) => t.stop());
    micRef.current = null;
    playerRef.current?.stop();
    playerRef.current = null;
    agentSpeakingRef.current = false;
    setVoice(false);
  }

  // -------------------------------------------------------------------------
  // HTTP-based helpers (fallback / confirmation / cancel)
  // -------------------------------------------------------------------------

  async function attempt(label: string, step: () => Promise<void>) {
    setView({ name: "loading", label });
    try {
      await step();
    } catch (error) {
      if (error instanceof ApiFailure && error.status === 401) return onExpired();
      const message = error instanceof ApiFailure ? error.message : "Unexpected error.";
      setView({ name: "failure", message, retry: () => void attempt(label, step) });
    }
  }

  function entry(text?: string, tone: "info" | "warning" | "error" = "warning") {
    setView({ name: "entry", notice: text ? { tone, text } : undefined });
  }

  function reset() {
    setForm(EMPTY_FORM);
    setSelected(null);
  }

  function showProposal(result: ProposeResult) {
    if ("read_back" in result) say("voicedc", result.read_back);
    if (result.status === "ok") {
      draftRef.current = result;
      setView({ name: "confirm", draft: result });
    }
    else if (result.status === "blocked") setView({ name: "blocked", blocked: result });
    else if (result.status === "not_found") entry(result.read_back);
    else setView({ name: "saved", result });
  }

  async function propose(active: VoiceSession, line: Choice, quantity: string) {
    const result = await api.propose({
      session_id: active.session_id,
      order_line_id: line.order_line_id,
      quantity,
      vehicle_no: form.vehicle.trim() || null,
      note: form.note.trim() || null,
    });
    await refreshLog(active.session_id);
    showProposal(result);
  }

  function proceed(line: Choice, quantity: string) {
    if (!session) return;
    if (!quantity) return entry("How many?");
    if (!QUANTITY.test(quantity) || Number(quantity) <= 0) {
      return entry("Enter a quantity above zero, with at most 3 decimals.");
    }
    void attempt("Checking the quantity…", () => propose(session, line, quantity));
  }

  // -------------------------------------------------------------------------
  // submit — routes through WS (mock mode) or HTTP (direct fallback)
  // -------------------------------------------------------------------------

  function submit() {
    if (!session) return;
    const quantity = form.quantity.trim();
    const orderRef = form.orderRef.trim();
    const customer = form.customer.trim();
    const typed = [
      selected ? `order ${selected.order_no}` : orderRef && `order ${orderRef}`,
      !selected && customer,
      quantity && `quantity ${quantity}`,
    ].filter(Boolean);

    if (wsRef.current?.connected) {
      // WebSocket path (Phase 5): send the typed text to the mock/live engine.
      const text = [
        selected ? `order ${selected.order_no}` : orderRef,
        customer,
        quantity ? `${quantity} pieces` : "",
        form.note.trim() && `note ${form.note.trim()}`,
      ]
        .filter(Boolean)
        .join(" ");
      if (!text.trim()) return entry("Which order?");
      if (typed.length) say("you", typed.join(" · "));
      wsRef.current.sendText(text);
      setView({ name: "loading", label: "Asking the agent…" });
      return;
    }

    // HTTP fallback (also used if WS never connected).
    if (typed.length) say("you", typed.join(" · "));
    if (selected) return proceed(selected, quantity);
    if (!orderRef && !customer) return entry("Which order?");
    void attempt("Looking up the order…", async () => {
      const result = await api.search(session.session_id, orderRef, customer);
      await refreshLog(session.session_id);
      if (result.status === "ambiguous") {
        say("voicedc", result.read_back);
        setView({ name: "choices", result });
      } else if (result.status !== "found") {
        say("voicedc", result.read_back);
        entry(result.read_back);
      } else {
        const line = result.choices[0];
        setSelected(line);
        if (!quantity) entry("How many?");
        else if (!QUANTITY.test(quantity) || Number(quantity) <= 0) {
          entry("Enter a quantity above zero, with at most 3 decimals.");
        } else await propose(session, line, quantity);
      }
    });
  }

  function showOutcome(draft: Draft, result: CommitResult) {
    if (result.status === "saved" || result.status === "duplicate") {
      addToLog(result, draft);
      draftRef.current = null;
      reset();
      if (result.status === "duplicate") entry("Already recorded — no changes made.", "info");
      else entry();
    } else if (result.status === "blocked") {
      say("voicedc", result.read_back);
      setView({ name: "blocked", blocked: result });
    } else if (result.status === "awaiting_confirmation") {
      setView({ name: "confirm", draft });
    } else entry(STALE, "error");
  }

  function save() {
    if (!session || view.name !== "confirm") return;
    const draft = view.draft;

    // WebSocket path: send tap_confirm, relay handles the rest.
    if (wsRef.current?.connected) {
      wsRef.current.tapConfirm(draft.draft_id);
      setView({ name: "confirm", draft, saving: true });
      return;
    }

    // HTTP fallback.
    const run = async () => {
      setView({ name: "confirm", draft, saving: true });
      try {
        const confirmed = await api.confirm(draft);
        if (confirmed.status === "confirmed") showOutcome(draft, await api.commit(draft));
        else showOutcome(draft, confirmed);
      } catch (error) {
        if (error instanceof ApiFailure && error.status === 401) return onExpired();
        const message =
          error instanceof ApiFailure && error.code === "save_failed"
            ? error.message
            : "The save could not be confirmed. It is safe to retry.";
        setView({ name: "failure", message, retry: () => void run() });
      } finally {
        await refreshLog(session.session_id);
      }
    };
    void run();
  }

  function cancel() {
    if (!session || view.name !== "confirm") return;
    const draft = view.draft;

    // WebSocket path.
    if (wsRef.current?.connected) {
      wsRef.current.cancel();
      return;
    }

    // HTTP fallback.
    void attempt("Cancelling…", async () => {
      const result = await api.cancel(draft);
      await refreshLog(session.session_id);
      reset();
      if (result.status === "already_committed") entry("That dispatch was already saved.", "error");
      else {
        say("voicedc", "Cancelled. Nothing was saved.");
        entry("Cancelled. Nothing was saved.", "info");
      }
    });
  }

  function toggle() {
    if (!session) {
      void attempt("Starting a session…", async () => {
        const started = await api.startSession();
        reset();
        setLines([]);
        setActions([]);
        setSavedItems([]);
        draftRef.current = null;
        setSession(started);
        entry();

        // Open WebSocket immediately after session creation.
        const sock = makeSocket(started.session_id, token);
        wireSocket(sock, started.session_id, started.mode);
        wsRef.current = sock;
        sock.connect("auto");
      });
      return;
    }

    // End session.
    if (view.name === "confirm") {
      wsRef.current?.cancel();
    }
    wsRef.current?.end();
    wsRef.current = null;
    stopMic();
    setSession(null);
    reset();
    setSavedItems([]);
    draftRef.current = null;
    setView({ name: "idle" });
  }

  // Cleanup on unmount.
  useEffect(() => {
    return () => {
      wsRef.current?.end();
      stopMic();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <SessionView
      session={session}
      view={view}
      form={form}
      selected={selected}
      lines={lines}
      actions={actions}
      voice={voice}
      savedItems={savedItems}
      on={{
        toggle,
        submit,
        save,
        cancel,
        change: (changes) => setForm((current) => ({ ...current, ...changes })),
        clearSelected: () => {
          setSelected(null);
          setForm((current) => ({ ...current, orderRef: "", customer: "" }));
        },
        pick: (choice) => {
          setSelected(choice);
          say("you", `chose ${choice.n}: order ${choice.order_no}`);

          if (wsRef.current?.connected) {
            wsRef.current.sendText(String(choice.n));
            if (form.quantity.trim()) {
              // Slight delay so the choice is processed first.
              setTimeout(() => wsRef.current?.sendText(`${form.quantity.trim()} pieces`), 100);
            }
            return;
          }

          if (form.quantity.trim()) proceed(choice, form.quantity.trim());
          else entry("How many?");
        },
        backToEntry: () => (session ? entry() : setView({ name: "idle" })),
        useMaximum: (quantity) => {
          setForm((current) => ({ ...current, quantity: String(quantity) }));
          if (wsRef.current?.connected) {
            wsRef.current.sendText(`${quantity} pieces`);
            return;
          }
          if (selected) proceed(selected, String(quantity));
        },
        another: () => {
          reset();
          entry();
        },
      }}
    />
  );
}
