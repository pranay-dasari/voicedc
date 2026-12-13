import { Button } from "../components/Button";
import { DraftCard } from "../components/DraftCard";
import { Header } from "../components/Header";
import { Notice } from "../components/Notice";
import type { Draft } from "../lib/types";

type Props = {
  draft: Draft;
  saving?: boolean;
  voice?: boolean;
  onSave: () => void;
  onCorrect: () => void;
  onCancel: () => void;
};

export function Confirm({ draft, saving, voice, onSave, onCorrect, onCancel }: Props) {
  return (
    <div className="flex min-h-screen flex-col bg-pale">
      <Header title="Confirm dispatch" mock={draft.is_mock} />
      <main className="flex flex-1 flex-col gap-4 p-4">
        <DraftCard draft={draft} />

        {/* Read-back */}
        <div className="rounded-xl border border-border bg-surface p-4">
          <p className="mb-1.5 text-xs font-medium uppercase tracking-wide text-grey">
            {voice ? "Agent says" : "Read-back"}
          </p>
          <p data-testid="read-back" className="border-l-2 border-blue pl-3 text-base italic text-ink">
            "{draft.read_back}"
          </p>
        </div>

        {draft.similar_recent && (
          <Notice tone="warning">
            A similar dispatch was recorded recently. If saved, accounts will see "Needs review".
          </Notice>
        )}

        {/* Actions */}
        <div className="mt-auto flex flex-col gap-3 pb-4">
          <Button
            kind="success"
            className="h-14 text-base"
            disabled={saving}
            onClick={onSave}
          >
            {saving ? "Saving…" : voice ? "Say 'Yes' or tap to save" : "Confirm dispatch"}
          </Button>
          <div className="grid grid-cols-2 gap-3">
            <Button kind="outline" disabled={saving} onClick={onCorrect}>
              Correct
            </Button>
            <Button kind="danger" disabled={saving} onClick={onCancel}>
              Cancel
            </Button>
          </div>
        </div>
      </main>
    </div>
  );
}
