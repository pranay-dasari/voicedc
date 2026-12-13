import { ActionLog } from "../components/ActionLog";
import { Button } from "../components/Button";
import { DraftCard } from "../components/DraftCard";
import { Header } from "../components/Header";
import { MicControl } from "../components/MicControl";
import { Notice, type Tone } from "../components/Notice";
import { OrderPicker } from "../components/OrderPicker";
import { SessionTimer } from "../components/SessionTimer";
import { StatusChip, type Status } from "../components/StatusChip";
import { Transcript, type Line } from "../components/Transcript";
import { TypedEntry, type Form } from "../components/TypedEntry";
import type {
  ActionRow,
  Blocked,
  Choice,
  Draft,
  LookupResult,
  Recorded,
  SavedItem,
  VoiceSession,
} from "../lib/types";

export type View =
  | { name: "idle"; notice?: { tone: Tone; text: string } }
  | { name: "entry"; notice?: { tone: Tone; text: string } }
  | { name: "loading"; label: string }
  | { name: "choices"; result: LookupResult }
  | { name: "confirm"; draft: Draft; saving?: boolean }
  | { name: "blocked"; blocked: Blocked }
  | { name: "saved"; result: Recorded }
  | { name: "failure"; message: string; retry: () => void };

export type Handlers = {
  toggle: () => void;
  change: (changes: Partial<Form>) => void;
  clearSelected: () => void;
  submit: () => void;
  pick: (choice: Choice) => void;
  backToEntry: () => void;
  useMaximum: (quantity: number) => void;
  save: () => void;
  cancel: () => void;
  another: () => void;
};

export type SessionProps = {
  session: VoiceSession | null;
  view: View;
  form: Form;
  selected: Choice | null;
  lines: Line[];
  actions: ActionRow[];
  voice?: boolean;
  savedItems: SavedItem[];
  on: Handlers;
};

function status(view: View, voice?: boolean): Status {
  switch (view.name) {
    case "idle":      return "not_started";
    case "entry":     return voice ? "listening" : "typing";
    case "loading":   return "checking";
    case "choices":   return "choosing";
    case "confirm":   return "confirming";
    case "failure":   return "failed";
    default:          return view.name;
  }
}

function Body({ view, form, selected, on }: SessionProps) {
  switch (view.name) {
    case "idle":
    case "entry":
      return (
        <>
          {view.notice && <Notice tone={view.notice.tone}>{view.notice.text}</Notice>}
          {view.name === "entry" && (
            <TypedEntry
              form={form}
              selected={selected}
              onChange={on.change}
              onClearSelected={on.clearSelected}
              onSubmit={on.submit}
            />
          )}
        </>
      );
    case "loading":
      return (
        <Notice tone="info">
          <span className="font-medium">{view.label}</span>
        </Notice>
      );
    case "choices":
      return (
        <OrderPicker
          prompt={view.result.read_back}
          choices={view.result.choices}
          onPick={on.pick}
          onNone={on.backToEntry}
        />
      );
    case "blocked":
      return (
        <div className="flex flex-col gap-3">
          <Notice tone="error">
            <p className="font-semibold">Not saved</p>
            <p>{view.blocked.read_back}</p>
          </Notice>
          {view.blocked.reason === "quantity_exceeds_pending" && (
            <Button onClick={() => on.useMaximum(view.blocked.max_allowed)}>
              Use {view.blocked.max_allowed}
            </Button>
          )}
          <Button kind="outline" onClick={on.backToEntry}>
            Change the details
          </Button>
        </div>
      );
    case "saved":
      return (
        <div className="flex flex-col gap-3">
          <div className="rounded-xl border-2 border-green-mid bg-green-pale p-4 text-center">
            <p className="text-2xl">✓</p>
            <p className="mt-1 font-semibold text-green">
              {view.result.status === "duplicate" ? "Already recorded" : "Saved"}
            </p>
            <p className="mt-1 text-sm text-green">
              Order {view.result.order_no}: {view.result.dispatched_qty} dispatched. Pending {view.result.pending_qty}.
            </p>
            {view.result.billing_status === "needs_review" && (
              <p className="mt-1 text-xs text-green opacity-80">Marked "Needs review".</p>
            )}
          </div>
          <Button onClick={on.another}>Record another dispatch</Button>
        </div>
      );
    case "failure":
      return (
        <div className="flex flex-col gap-3">
          <Notice tone="error">
            <p className="font-semibold">Something went wrong</p>
            <p>{view.message}</p>
          </Notice>
          <Button onClick={view.retry}>Retry</Button>
          <Button kind="outline" onClick={on.backToEntry}>Back</Button>
        </div>
      );
    default:
      return null;
  }
}

