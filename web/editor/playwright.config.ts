import { defineConfig, devices } from "@playwright/test";

// The editor's browser test. globalSetup starts a workbench service on a data folder of its own
// and the development server; `npm run e2e` runs everything, with no service already running.
export default defineConfig({
  testDir: "e2e",
  globalSetup: "./e2e/global-setup.ts",
  reporter: "list",
  timeout: 120_000,
  use: { baseURL: "http://localhost:5174/" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
