import { defineConfig, devices } from "@playwright/test";

// Screenshots of each main screen in the light and dark themes, for checking the layout by eye
// (spec section 7: page layout is checked by eye). Against the mock, served by the dev server.
export default defineConfig({
  testDir: "e2e",
  testMatch: "screens.spec.ts",
  timeout: 120_000,
  workers: 1,
  reporter: "list",
  use: { baseURL: "http://127.0.0.1:5175", viewport: { width: 1440, height: 900 } },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
  webServer: { command: "npx vite --port 5175 --strictPort --host 127.0.0.1", url: "http://127.0.0.1:5175", reuseExistingServer: false },
});
