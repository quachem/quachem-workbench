import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { isMolfile, MAX_MOLFILE_CHARS, SketchDialog } from "./SketchDialog";

// jsdom has no modal dialogs; a browser's showModal opens the dialog and traps focus in it.
HTMLDialogElement.prototype.showModal ??= function showModal(this: HTMLDialogElement) { this.setAttribute("open", ""); };
HTMLDialogElement.prototype.close ??= function close(this: HTMLDialogElement) { this.removeAttribute("open"); };

afterEach(() => vi.useRealTimers());

const THREE = "\n  Ketcher\n\n  3  2  0  0  0  0  0  0  0  0999 V2000\nM  END\n";
const ETHANOL_MOL = "\n  Ketcher\n\n  3  2  0  0  0  0  0  0  0  0999 V2000\n    0.0000    0.0000    0.0000 C   0  0\n    1.2500    0.0000    0.0000 C   0  0\n    2.5000    0.0000    0.0000 O   0  0\n  1  2  1  0\n  2  3  1  0\nM  END\n";
const EMPTY = "\n  Ketcher\n\n  0  0  0  0  0  0  0  0  0  0999 V2000\nM  END\n";

function open() {
  const onUse = vi.fn();
  render(<SketchDialog onUse={onUse} onClose={() => {}} />);
  const frame = screen.getByTitle("2D sketcher") as HTMLIFrameElement;
  const from = (source: Window | null, data: unknown) =>
    act(() => { window.dispatchEvent(new MessageEvent("message", { data, source })); });
  /** The researcher chooses Use this structure: the sketcher is ready, and the dialog asks for the drawing. */
  const ask = () => {
    from(frame.contentWindow, { type: "qcw:ready" });
    fireEvent.click(screen.getByRole("button", { name: "Use this structure" }));
  };
  return { onUse, frame, from, ask };
}

