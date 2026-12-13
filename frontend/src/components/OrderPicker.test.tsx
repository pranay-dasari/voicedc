import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import type { Choice } from "../lib/types";
import { OrderPicker } from "./OrderPicker";

afterEach(cleanup);

const choice = (n: number, order_no: string): Choice => ({
  n,
  order_line_id: n * 10,
  order_no,
  customer: "ABC Traders",
  item: "Bolt",
  ordered_qty: 60,
  pending_qty: 60,
  unit: "pieces",
});

test("lists numbered choices and picks only what is tapped", () => {
  const pick = vi.fn();
  render(
    <OrderPicker
      prompt="Which one?"
      choices={[choice(1, "1024"), choice(2, "1031")]}
      onPick={pick}
      onNone={() => undefined}
    />,
  );
  expect(pick).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: /Order 1031/ }));
  expect(pick).toHaveBeenCalledExactlyOnceWith(choice(2, "1031"));
});

test("a single suggestion still has to be tapped", () => {
  const pick = vi.fn();
  render(
    <OrderPicker prompt="Did you mean?" choices={[choice(1, "1024")]} onPick={pick} onNone={pick} />,
  );
  expect(pick).not.toHaveBeenCalled();
});
