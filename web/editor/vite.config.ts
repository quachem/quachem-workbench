import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// `npm run dev` serves the demo page (index.html) at http://localhost:5174/ and forwards the
// API, the sign-in page and its script to the workbench service at QCW_SERVICE_URL, so the page
// and the service share one origin as they do when the service serves the interface (Plan 4b).
const service = process.env.QCW_SERVICE_URL ?? "http://127.0.0.1:8765";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    strictPort: true,
    proxy: {
      "/api": {
        target: service,
        changeOrigin: true,
        configure: (proxy) => {
          // The service refuses a change whose Origin is not its own address.
          proxy.on("proxyReq", (req) => req.setHeader("origin", service));
        },
      },
      "/auth": { target: service, changeOrigin: true },
      "/static": { target: service, changeOrigin: true },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    restoreMocks: true,
  },
});
