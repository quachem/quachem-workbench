import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ConfirmDialog, Dialog } from "./Dialog";

describe("the dialog", () => {
  it("opens as a modal dialog named by its title", () => {
    render(<Dialog title="Draw the molecule" onClose={() => {}}>body</Dialog>);
    const dialog = screen.getByRole("dialog", { name: "Draw the molecule" }) as HTMLDialogElement;
    expect(dialog.open).toBe(true);
  });

  it("calls onClose once when the researcher chooses Close", async () => {
    const onClose = vi.fn();
    render(<Dialog title="T" onClose={onClose}>body</Dialog>);
    await userEvent.setup().click(screen.getByRole("button", { name: "Close" }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("fills the window after Maximise and returns to its size after Restore", async () => {
    render(<Dialog title="T" onClose={() => {}} maximisable>body</Dialog>);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Maximise" }));
    expect(screen.getByRole("dialog").getAttribute("data-maximised")).toBe("true");
    await user.click(screen.getByRole("button", { name: "Restore" }));
    expect(screen.getByRole("dialog").getAttribute("data-maximised")).toBe("false");
  });
});

describe("the confirmation dialog", () => {
  it("runs the action only after the researcher confirms", async () => {
    const onConfirm = vi.fn();
    render(<ConfirmDialog title="Cancel the job?" body="The job stops and keeps no result."
      confirm="Cancel the job" onConfirm={onConfirm} onClose={() => {}} />);
    const user = userEvent.setup();
    expect(onConfirm).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Cancel the job" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it("puts the focus on the safe choice when it opens", () => {
    render(<ConfirmDialog title="Cancel the job?" body="b" confirm="Cancel the job" onConfirm={() => {}} onClose={() => {}} />);
    expect(document.activeElement?.textContent).toBe("Keep it");
  });
});
