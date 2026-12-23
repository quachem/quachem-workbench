// The NMR step of the New job form, with the methods the mock lists (methods.json, written from the service's own list).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { NO_NMR, type NmrChoice } from "./jobInput";
import { NmrStep } from "./NmrStep";

function Harness({ onValue }: { onValue: (v: NmrChoice) => void }) {
  const [v, setV] = useState(NO_NMR);
  return <NmrStep value={v} onChange={(next) => { setV(next); onValue(next); }} />;
}

describe("the NMR step of the New job form", () => {
  it("offers the NMR methods with the default named and lists the methods it refuses", async () => {
    let value = NO_NMR;
    render(<ApiProvider api={new MockWorkbench()}><QueryClientProvider client={new QueryClient()}>
      <Harness onValue={(v) => { value = v; }} /></QueryClientProvider></ApiProvider>);
    const user = userEvent.setup();
    await user.click(screen.getByRole("switch", { name: "NMR shifts" }));
    expect(await screen.findByText("Default: B3LYP (provisional)")).toBeTruthy();
    expect(screen.getByText("Methods the NMR step does not offer")).toBeTruthy();
    await user.click(screen.getByRole("checkbox", { name: "Search conformers and average them" }));
    expect(value).toEqual({ enabled: true, method: null, conformerSearch: true });
  });
});
