import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import type { Draft } from "../lib/types";
import { DraftCard } from "./DraftCard";

afterEach(cleanup);

const draft: Draft = {
  status: "ok",
  draft_id: "d",
  draft_hash: "h",
  idempotency_key: "k",
  order_no: "1024",
  customer: "ABC Traders",
  item: "M8 Flange Bolt",
  unit: "pieces",
  ordered_qty: 60,
  already_dispatched: 0,
  dispatch_now: 40,
  pending_after: 20,
  vehicle_no: null,
  note: null,
  read_back: "",
  similar_recent: false,
  is_mock: true,
};

const value = (label: string) => screen.getByText(label).nextElementSibling?.textContent;

test("shows the backend's figures", () => {
  render(<DraftCard draft={draft} />);
  expect(value("Order")).toBe("1024");
  expect(value("Customer")).toBe("ABC Traders");
  expect(value("Ordered")).toBe("60");
  expect(value("Dispatch now")).toBe("40");
  expect(value("Pending after")).toBe("20");
  expect(screen.queryByText("Already dispatched")).toBeNull();
});

test("never recalculates pending", () => {
  render(<DraftCard draft={{ ...draft, already_dispatched: 20, pending_after: 7 }} />);
  expect(value("Already dispatched")).toBe("20");
  expect(value("Pending after")).toBe("7");
});
