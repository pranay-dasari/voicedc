import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { App } from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

test("an unreachable server is reported, and nobody is signed in", async () => {
  vi.stubGlobal("fetch", () => Promise.reject(new TypeError("offline")));
  render(<App />);
  fireEvent.change(screen.getByLabelText("Name"), { target: { value: "clerk" } });
  fireEvent.change(screen.getByLabelText("PIN"), { target: { value: "0000" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect((await screen.findByRole("alert")).textContent).toBe("Cannot reach the server.");
  expect(screen.queryByRole("button", { name: "Start session" })).toBeNull();
});
