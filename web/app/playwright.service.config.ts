import { defineConfig, devices } from "@playwright/test";

// The browser paths that run against a real service: the demonstration path (a project, a job on
// the service's stub target, its stand-in result), the 2D sketcher, the 3D editor, and the interface's typefaces
// under the service's page policy. The global setup starts
// `qcw service start --demo` on a temporary data folder (only a service started with --demo offers
// the stub target) and the global teardown removes the service and its folders, even after a
// failed run. Build the bundle first: `npm run build` in web/. Run with `npm run e2e:service`.
export default defineConfig({
  testDir: "e2e",
  testMatch: ["demo-path.spec.ts", "sketcher.spec.ts", "fonts.spec.ts", "editor.spec.ts"],
  timeout: 120_000,
  workers: 1,
  fullyParallel: false,
  reporter: "list",
  globalSetup: "./e2e/service-setup.ts",
  globalTeardown: "./e2e/service-teardown.ts",
  use: { trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
