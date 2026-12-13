import { defineConfig } from "@playwright/test";

// Own ports and own database, so tests never touch the development data.
const API = "http://127.0.0.1:8010";
const APP = "http://127.0.0.1:5180";
const python = "../backend/.venv/bin/python";

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: APP,
    viewport: { width: 390, height: 844 },
    hasTouch: true,
    trace: "retain-on-failure",
    serviceWorkers: "block",
  },
  webServer: [
    {
      command: `${python} ../backend/scripts/e2e_server.py`,
      url: `${API}/health/db`,
      reuseExistingServer: false,
      env: { ALLOWED_ORIGINS: APP, GEMINI_MODE: "mock", LOG_LEVEL: "WARNING" },
    },
    {
      command: "npx vite --host 127.0.0.1 --port 5180 --strictPort --bypass-lock",
      url: APP,
      reuseExistingServer: false,
      env: { VITE_API_BASE: API },
    },
  ],
});
