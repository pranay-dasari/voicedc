import type { Choice } from "../lib/types";
import { Button } from "./Button";

export type Form = {
  orderRef: string;
  customer: string;
  quantity: string;
  vehicle: string;
  note: string;
};

export const EMPTY_FORM: Form = { orderRef: "", customer: "", quantity: "", vehicle: "", note: "" };

type Props = {
  form: Form;
  selected: Choice | null;
  onChange: (changes: Partial<Form>) => void;
  onClearSelected: () => void;
  onSubmit: () => void;
};

const FIELDS: { key: keyof Form; label: string; mode?: "numeric" | "decimal" }[] = [
  { key: "orderRef", label: "Order number", mode: "numeric" },
  { key: "customer", label: "Customer name" },
  { key: "quantity", label: "Quantity", mode: "decimal" },
  { key: "vehicle", label: "Vehicle number (optional)" },
  { key: "note", label: "Note (optional)" },
];

/** Structured typed input (D8). Free-text parsing arrives with the mock engine in Phase 5. */
export function TypedEntry({ form, selected, onChange, onClearSelected, onSubmit }: Props) {
  const searching = (key: keyof Form) => key === "orderRef" || key === "customer";
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      {selected && (
        <div className="flex items-center justify-between gap-2 rounded-xl bg-pale p-3">
          <span>
            Order {selected.order_no} · {selected.customer}
            <span className="block text-sm text-grey">
              {selected.item} · {selected.pending_qty} {selected.unit} pending
            </span>
          </span>
          <Button kind="quiet" onClick={onClearSelected}>
            Change
          </Button>
        </div>
      )}
      {FIELDS.filter((field) => !(selected && searching(field.key))).map((field) => (
        <label key={field.key} className="flex flex-col gap-1 text-sm text-grey">
          {field.label}
          <input
            name={field.key}
            value={form[field.key]}
            inputMode={field.mode}
            autoComplete="off"
            maxLength={field.key === "note" ? 500 : 100}
            onChange={(event) => onChange({ [field.key]: event.target.value })}
            className="min-h-12 rounded-lg border border-grey/40 px-3 text-base text-ink"
          />
        </label>
      ))}
      <Button type="submit">Check order</Button>
    </form>
  );
}
