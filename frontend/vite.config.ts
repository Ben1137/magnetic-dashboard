import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev: `npm run dev` proxies /api to the FastAPI server on 127.0.0.1:8501.
// Prod: `npm run build` writes dist/, which FastAPI serves itself (no Node on the server).
export default defineConfig({
  plugins: [react()],
  server: { host: "127.0.0.1", port: 5173, proxy: { "/api": "http://127.0.0.1:8501" } },
  build: { outDir: "dist", chunkSizeWarningLimit: 6000 },
});
