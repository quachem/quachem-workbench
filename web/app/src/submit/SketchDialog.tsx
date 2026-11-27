// The 2D sketcher (Ketcher) in a sandboxed frame. Ketcher needs 'unsafe-eval', inline styles
// and WebAssembly, which the main page's Content-Security-Policy refuses. The service serves
// sketcher.html with its own, wider policy, and the frame's sandbox gives it an opaque origin,
// so the sketcher cannot read this page, its cookie or the session key. The two talk only by
// postMessage: the frame says "qcw:ready", the page asks "qcw:get", and the frame answers
// "qcw:molfile" with the drawing as a MOL block.
import { useEffect, useRef, useState } from "react";
import { Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Marking } from "../ui/Badges";

export type SketchMessage =
  | { type: "qcw:ready" }
  | { type: "qcw:molfile"; molfile: string }
  | { type: "qcw:error"; message: string };

export function isSketchMessage(data: unknown): data is SketchMessage {
  const d = data as { type?: unknown; molfile?: unknown; message?: unknown } | null;
  return !!d && (d.type === "qcw:ready" || (d.type === "qcw:molfile" && typeof d.molfile === "string")
    || (d.type === "qcw:error" && typeof d.message === "string"));
}

/** The most characters of MOL block the workbench takes from the sketcher; the service's own limit. */
export const MAX_MOLFILE_CHARS = 1_000_000;

/** True for text of a bounded size that has a MOL block's counts line (V2000 or V3000) and its end line. */
export function isMolfile(text: string): boolean {
  if (text.length > MAX_MOLFILE_CHARS) return false;
  const lines = text.split(/\r?\n/, 5);
  return /V[23]000/.test(lines[3] ?? "") && /(^|\n)M  END\s*$/.test(text);
}

/** The atom count on a MOL block's counts line (its fourth line), or 0 when it has none. */
export function molfileAtoms(molfile: string): number {
  const counts = molfile.split(/\r?\n/)[3] ?? "";
  const n = Number(counts.slice(0, 3));
  return Number.isFinite(n) ? n : 0;
}

const LOAD_TIMEOUT_MS = 10_000;

export function SketchDialog({ onUse, onClose }: { onUse: (molfile: string) => void; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const frame = useRef<HTMLIFrameElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const [ready, setReady] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  // True from the moment this dialog asks the sketcher for the drawing until the answer comes: the
  // host accepts a drawing only as the answer to its own request, and only once.
  const pending = useRef(false);
  // The load warning's timer. It is stopped when the sketcher says it is ready, when the dialog
  // closes and when the dialog leaves the page, so the warning appears only for a sketcher that
  // never answered while the dialog was open.
  const loadTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const stopLoadTimer = () => {
    if (loadTimer.current !== null) clearTimeout(loadTimer.current);
    loadTimer.current = null;
  };
  useEffect(() => {
    dialog.current?.showModal();
    const listen = (event: MessageEvent) => {
      // Only the sketcher's own frame is heard; its origin is "null" because of the sandbox.
      if (event.source !== frame.current?.contentWindow || !isSketchMessage(event.data)) return;
      if (event.data.type === "qcw:ready") {
        stopLoadTimer();
        setReady(true);
        return;
      }
      if (!pending.current) return; // nothing was asked for: a drawing or an error is not taken
      pending.current = false;
      if (event.data.type === "qcw:error") setProblem(event.data.message);
      else if (!isMolfile(event.data.molfile)) {
        setProblem("The sketcher sent something that is not a MOL block, or is larger than the workbench accepts.");
      } else if (molfileAtoms(event.data.molfile) === 0) {
        setProblem("The drawing is empty. Draw a molecule, then choose Use this structure.");
      } else onUse(event.data.molfile);
    };
    window.addEventListener("message", listen);
    return () => window.removeEventListener("message", listen);
  }, [onUse]);
  useEffect(() => {
    // The browser focuses the sketcher's frame when the dialog opens, which Ketcher needs while it
    // loads: a sandboxed frame may not take the focus itself. Keys pressed inside the frame never
    // reach this page, so once the sketcher is ready the title becomes focusable and takes the
    // focus: Escape then closes the dialog, and Tab moves into the sketcher.
    if (ready) title.current?.focus();
  }, [ready]);
  useEffect(() => {
    // The sketcher page is a separate file of the bundle; say so when it does not answer.
    loadTimer.current = setTimeout(() => {
      loadTimer.current = null;
      setProblem((p) => p ?? "The sketcher did not load. Reload the page, or read a structure file or look a " +
        "name up instead.");
    }, LOAD_TIMEOUT_MS);
    return stopLoadTimer;
  }, []);
  return (
    <dialog ref={dialog} onClose={() => { stopLoadTimer(); onClose(); }} aria-labelledby="sketch-title"
      className="m-auto w-[min(96vw,940px)] rounded-lg border border-input bg-surface p-5 text-foreground shadow-xl backdrop:bg-[rgb(0_0_0/0.45)]">
      <h2 id="sketch-title" ref={title} tabIndex={ready ? -1 : undefined} className="outline-none">Draw the molecule</h2>
      <Hint className="mb-2">The drawing stays on this computer. The workbench adds hydrogens and builds a 3D
        structure from it with RDKit.</Hint>
      <iframe ref={frame} title="2D sketcher" src="sketcher.html" sandbox="allow-scripts"
        className="block h-[60vh] w-full rounded-md border border-input bg-surface" />
      {!ready && !problem && <p role="status" className="mt-2">Loading the sketcher...</p>}
      {problem && <Marking as="p" tone="warning" role="alert">{problem}</Marking>}
      <div className="mt-3 flex flex-wrap gap-2">
        <Button type="button" disabled={!ready}
          onClick={() => {
            setProblem(null);
            pending.current = true;
            frame.current?.contentWindow?.postMessage({ type: "qcw:get" }, "*");
          }}>
          Use this structure</Button>
        <Button type="button" variant="outline" onClick={() => dialog.current?.close()}>Cancel</Button>
      </div>
    </dialog>
  );
}
