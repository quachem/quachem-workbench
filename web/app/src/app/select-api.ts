// Which adapter the interface uses. The bundle the service ships always talks to the service.
// During development, `npm run dev` uses the mock API, and VITE_QCW_API=real switches to the
// service through the dev server's proxy (vite.config.ts).
import { HttpWorkbench } from "../api/http";
import { MockWorkbench } from "../api/mock/mockApi";
import type { WorkbenchApi } from "../api/port";

declare global {
  interface Window {
    /** The mock API, for the demo controls and the browser tests; absent against the service. */
    __qcwMock?: MockWorkbench;
  }
}

export function selectApi(): WorkbenchApi {
  const useMock = !import.meta.env.PROD && import.meta.env.VITE_QCW_API !== "real";
  if (!useMock) return new HttpWorkbench();
  const seed = new URLSearchParams(window.location.search).get("seed") === "empty" ? "empty" : "demo";
  const mock = new MockWorkbench({ seed });
  window.setInterval(() => mock.tick(), 1000);
  window.__qcwMock = mock;
  return mock;
}
