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

  it("shows the focused row's full text in a line under the table, so a keyboard user can read a cut-off cell", async () => {
    const long = [{ id: "a", text: "Optimisation then frequencies, r2scan-3c/def2-mtzvpp" }, { id: "b", text: "Single point, b3lyp-d3bj/def2-tzvp" }];
    render(<><RowTable rows={long} rowKey={(r) => r.id} label="Rows" empty="none"
      columns={[{ header: "ID", cell: (r) => r.id }, { header: "Calculation", cell: (r) => r.text, fullText: (r) => r.text }]} />
    <button type="button">after</button></>);
    expect(screen.queryByTestId("row-full-text")).toBeNull();
    const user = userEvent.setup();
    await user.tab();
    expect(screen.getByTestId("row-full-text").textContent).toBe("Calculation: Optimisation then frequencies, r2scan-3c/def2-mtzvpp");
    await user.keyboard("{ArrowDown}");
    expect(screen.getByTestId("row-full-text").textContent).toBe("Calculation: Single point, b3lyp-d3bj/def2-tzvp");
    await user.tab();
    expect(screen.queryByTestId("row-full-text")).toBeNull();
  });

  it("says so when there are no rows", () => {
    render(<RowTable rows={[]} rowKey={() => ""} label="Rows" empty="No jobs yet." columns={[]} />);
    expect(screen.getByText("No jobs yet.")).toBeTruthy();
  });
});
