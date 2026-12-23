// The NMR section of the mock's menthol set: three conformers from the conformer search, the last of which failed
// (nmr.json holds what the service's set route answers for it).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { NmrSetView } from "./NmrSetView";

function show(setId: string, api = new MockWorkbench()) {
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <NmrSetView setId={setId} /></QueryClientProvider></ApiProvider>);
  return api;
}

describe("the NMR section of a set page", () => {
  it("lists each conformer with its weight and names the one left out", async () => {
    show("set-menthol-nmr");
    const table = await screen.findByRole("table", { name: "Conformers of menthol" });
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(4);
    expect(rows[3]!.textContent).toContain("Left out: the job failed");
  });

  it("shows nothing for a set that is not an NMR set", async () => {
    const api = show("set-c2h4o");
    await api.set("set-c2h4o");
    expect(screen.queryByRole("heading", { name: "NMR shifts" })).toBeNull();
  });

  it("refuses measured shifts that name atoms, with the reason", async () => {
    show("set-menthol-nmr");
    const user = userEvent.setup();
    const field = await screen.findByLabelText("Measured 13C shifts");
    await user.type(field, "71.5 3");
    await user.tab();
    expect(await screen.findByText(/Atom numbers differ between candidates/)).toBeTruthy();
  });
});
