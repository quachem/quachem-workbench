import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { RowTable } from "./RowTable";

const rows = [{ id: "a" }, { id: "b" }, { id: "c" }];

describe("a keyboard table", () => {
  it("moves between rows with the arrow keys and opens one with Enter", async () => {
    const open = vi.fn();
    render(<RowTable rows={rows} rowKey={(r) => r.id} label="Rows" empty="none" onOpen={open}
      columns={[{ header: "ID", cell: (r) => r.id }]} />);
    const user = userEvent.setup();
    await user.tab();
    expect(document.activeElement?.textContent).toBe("a");
    await user.keyboard("{ArrowDown}{ArrowDown}{ArrowDown}");
    expect(document.activeElement?.textContent).toBe("c");
    await user.keyboard("{Home}{Enter}");
    expect(open).toHaveBeenCalledWith({ id: "a" });
  });

  it("keeps only one row in the tab order", () => {
    render(<RowTable rows={rows} rowKey={(r) => r.id} label="Rows" empty="none"
      columns={[{ header: "ID", cell: (r) => r.id }]} />);
    const tabbable = screen.getAllByRole("row").filter((r) => r.getAttribute("tabindex") === "0");
    expect(tabbable).toHaveLength(1);
  });

  it("shows a long cell on one line with an ellipsis, and keeps its full text in the cell's text and title", () => {
    const text = "Optimisation then frequencies, r2scan-3c/def2-mtzvpp with a very long basis description";
    render(<RowTable rows={[{ id: "a", text }]} rowKey={(r) => r.id} label="Rows" empty="none"
      columns={[{ header: "ID", cell: (r) => r.id }, { header: "Calculation", cell: (r) => r.text, fullText: (r) => r.text }]} />);
    const cell = screen.getAllByRole("cell")[1]!;
    const span = cell.querySelector("span")!;
    expect([cell.textContent, span.title, span.classList.contains("truncate")]).toEqual([text, text, true]);
  });

  it("opens a row with one click anywhere on the row", async () => {
    const open = vi.fn();
    render(<RowTable rows={rows} rowKey={(r) => r.id} label="Rows" empty="none" onOpen={open} rowHref={(r) => `#/x/${r.id}`}
      columns={[{ header: "ID", cell: (r) => r.id }, { header: "Other", cell: () => "text" }]} />);
    await userEvent.setup().click(screen.getAllByText("text")[1]!);
    expect(open).toHaveBeenCalledWith({ id: "b" });
  });

  it("shows the first cell as a link to the row's page", () => {
    render(<RowTable rows={rows} rowKey={(r) => r.id} label="Rows" empty="none" onOpen={() => {}} rowHref={(r) => `#/x/${r.id}`}
      columns={[{ header: "ID", cell: (r) => r.id }]} />);
    expect(screen.getByRole("link", { name: "a" }).getAttribute("href")).toBe("#/x/a");
  });

  it("leaves a click on a button inside a row to the button", async () => {
    const open = vi.fn();
    const press = vi.fn();
    render(<RowTable rows={rows} rowKey={(r) => r.id} label="Rows" empty="none" onOpen={open}
      columns={[{ header: "ID", cell: (r) => <button type="button" onClick={press}>{`act ${r.id}`}</button> }]} />);
    await userEvent.setup().click(screen.getByRole("button", { name: "act a" }));
    expect([press.mock.calls.length, open.mock.calls.length]).toEqual([1, 0]);
  });

  it("runs a button inside a row on Enter and does not open the row", async () => {
    const open = vi.fn();
    const press = vi.fn();
    render(<RowTable rows={rows} rowKey={(r) => r.id} label="Rows" empty="none" onOpen={open}
      columns={[{ header: "ID", cell: (r) => <button type="button" onClick={press}>{`act ${r.id}`}</button> }]} />);
    const user = userEvent.setup();
    screen.getByRole("button", { name: "act a" }).focus();
    await user.keyboard("{Enter}");
    expect([press.mock.calls.length, open.mock.calls.length]).toEqual([1, 0]);
  });

  it("does not open a row when the researcher selects text in it", async () => {
    const open = vi.fn();
    render(<RowTable rows={rows} rowKey={(r) => r.id} label="Rows" empty="none" onOpen={open}
      columns={[{ header: "ID", cell: (r) => r.id }]} />);
    const cell = screen.getByText("b");
    const spy = vi.spyOn(window, "getSelection").mockReturnValue({ toString: () => "b", isCollapsed: false } as Selection);
    await userEvent.setup().click(cell);
    spy.mockRestore();
    expect(open).not.toHaveBeenCalled();
  });

  it("marks an openable row with the pointer cursor", () => {
    render(<RowTable rows={rows} rowKey={(r) => r.id} label="Rows" empty="none" onOpen={() => {}}
      columns={[{ header: "ID", cell: (r) => r.id }]} />);
    expect(screen.getAllByRole("row")[1]!.className).toContain("cursor-pointer");
  });

  it("shows no full-text line under the table", async () => {
    const long = [{ id: "a", text: "Optimisation then frequencies" }];
    render(<RowTable rows={long} rowKey={(r) => r.id} label="Rows" empty="none"
      columns={[{ header: "ID", cell: (r) => r.id }, { header: "Calculation", cell: (r) => r.text, fullText: (r) => r.text }]} />);
    await userEvent.setup().tab();
    expect(screen.queryByTestId("row-full-text")).toBeNull();
  });

  it("says so when there are no rows", () => {
    render(<RowTable rows={[]} rowKey={() => ""} label="Rows" empty="No jobs yet." columns={[]} />);
    expect(screen.getByText("No jobs yet.")).toBeTruthy();
  });
});
