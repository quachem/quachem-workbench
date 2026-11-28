// The 3D editor in a frame. The editor page (editor.html, src/editorPage/main.tsx) has the
// interface's own origin and policy, and it sends every edit to the workbench service with the
// browser session's key, as this page does. The two windows talk by postMessage
// (src/editorPage/protocol.ts): the frame says "qcw:editor-ready", this dialog answers
// "qcw:editor-open" with what to open, and the frame sends "qcw:editor-use" with the edited
// structure and its command log when the researcher chooses Use this structure. Only the frame's
// own window, with this page's origin, is heard.
import { useEffect, useRef, useState } from "react";
import type { EditorSessionIn } from "@qcw/editor";
import { Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { isEditorMessage, type EditorOpenMessage } from "../editorPage/protocol";
import { Marking } from "../ui/Badges";
import { Dialog } from "../ui/Dialog";

/** What the editor hands back: the structure as XYZ text, its command log, its name and charge. */
export interface EditedStructure {
  xyz: string;
  log: string;
  name: string | null;
  charge: number;
}

const LOAD_TIMEOUT_MS = 15_000;

/** The number of commands in an editor log: its lines that are not comments. */
export function logCommands(log: string): number {
  return log.split(/\r?\n/).filter((line) => line.trim() !== "" && !line.trim().startsWith("#")).length;
}

/** The line under a structure that came from the editor, for example "Edited in the 3D editor (12 commands)." */
export function editedOrigin(log: string): string {
  const n = logCommands(log);
  return n === 0 ? "Opened in the 3D editor, with no edits." : `Edited in the 3D editor (${n} command${n === 1 ? "" : "s"}).`;
}

export function EditorDialog({ open, onUse, onClose }: { open: EditorSessionIn; onUse: (m: EditedStructure) => void; onClose: () => void }) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [ready, setReady] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const loadTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const stopLoadTimer = () => {
    if (loadTimer.current !== null) clearTimeout(loadTimer.current);
    loadTimer.current = null;
  };
  useEffect(() => {
    const listen = (event: MessageEvent) => {
      const own = frame.current?.contentWindow;
      if (!own || event.source !== own || event.origin !== location.origin || !isEditorMessage(event.data)) return;
      const data = event.data;
      if (data.type === "qcw:editor-ready") {
        stopLoadTimer();
        setReady(true);
        const message: EditorOpenMessage = { type: "qcw:editor-open", ...open };
        own.postMessage(message, location.origin);
      } else if (data.type === "qcw:editor-error") {
        setProblem(data.message);
      } else {
        setProblem(null);
        onUse({ xyz: data.xyz, log: data.log, name: data.name, charge: data.molecule.charge ?? 0 });
      }
    };
    window.addEventListener("message", listen);
    return () => window.removeEventListener("message", listen);
  }, [open, onUse]);
  useEffect(() => {
    loadTimer.current = setTimeout(() => {
      loadTimer.current = null;
      setProblem((p) => p ?? "The 3D editor did not load. Reload the page and open the editor again.");
    }, LOAD_TIMEOUT_MS);
    return stopLoadTimer;
  }, []);
  return (
    <Dialog title="Edit in 3D" size="lg" maximisable resizable className="group/editor" initialFocus={frame}
      onClose={() => { stopLoadTimer(); onClose(); }}
      actions={(close) => <Button type="button" variant="outline" onClick={() => close()}>Cancel</Button>}>
      <div className="flex h-full flex-col">
        <Hint className="mb-2">The workbench service on this computer applies each edit and keeps a log of the commands,
          which the job's provenance records. Type help in the editor's command line for the list of commands.</Hint>
        <iframe ref={frame} title="3D editor" src="editor.html"
          className="block h-[70vh] w-full rounded-md border border-input bg-surface group-data-[maximised=true]/editor:h-auto group-data-[maximised=true]/editor:min-h-0 group-data-[maximised=true]/editor:flex-1" />
        {!ready && !problem && <p role="status" className="mt-2">Loading the 3D editor...</p>}
        {problem && <Marking as="p" tone="warning" role="alert">{problem}</Marking>}
      </div>
    </Dialog>
  );
}
