import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": path.resolve(__dirname, "./src") } },
  server: {
    port: 5173,
    // The FastAPI backend runs on :8000 during development.
    proxy: { "/api": "http://localhost:8000" },
  },
});
