import { render, screen } from "@testing-library/react";
import { StrictMode, useRef, useState } from "react";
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

function Opener({ confirm }: { confirm?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)}>Open it</button>
      {open && !confirm && <Dialog title="T" onClose={() => setOpen(false)}>body</Dialog>}
      {open && confirm && <ConfirmDialog title="Cancel the job?" body="b" confirm="Cancel the job"
        onConfirm={() => {}} onClose={() => setOpen(false)} />}
    </>
  );
}

describe("the dialog in development and after it closes", () => {
  it("stays open and does not call onClose when React mounts it twice in StrictMode", () => {
    const onClose = vi.fn();
    render(<StrictMode><Dialog title="T" onClose={onClose}>body</Dialog></StrictMode>);
    expect((screen.getByRole("dialog") as HTMLDialogElement).open).toBe(true);
    expect(onClose).not.toHaveBeenCalled();
  });

  it("returns the focus to the button that opened it after Close", async () => {
    render(<Opener />);
    const user = userEvent.setup();
    const opener = screen.getByRole("button", { name: "Open it" });
    await user.click(opener);
    await user.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(opener);
  });

  it("returns the focus to the button that opened a confirmation after the researcher confirms", async () => {
    render(<Opener confirm />);
    const user = userEvent.setup();
    const opener = screen.getByRole("button", { name: "Open it" });
    await user.click(opener);
    await user.click(screen.getByRole("button", { name: "Cancel the job" }));
    expect(document.activeElement).toBe(opener);
  });

  it("describes a confirmation by its body text", () => {
    render(<ConfirmDialog title="Cancel the job?" body="The job stops and keeps no result." confirm="Cancel the job"
      onConfirm={() => {}} onClose={() => {}} />);
    expect(screen.getByRole("dialog").getAttribute("aria-describedby")).toBe(
      screen.getByText("The job stops and keeps no result.").id);
  });

  it("puts the focus on the element named by initialFocus", () => {
    function Probe() {
      const ref = useRef<HTMLInputElement>(null);
      return <Dialog title="T" onClose={() => {}} initialFocus={ref}><input ref={ref} aria-label="First" /></Dialog>;
    }
    render(<Probe />);
    expect(document.activeElement).toBe(screen.getByLabelText("First"));
  });
});
