import type { Auth } from "./types";

const KEY = "voicedc.auth";

/** Per-tab convenience only; the app works without it. */
export function loadAuth(): Auth | null {
  try {
    return JSON.parse(sessionStorage.getItem(KEY) ?? "null") as Auth | null;
  } catch {
    return null;
  }
}

export function storeAuth(auth: Auth | null): void {
  try {
    if (auth) sessionStorage.setItem(KEY, JSON.stringify(auth));
    else sessionStorage.removeItem(KEY);
  } catch {
    // Private mode or blocked storage: the clerk signs in again after a reload.
  }
}
