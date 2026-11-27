// npm run demo: starts a workbench service on a data folder of its own and the development
// server, and opens a signed-in Chromium window on the demo. Close the window to stop both and
// delete the data folder.
// The sign-in code goes to the browser through Playwright, never on a command line.
import { chromium } from "@playwright/test";
import { signInCode, signInUrl, startServiceAndDevServer } from "../e2e/service.ts";

const running = await startServiceAndDevServer();
// Ctrl+C in the terminal also stops both and deletes the data folder.
process.once("SIGINT", () => void running.stop().finally(() => process.exit(130)));
try {
  const browser = await chromium.launch({ headless: false });
  const page = await browser.newPage({ viewport: null });
  await page.goto(signInUrl(signInCode(running.home)));
  console.log(`The demo is open. The service's data folder is ${running.home}; it is deleted when the window closes.`);
  await new Promise<void>((resolve) => browser.on("disconnected", () => resolve()));
} finally {
  await running.stop();
}
