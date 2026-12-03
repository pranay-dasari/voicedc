import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("shows both services connected", async () => {
  vi.stubGlobal("fetch", (url: string) =>
    Promise.resolve(
      Response.json(url.endsWith("/db") ? { db: "ok", migration: "0001" } : { status: "ok" }),
    ),
  );
  render(<App />);
  expect(await screen.findAllByText("Connected")).toHaveLength(2);
  expect(screen.getByText("Schema version 0001")).toBeDefined();
});

test("never shows connected when the server cannot be reached", async () => {
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("offline")));
  render(<App />);
  expect(await screen.findAllByText("Unavailable")).toHaveLength(2);
  expect(screen.queryByText("Connected")).toBeNull();
});
