// The editor's development demo: open a sample or an XYZ, SDF or MOL file, and edit it. The
// service opens and edits the structure; this page draws it. Start the service and the
// development server, and sign a browser in, with `npm run demo` in web/editor.
import { StrictMode, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import "../../app/src/styles/tokens.css";
import { EditorClient } from "../src/api/client";
import type { EditorSessionIn, EditorStateOut } from "../src/api/types";
import { MoleculeEditor } from "../src/ui/MoleculeEditor";
import "./demo.css";
import { editorTransport as demoTransport, signedIn } from "../../app/src/editorPage/transport";

const SAMPLES: Record<string, string> = {
  water: "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n",
  ethanol: `9
ethanol
C -0.0012 -0.0042 0.0000
C 1.5131 -0.0042 0.0000
O 1.9922 1.3436 0.0000
H -0.3785 1.0247 0.0000
H -0.3785 -0.5191 0.8909
H -0.3785 -0.5191 -0.8909
H 1.8902 -0.5191 0.8909
H 1.8902 -0.5191 -0.8909
H 2.9622 1.3133 0.0000
`,
};

const sample = (name: string): EditorSessionIn => ({ file: { name: `${name}.xyz`, text: SAMPLES[name] ?? "" } });

function download(name: string, text: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
}

function Demo() {
  const client = useMemo(() => new EditorClient(demoTransport), []);
  const [open, setOpen] = useState<EditorSessionIn>(() => sample("ethanol"));
  const [state, setState] = useState<EditorStateOut | null>(null);
  const [log, setLog] = useState("");
  const [error, setError] = useState<string | null>(null);
  // A browser test can read the client's round-trip timings here.
  (window as unknown as { qcwEditorClient: EditorClient }).qcwEditorClient = client;

  const onChange = async (next: EditorStateOut) => {
    setState(next);
    setLog((await client.exportSession(next.session_id)).log);
  };

  const openFile = async (file: File) => setOpen({ file: { name: file.name, text: await file.text() } });

  const save = async (what: "xyz" | "log") => {
    if (!state) return;
    const exported = await client.exportSession(state.session_id);
    if (what === "log") download("edit-log.txt", exported.log);
    else if (exported.xyz) download("edited.xyz", exported.xyz);
    else setError("the structure has no atoms to save");
  };

  const replay = async (file: File) => {
    if (!state) return;
    const result = await client.replay(state.session_id, await file.text());
    setError(result.ok ? null : `${file.name}: ${result.error}`);
    await onChange(result.state);
  };

  if (!signedIn()) {
    return <p className="demo-message">This tab is not signed in to the workbench service. Run <code>npm run demo</code> in web/editor, which opens a signed-in window.</p>;
  }

  return (
    <div className="demo">
      <header>
        <strong>Molecule editor demo</strong>
        <label>Open a structure file: <input type="file" accept=".xyz,.sdf,.mol,.json,.pdb,.cif,.mmcif,.vasp,.extxyz" data-testid="open-file" onChange={(e) => { const f = e.target.files?.[0]; if (f) void openFile(f); }} /></label>
        <button onClick={() => setOpen(sample("water"))}>Water</button>
        <button onClick={() => setOpen(sample("ethanol"))}>Ethanol</button>
        <button onClick={() => setOpen({})}>Empty</button>
        <button disabled={!state} onClick={() => void save("xyz")}>Save XYZ</button>
        <button disabled={!state} onClick={() => void save("log")}>Save log</button>
        <label>Replay a log: <input type="file" accept=".txt,.log" onChange={(e) => { const f = e.target.files?.[0]; if (f) void replay(f); }} /></label>
        {error && <span role="alert" className="demo-error">{error}</span>}
      </header>
      <MoleculeEditor client={client} open={open} onChange={(s) => void onChange(s)} />
      <details>
        <summary>Command log</summary>
        <pre data-testid="log">{log}</pre>
      </details>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Demo />
  </StrictMode>,
);
