import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { registerSW } from "virtual:pwa-register";

import { App } from "./App";
import "./theme.css";
import "./phone-frame.css";

registerSW({ immediate: true });

const root = createRoot(document.getElementById("root")!);

async function start() {
  let screen = <App />;
  // The whole branch, preview data included, is removed from production builds.
  if (import.meta.env.DEV && new URLSearchParams(location.search).has("preview")) {
    const { StatePreview } = await import("./dev/StatePreview");
    screen = <StatePreview />;
  }
  root.render(<StrictMode>{screen}</StrictMode>);
}

void start();
