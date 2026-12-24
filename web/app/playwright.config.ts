import { defineConfig, devices } from "@playwright/test";

// The critical flows run in Chromium against the mock API, served by the Vite dev server.
export default defineConfig({
  testDir: "e2e",
  testMatch: ["demo-path.spec.ts", "focus.spec.ts", "links.spec.ts", "narrow.spec.ts"], // the specs that need a service run with playwright.service.config.ts
  timeout: 60_000,
  fullyParallel: false,
  reporter: "list",
  use: { baseURL: "http://127.0.0.1:5174", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: "npx vite --port 5174 --strictPort --host 127.0.0.1",
    url: "http://127.0.0.1:5174",
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
