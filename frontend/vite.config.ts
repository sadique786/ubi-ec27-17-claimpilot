/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

// The dev server forwards /api to the FastAPI backend, so the browser only ever talks to
// one origin and no CORS is needed. BACKEND_URL lets Docker Compose point the proxy at the
// backend container; the default suits running the backend directly on this machine.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "BACKEND_");
  const backendUrl = env.BACKEND_URL ?? "http://localhost:8000";
  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: { "/api": backendUrl },
      // contract.test.ts reads openapi.json. Without this, Vitest refuses the file after a
      // change to it, as long as the test itself comes from its cache.
      fs: { allow: [".", "../docs/api"] },
    },
    test: {
      environment: "jsdom",
      setupFiles: ["src/test/setup.ts"],
      restoreMocks: true,
      unstubGlobals: true,
    },
  };
});
