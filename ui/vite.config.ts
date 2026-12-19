import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Nur fuer die Entwicklung: Vite leitet /api und /launch an die laufende App weiter (CADWB_PORT).
const target = `http://127.0.0.1:${process.env.CADWB_PORT ?? "8765"}`;

export default defineConfig({
  plugins: [react()],
  base: "/",
  build: { outDir: "../cadwb/service/static", emptyOutDir: true, sourcemap: false, chunkSizeWarningLimit: 1500 },
  server: {
    proxy: {
      "/api": { target, changeOrigin: true, configure: (p) => p.on("proxyReq", (r) => { r.removeHeader("origin"); r.removeHeader("sec-fetch-site"); }) },
      "/launch": { target, changeOrigin: true },
    },
  },
});
