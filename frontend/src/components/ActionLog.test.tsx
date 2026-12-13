import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import type { ActionRow } from "../lib/types";
import { ActionLog } from "./ActionLog";

afterEach(cleanup);

const row = (seq: number, action: string, latency_ms: number | null, is_mock = false): ActionRow => ({
  seq,
  actor: "backend",
  action,
  detail: { outcome: "ok" },
  latency_ms,
  is_mock,
  at: "2026-12-03T16:44:03Z",
});

test("shows each step with its measured latency", () => {
  render(<ActionLog actions={[row(1, "lookup_order", 85), row(2, "validate", 12)]} />);
  const items = screen.getAllByRole("listitem").map((item) => item.textContent);
  expect(items).toEqual(["Order lookup · ok85ms", "Qty validation · ok12ms"]);
});

test("a read-back without audio is pending, and no latency is invented elsewhere", () => {
  render(<ActionLog actions={[row(1, "read_back", null), row(2, "confirm", null)]} />);
  const [readBack, confirm] = screen.getAllByRole("listitem");
  expect(readBack.textContent).toContain("pending");
  expect(confirm.textContent).toContain("—");
});

test("mock rows are labelled", () => {
  render(<ActionLog actions={[row(1, "validate", 3, true), row(2, "validate", 3)]} />);
  expect(screen.getAllByText("MOCK")).toHaveLength(1);
});

test("has an empty state", () => {
  render(<ActionLog actions={[]} />);
  expect(screen.getByText("No actions yet.")).toBeDefined();
});
