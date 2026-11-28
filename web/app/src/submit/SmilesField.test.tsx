import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiError } from "../api/port";
import { ApiProvider } from "../app/api-context";
import { CHECK_DELAY_MS, SmilesField } from "./SmilesField";

function setup(onLookUp = vi.fn()) {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-27T09:00:00Z") } });
  const check = vi.spyOn(api, "checkSmiles");
  function Host() {
    const [value, setValue] = useState("");
    return <SmilesField label="SMILES" value={value} onChange={setValue} onLookUp={onLookUp} />;
  }
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <Host /></QueryClientProvider></ApiProvider>);
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
  const type = async (text: string) => {
    await user.type(screen.getByLabelText("SMILES"), text);
    await act(async () => { vi.advanceTimersByTime(CHECK_DELAY_MS); });
  };
  return { api, check, onLookUp, type, user };
}

beforeEach(() => { vi.useFakeTimers({ shouldAdvanceTime: true }); });
afterEach(() => { vi.useRealTimers(); });

describe("the SMILES field", () => {
  it("explains under the field that 0 is the digit zero and says to type O", async () => {
    const { type } = setup();
    await type("0");
    expect(await screen.findByText("0 is the digit zero, which SMILES reads as a ring number.")).toBeTruthy();
    expect(screen.getByText("For oxygen, type the capital letter O; water is O.")).toBeTruthy();
    expect(screen.getByLabelText("SMILES").getAttribute("aria-invalid")).toBe("true");
  });

  it("explains that the 2 in O2 opens a ring that never closes", async () => {
    const { type } = setup();
    await type("O2");
    expect(await screen.findByText("The 2 after O opens a ring that never closes.")).toBeTruthy();
  });

  it("shows the formula and a picture of the molecule for a valid string", async () => {
    const { type } = setup();
    await type("CCO");
    expect(await screen.findByText("C2H6O, 9 atoms")).toBeTruthy();
    expect(await screen.findByRole("img", { name: "2D drawing of the SMILES string CCO" })).toBeTruthy();
  });

  it("offers a name lookup when the text reads as a name", async () => {
    const { type, user, onLookUp } = setup();
    await type("water");
    await user.click(await screen.findByRole("button", { name: "Look up water in PubChem" }));
    expect(onLookUp).toHaveBeenCalledWith("water");
  });

  it("asks the service once for a burst of keystrokes", async () => {
    const { type, check } = setup();
    await type("CCO");
    await screen.findByText("C2H6O, 9 atoms");
    expect(check).toHaveBeenCalledTimes(1);
  });

  it("does not call a string with a dot an error", async () => {
    const { type } = setup();
    await type("O.C");
    expect(screen.getByLabelText("SMILES").getAttribute("aria-invalid")).toBe("false");
    expect(await screen.findByText(/The dot separates molecules/)).toBeTruthy();
  });

  it("says in plain words that it could not check when the service is busy", async () => {
    const { api, type } = setup();
    vi.spyOn(api, "checkSmiles").mockRejectedValue(new ApiError(503, "the service is checking other structures; try again in a moment"));
    await type("CCO");
    expect(await screen.findByText("The workbench could not check this string just now. The service checks it again when you submit the job.")).toBeTruthy();
  });

  it("cancels the request for earlier text when the researcher types on", async () => {
    const { api, type } = setup();
    const signals: AbortSignal[] = [];
    vi.spyOn(api, "checkSmiles").mockImplementation((_text, signal) => {
      signals.push(signal!);
      return new Promise(() => {});
    });
    await type("C");
    await type("C");
    expect(signals.length).toBe(2);
    expect(signals[0]!.aborted).toBe(true);
    expect(signals[1]!.aborted).toBe(false);
  });

  it("keeps the previous formula on screen while the next check runs", async () => {
    const { api, type } = setup();
    await type("CCO");
    await screen.findByText("C2H6O, 9 atoms");
    vi.spyOn(api, "checkSmiles").mockImplementation(() => new Promise(() => {}));
    await type("C");
    expect(screen.getByText("C2H6O, 9 atoms")).toBeTruthy();
  });
});
