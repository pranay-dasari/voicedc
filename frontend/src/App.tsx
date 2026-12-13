import { useCallback, useMemo, useState } from "react";

import { client } from "./lib/api";
import { loadAuth, storeAuth } from "./lib/storage";
import type { Auth } from "./lib/types";
import { History } from "./screens/History";
import { LiveSession } from "./screens/LiveSession";
import { Login } from "./screens/Login";

type Tab = "session" | "history";

export function App() {
  const [auth, setAuth] = useState<Auth | null>(loadAuth);
  const [notice, setNotice] = useState<string>();
  const [tab, setTab] = useState<Tab>("session");
  const api = useMemo(() => (auth ? client(auth.token) : null), [auth]);

  const signIn = useCallback((next: Auth | null, message?: string) => {
    storeAuth(next);
    setAuth(next);
    setNotice(message);
    setTab("session");
  }, []);
  const expired = useCallback(() => signIn(null, "Please sign in again."), [signIn]);

  const clerk = auth?.role === "clerk";
  const shown: Tab = clerk ? tab : "history";

  return (
    <div className="phone-frame-shell">
    <div className="phone-frame">
      <div className="phone-notch" />
      <div className="phone-screen">
    <div className="mx-auto flex min-h-full max-w-md flex-col">
      {!auth || !api ? (
        <Login onSignedIn={signIn} notice={notice} />
      ) : (
        <>
          {/* Kept mounted so that looking at history does not lose an open session. */}
          {clerk && (
            <div className={shown === "session" ? "flex flex-1 flex-col" : "hidden"}>
              <LiveSession api={api} token={auth.token} onExpired={expired} />
            </div>
          )}
          {shown === "history" && (
            <div className="flex flex-1 flex-col">
              <History api={api} onExpired={expired} />
            </div>
          )}
          <nav className="sticky bottom-0 flex border-t border-border bg-surface">
            {(clerk ? (["session", "history"] as const) : (["history"] as const)).map((name) => (
              <button
                key={name}
                type="button"
                aria-current={shown === name ? "page" : undefined}
                onClick={() => setTab(name)}
                className={`min-h-14 flex-1 text-sm font-medium transition-colors ${
                  shown === name
                    ? "border-t-2 border-blue text-blue"
                    : "text-grey hover:text-ink"
                }`}
              >
                {name === "session" ? "Session" : "History"}
              </button>
            ))}
            <button
              type="button"
              onClick={() => signIn(null)}
              className="min-h-14 flex-1 text-sm text-grey hover:text-ink"
            >
              Sign out
            </button>
          </nav>
        </>
      )}
    </div>
      </div>
      <div className="phone-home-bar" />
    </div>
    </div>
  );
}
