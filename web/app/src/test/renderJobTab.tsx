// Renders one tab of a job's page with the mock API, the job and its result, on a router that has the
// pages the tab links to.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import type { WorkbenchApi } from "../api/port";
import type { JobOut, ResultOut } from "../api/types";
import { ApiProvider } from "../app/api-context";

export async function renderJobTab(api: WorkbenchApi, jobId: string, tab: (job: JobOut, out: ResultOut) => ReactNode) {
  const [job, out] = [await api.job(jobId), await api.result(jobId)];
  const root = createRootRoute({ component: Outlet });
  const page = createRoute({ getParentRoute: () => root, path: "/", component: () => tab(job, out) });
  const others = ["/jobs/$jobId", "/sets/$setId", "/submit"].map((path) => createRoute({ getParentRoute: () => root, path, component: () => null }));
  const router = createRouter({ routeTree: root.addChildren([page, ...others]), history: createMemoryHistory({ initialEntries: ["/"] }) });
  return render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <RouterProvider router={router as never} /></QueryClientProvider></ApiProvider>);
}