export function SessionView(props: SessionProps) {
  const { session, view, lines, actions, voice, savedItems, on } = props;

  const currentStatus = status(view, voice);

  return (
    <div className="flex min-h-screen flex-col bg-pale">
      <Header
        title="VoiceDC"
        subtitle={session ? "Session active" : "Warehouse dispatch"}
        mock={session?.mode === "mock"}
      />

      {/* Sub-header: status chip + saved count + timer */}
      <div className="flex items-center justify-between gap-2 border-b border-border bg-surface px-4 py-2">
        <div className="flex items-center gap-3">
          <StatusChip status={currentStatus} />
          {savedItems.length > 0 && (
            <span className="text-xs text-grey">
              <span className="font-semibold text-ink">{savedItems.length}</span> saved
            </span>
          )}
        </div>
        <SessionTimer startedAt={session?.startedAt ?? null} />
      </div>

      <main className="flex flex-1 flex-col gap-4 p-4">
        {/* Running dispatch log — grows as the shift progresses */}
        {savedItems.length > 0 && (
          <section className="rounded-xl border border-border bg-surface" aria-label="Saved this session">
            <div className="border-b border-border px-4 py-2">
              <p className="text-xs font-semibold uppercase tracking-wide text-grey">This session</p>
            </div>
            <ul className="divide-y divide-border">
              {savedItems.map((item) => (
                <li key={item.seq} className="flex items-center gap-3 px-4 py-2.5">
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-green-mid bg-green-pale text-[10px] font-bold text-green">
                    ✓
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-ink">{item.item}</p>
                    <p className="text-xs text-grey">
                      {item.qty} {item.unit} · Order {item.order_no}
                    </p>
                  </div>
                  <span className="shrink-0 font-mono text-xs text-grey">#{item.seq}</span>
                </li>
              ))}
            </ul>
          </section>
        )}

        {/* Confirm state: inline draft card — no separate screen */}
        {view.name === "confirm" && (
          <div className="flex flex-col gap-3">
            <DraftCard draft={view.draft} />

            {view.draft.read_back && (
              <div className="rounded-xl border border-border bg-surface p-4">
                <p className="mb-1.5 text-xs font-medium uppercase tracking-wide text-grey">
                  {voice ? "Agent says" : "Read-back"}
                </p>
                <p
                  data-testid="read-back"
                  className="border-l-2 border-blue pl-3 text-base italic text-ink"
                >
                  "{view.draft.read_back}"
                </p>
              </div>
            )}

            {view.draft.similar_recent && (
              <Notice tone="warning">
                A similar dispatch was recorded recently. If saved, accounts will see "Needs review".
              </Notice>
            )}

            <div className="mt-auto flex flex-col gap-3 pb-4">
              <Button
                kind="success"
                className="h-14 text-base"
                disabled={view.saving}
                onClick={on.save}
              >
                {view.saving ? "Saving…" : voice ? "Say 'Yes' or tap to save" : "Confirm dispatch"}
              </Button>
              <div className="grid grid-cols-2 gap-3">
                <Button kind="outline" disabled={view.saving} onClick={on.backToEntry}>
                  Correct
                </Button>
                <Button kind="danger" disabled={view.saving} onClick={on.cancel}>
                  Cancel
                </Button>
              </div>
            </div>
          </div>
        )}

        {/* All other states: mic control + main body */}
        {view.name !== "confirm" && (
          <>
            <div className="rounded-xl border border-border bg-surface p-4">
              <MicControl
                active={session !== null}
                listening={voice}
                busy={view.name === "loading"}
                onToggle={on.toggle}
              />
            </div>
            <Body {...props} />
          </>
        )}

        {/* Transcript — speech bubbles */}
        {session && lines.length > 0 && <Transcript lines={lines} />}

        {/* Action log */}
        {session && <ActionLog actions={actions} />}
      </main>
    </div>
  );
}