describe("the sketcher dialog", () => {
  it("puts the focus on its title once the sketcher is ready, so Escape reaches the dialog and Tab enters the sketcher next", () => {
    const { frame, from } = open();
    const title = screen.getByRole("heading", { name: "Draw the molecule" });
    expect(document.activeElement).not.toBe(title);
    from(frame.contentWindow, { type: "qcw:ready" });
    expect(document.activeElement).toBe(title);
    expect(title.getAttribute("tabindex")).toBe("-1");
  });

  it("loads the sketcher page in a frame sandboxed to scripts only, so it has an opaque origin", () => {
    const { frame } = open();
    expect(frame.getAttribute("sandbox")).toBe("allow-scripts");
    expect(frame.getAttribute("src")).toBe("sketcher.html");
  });

  it("uses a drawing only when the sketcher's own frame sends it, and refuses an empty drawing", () => {
    const { onUse, frame, from, ask } = open();
    ask();
    from(window, { type: "qcw:molfile", molfile: THREE });
    expect(onUse).not.toHaveBeenCalled();
    from(frame.contentWindow, { type: "qcw:molfile", molfile: EMPTY });
    expect(screen.getByRole("alert").textContent).toBe("The drawing is empty. Draw a molecule, then choose Use this structure.");
    expect(onUse).not.toHaveBeenCalled();
    ask(); // the researcher asks again
    from(frame.contentWindow, { type: "qcw:molfile", molfile: THREE });
    expect(onUse).toHaveBeenCalledWith(THREE);
  });

  it("refuses a drawing that is not a MOL block or is larger than the workbench accepts, and never uses it", () => {
    const { onUse, frame, from, ask } = open();
    const notMol = ["hello", "CCO", THREE.replace("V2000", ""), THREE.replace("M  END", "")];
    const huge = THREE.replace("M  END", " ".repeat(1_000_001) + "M  END");
    for (const molfile of [...notMol, huge]) {
      ask();
      from(frame.contentWindow, { type: "qcw:molfile", molfile });
      expect(screen.getByRole("alert").textContent, molfile.slice(0, 20)).toBe(
        "The sketcher sent something that is not a MOL block, or is larger than the workbench accepts.");
    }
    expect(onUse).not.toHaveBeenCalled();
    expect(isMolfile(THREE)).toBe(true);
    expect(isMolfile(THREE.replace("V2000", "V3000"))).toBe(true);
    expect(MAX_MOLFILE_CHARS).toBe(1_000_000);
  });

  it("takes a drawing or an error only as the answer to its own request, and only once", () => {
    const { onUse, frame, from, ask } = open();
    from(frame.contentWindow, { type: "qcw:ready" });
    from(frame.contentWindow, { type: "qcw:molfile", molfile: THREE }); // nothing was asked for
    from(frame.contentWindow, { type: "qcw:error", message: "unasked" });
    expect(onUse).not.toHaveBeenCalled();
    expect(screen.queryByRole("alert")).toBeNull();
    ask();
    from(frame.contentWindow, { type: "qcw:molfile", molfile: THREE });
    from(frame.contentWindow, { type: "qcw:molfile", molfile: THREE }); // a second answer to one request
    expect(onUse).toHaveBeenCalledTimes(1);
    ask();
    from(frame.contentWindow, { type: "qcw:error", message: "Ketcher stopped" });
    expect(screen.getByRole("alert").textContent).toBe("Ketcher stopped");
  });

  it("ignores every message that is not one of the sketcher's three", () => {
    const { onUse, frame, from, ask } = open();
    ask();
    from(frame.contentWindow, { type: "qcw:molfile", molfile: 3 });
    from(frame.contentWindow, "qcw:molfile");
    from(frame.contentWindow, null);
    expect(onUse).not.toHaveBeenCalled();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("says so when the sketcher does not load", () => {
    vi.useFakeTimers();
    open();
    expect(screen.getByRole("status").textContent).toBe("Loading the sketcher...");
    act(() => { vi.advanceTimersByTime(10_000); });
    expect(screen.getByRole("alert").textContent).toBe("The sketcher did not load. Reload the page, or read a " +
      "structure file or look a name up instead.");
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("shows no load warning after the ten seconds when the sketcher said it was ready first", () => {
    vi.useFakeTimers();
    const { frame, from } = open();
    act(() => { vi.advanceTimersByTime(3_000); });
    from(frame.contentWindow, { type: "qcw:ready" });
    act(() => { vi.advanceTimersByTime(10_000); });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("stops the load timer when the dialog closes, so no warning appears after the ten seconds", () => {
    vi.useFakeTimers();
    open();
    act(() => {
      const dialog = screen.getByRole("dialog", { hidden: true });
      dialog.removeAttribute("open"); // what the browser does before it sends the close event
      dialog.dispatchEvent(new Event("close"));
    });
    expect(vi.getTimerCount()).toBe(0);
    act(() => { vi.advanceTimersByTime(10_000); });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("leaves no load timer running once the dialog is removed from the page", () => {
    vi.useFakeTimers();
    const onUse = vi.fn();
    const { unmount } = render(<SketchDialog onUse={onUse} onClose={() => {}} />);
    expect(vi.getTimerCount()).toBe(1);
    unmount();
    expect(vi.getTimerCount()).toBe(0);
  });

  it("enables Use this structure only after the sketcher says it is ready, and asks it for the drawing", () => {
    const { frame, from } = open();
    const use = screen.getByRole("button", { name: "Use this structure" }) as HTMLButtonElement;
    expect(use.disabled).toBe(true);
    from(frame.contentWindow, { type: "qcw:ready" });
    expect(use.disabled).toBe(false);
    const post = vi.spyOn(frame.contentWindow!, "postMessage");
    fireEvent.click(use);
    expect(post).toHaveBeenCalledWith({ type: "qcw:get" }, "*");
  });

  it("lists Ketcher's own keys beside the sketcher", () => {
    render(<SketchDialog onUse={() => {}} onClose={() => {}} />);
    const list = screen.getByRole("list", { name: "Sketcher keys" });
    expect(within(list).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Escape or Shift+Tab: select tool", "Delete or Backspace: erase", "Ctrl+Alt+H: hand tool (pan)",
      "Middle mouse button: pan without changing tool", "Ctrl+Z and Ctrl+Y: undo and redo"]);
  });

  it("lets the frame use full screen, so Ketcher's full-screen button works", () => {
    render(<SketchDialog onUse={() => {}} onClose={() => {}} />);
    expect(screen.getByTitle("2D sketcher").getAttribute("allow")).toBe("fullscreen");
  });

  it("offers Maximise and Restore for the dialog", () => {
    render(<SketchDialog onUse={() => {}} onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Maximise" }));
    expect(screen.getByRole("dialog", { hidden: true }).getAttribute("data-maximised")).toBe("true");
    expect(screen.getByRole("button", { name: "Restore" })).toBeTruthy();
  });

  it("sends the current structure to the sketcher once it is ready", () => {
    render(<SketchDialog onUse={() => {}} onClose={() => {}} initial={ETHANOL_MOL} />);
    const frame = screen.getByTitle("2D sketcher") as HTMLIFrameElement;
    const post = vi.spyOn(frame.contentWindow!, "postMessage");
    expect(post).not.toHaveBeenCalled();
    act(() => { window.dispatchEvent(new MessageEvent("message", { data: { type: "qcw:ready" }, source: frame.contentWindow })); });
    expect(post).toHaveBeenCalledWith({ type: "qcw:load", molfile: ETHANOL_MOL }, "*");
  });

  it("sends nothing to open when the form holds no structure", () => {
    const { frame, from } = open();
    const post = vi.spyOn(frame.contentWindow!, "postMessage");
    from(frame.contentWindow, { type: "qcw:ready" });
    expect(post).not.toHaveBeenCalled();
  });

  it("says so when the sketcher cannot open the current structure", () => {
    render(<SketchDialog onUse={() => {}} onClose={() => {}} initial={ETHANOL_MOL} />);
    const frame = screen.getByTitle("2D sketcher") as HTMLIFrameElement;
    const from = (data: unknown) => act(() => { window.dispatchEvent(new MessageEvent("message", { data, source: frame.contentWindow })); });
    from({ type: "qcw:ready" });
    from({ type: "qcw:error", message: "bad molfile" });
    expect(screen.getByRole("alert").textContent).toBe("The sketcher could not open the current structure: bad molfile");
  });
});
