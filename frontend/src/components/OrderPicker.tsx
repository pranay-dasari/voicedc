import type { Choice } from "../lib/types";
import { Button } from "./Button";

type Props = {
  prompt: string;
  choices: Choice[];
  onPick: (choice: Choice) => void;
  onNone: () => void;
};

/** Nothing is ever selected for the clerk, even when there is only one suggestion. */
export function OrderPicker({ prompt, choices, onPick, onNone }: Props) {
  return (
    <section className="flex flex-col gap-3" aria-label="Choose an order">
      <p className="rounded-xl bg-amber-pale p-4">{prompt}</p>
      {choices.map((choice) => (
        <button
          key={choice.order_line_id}
          type="button"
          onClick={() => onPick(choice)}
          className="flex min-h-16 items-center gap-3 rounded-xl bg-pale p-3 text-left"
        >
          <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-blue font-semibold text-white">
            {choice.n}
          </span>
          <span>
            <span className="block font-medium">
              Order {choice.order_no} · {choice.customer}
            </span>
            <span className="block text-sm text-grey">
              {choice.item} · {choice.pending_qty} {choice.unit} pending
            </span>
          </span>
        </button>
      ))}
      <Button kind="quiet" onClick={onNone}>
        None of these
      </Button>
    </section>
  );
}
