import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      registerType: "autoUpdate",
      manifest: {
        name: "VoiceDC",
        short_name: "VoiceDC",
        description: "Voice dispatch recording for warehouse clerks",
        start_url: "/",
        display: "standalone",
        orientation: "portrait",
        theme_color: "#1A3FD1",
        background_color: "#FFFFFF",
        icons: [
          { src: "icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ],
      },
      // Only the app shell is precached. API responses are never cached.
      workbox: { globPatterns: ["**/*.{js,css,html,png}"] },
    }),
  ],
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/ws":   { target: "ws://127.0.0.1:8000",   ws: true, changeOrigin: true },
      "/auth": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/api":  { target: "http://127.0.0.1:8000", changeOrigin: true },
    },
  },
  test: { environment: "jsdom", include: ["src/**/*.test.{ts,tsx}"] },
});
