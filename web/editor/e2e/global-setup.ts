// Starts the workbench service and the development server before the browser test, and stops
// both and deletes their folders afterwards. The test reads the service's data folder from
// QCW_E2E_HOME to sign in.
import { startServiceAndDevServer } from "./service";

export default async function globalSetup() {
  const running = await startServiceAndDevServer();
  process.env.QCW_E2E_HOME = running.home;
  return async () => {
    await running.stop();
  };
}
