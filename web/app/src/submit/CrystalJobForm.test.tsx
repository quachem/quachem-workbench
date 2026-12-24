import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, RouterProvider } from "@tanstack/react-router";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { CrystalJobForm, PERIODIC_NOTE } from "./CrystalJobForm";

afterEach(cleanup);

async function formWith(name: string) {
  const mock = new MockWorkbench();
  const root = createRootRoute();
  const page = createRoute({ getParentRoute: () => root, path: "/", component: () => <CrystalJobForm project="prj-thesis" /> });
  const router = createRouter({ routeTree: root.addChildren([page]), history: createMemoryHistory({ initialEntries: ["/"] }) });
  render(<ApiProvider api={mock}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <RouterProvider router={router} /></QueryClientProvider></ApiProvider>);
  const file = new File(["data_x\n"], `${name}.cif`);
  file.text = () => Promise.resolve("data_x\n");
  fireEvent.change(await screen.findByLabelText("Read crystal files"), { target: { files: [file] } });
}

describe("the size of a crystal job in the New job form", () => {
  it("warns before submission when one element makes the mesh too dense for a CPU job", async () => {
    await formWith("MgO");
    await waitFor(() => expect(screen.getByTestId("pw-mesh").textContent).toBe("Plane-wave mesh: 99 × 99 × 99, set by Mg, or 169 × 169 × 169 on a GPU"));
    expect(document.body.textContent).toContain("Mg needs a dense plane-wave mesh");
  });
  it("gives the mesh without a warning for a small crystal", async () => {
    await formWith("silicon");
    await waitFor(() => expect(screen.getByTestId("pw-mesh").textContent).toBe("Plane-wave mesh: 41 × 41 × 41, set by Si"));
    expect(document.body.textContent).toContain(PERIODIC_NOTE);
    expect(document.body.textContent).not.toContain("needs a dense plane-wave mesh");
  });
});
