// The 2D sketcher page, sketcher.html, which the new-job form opens in a sandboxed frame
// (src/submit/SketchDialog.tsx). It answers the parent's "qcw:get" with the drawing as a MOL
// block and talks to nothing else. The storage shim must load before Ketcher, which reads
// localStorage when it starts. Indigo is the "no render" build, a JavaScript file that embeds its WebAssembly as base64 (a blob: worker runs it): it draws and converts structures
// but does not make PNG or SVG images, so it carries no image-rendering libraries (docs/decisions.md).
import "./storage-shim";
import { Editor } from "ketcher-react";
import { StandaloneStructServiceProvider } from "ketcher-standalone/dist/jsNoRender";
import { createRoot } from "react-dom/client";
import "ketcher-react/dist/index.css";
import "./sketcher.css";

const provider = new StandaloneStructServiceProvider();

function reply(message: object): void {
  window.parent.postMessage(message, "*"); // the parent's origin is checked by the parent
}

createRoot(document.getElementById("sketcher")!).render(
  <Editor staticResourcesUrl="" structServiceProvider={provider as never}
    errorHandler={(message) => reply({ type: "qcw:error", message: String(message) })}
    onInit={(ketcher) => {
      window.addEventListener("message", (event) => {
        if (event.source !== window.parent || (event.data as { type?: unknown })?.type !== "qcw:get") return;
        ketcher.getMolfile().then((molfile) => reply({ type: "qcw:molfile", molfile }),
          (error: unknown) => reply({ type: "qcw:error", message: String(error) }));
      });
      reply({ type: "qcw:ready" });
    }} />,
);
