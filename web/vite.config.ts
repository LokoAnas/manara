import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// The Brain runs on BRAIN_PORT (see .env). 8081 locally because another
// service already holds 8080 on this machine; the Pi proxies 8080.
const brain = process.env.VITE_BRAIN_URL ?? "http://localhost:8081";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: true,
    proxy: {
      "/api": { target: brain, changeOrigin: true },
      "/media": { target: brain, changeOrigin: true },
      "/ws": { target: brain, ws: true, changeOrigin: true },
    },
  },
  build: {
    target: "es2019", // old phones
    assetsInlineLimit: 8192,
  },
});
