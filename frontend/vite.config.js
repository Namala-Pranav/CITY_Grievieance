import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // MapLibre ships its renderer in a web worker. Vite's dep optimiser rewrites the worker
  // entry and then cannot resolve it, so the map fails at runtime; excluding it leaves the
  // package as authored.
  optimizeDeps: { exclude: ["maplibre-gl"] },
  server: {
    proxy: {
      // Keeps the browser on one origin in dev, so no CORS and no absolute URLs.
      "/api": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/uploads": { target: "http://127.0.0.1:8000", changeOrigin: true },
    },
  },
});
