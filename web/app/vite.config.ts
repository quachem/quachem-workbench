import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";
import { appearanceBoot } from "./vite.appearance";

// The service serves the built bundle (Plan 4b). During development, `npm run dev` serves the
// interface against the mock API. With VITE_QCW_API=real it talks to the running service at
// QCW_SERVICE_URL through this server's proxy; the browser tab then needs a session key for
// this server's own origin, which `node scripts/dev-sign-in.mjs` provides.
const service = process.env.QCW_SERVICE_URL ?? "http://127.0.0.1:8765";

export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss(), appearanceBoot()],
  server: {
    // The sign-in cookie is set for this host name, so the dev server listens on it, not "localhost".
    host: "127.0.0.1",
    port: 5173,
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
  // Ketcher uses Node's "events" module and reads process.env and global; the npm "events"
  // package and these definitions stand in for them in the browser. "@" is the interface's own
  // src folder (shadcn's alias). react-remove-scroll, which Radix's Popover uses only in the modal
  // mode the interface never opens, is replaced by a stand-in that adds no <style> elements, and so
  // is style-mod, through which CodeMirror would add its themes (src/lib/no-style-mod.ts).
  resolve: { alias: { events: "events/events.js", "@": fileURLToPath(new URL("./src", import.meta.url)),
    "react-remove-scroll": fileURLToPath(new URL("./src/lib/no-remove-scroll.tsx", import.meta.url)),
    "style-mod": fileURLToPath(new URL("./src/lib/no-style-mod.ts", import.meta.url)) } },
  define: { "process.env": "{}", global: "globalThis" },
  build: {
    outDir: "dist",
    sourcemap: false,
    chunkSizeWarningLimit: 40_000, // the sketcher's chunk carries Ketcher and Indigo
    rollupOptions: { input: { main: "index.html", sketcher: "sketcher.html", editor: "editor.html" } },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    restoreMocks: true,
  },
});
