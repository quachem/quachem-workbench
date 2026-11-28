// The 2D sketcher page, sketcher.html, which the new-job form opens in a sandboxed frame
// (src/submit/SketchDialog.tsx). It answers the parent's "qcw:get" with the drawing as a MOL
// block, opens the structure the parent sends with "qcw:load", pans with the middle mouse button,
// and talks to nothing else. The storage shim must load before Ketcher, which reads
// localStorage when it starts. Indigo is the "no render" build, a JavaScript file that embeds its WebAssembly as base64 (a blob: worker runs it): it draws and converts structures
// but does not make PNG or SVG images, so it carries no image-rendering libraries (docs/decisions.md).
import "./storage-shim";
import type { Ketcher } from "ketcher-core";
import { Editor } from "ketcher-react";
import { StandaloneStructServiceProvider } from "ketcher-standalone/dist/jsNoRender";
import { createRoot } from "react-dom/client";
import "ketcher-react/dist/index.css";
import "./sketcher.css";

const provider = new StandaloneStructServiceProvider();

/** The part of Ketcher's renderer that its own hand tool moves (HandTool in ketcher-react 3.21). */
interface Render {
  options: { zoom: number };
  setViewBox: (change: (view: { minX: number; minY: number }) => object) => void;
  update: (force: boolean) => void;
}

/**
 * Panning with the middle mouse button. While the button is held, the view moves exactly as
 * Ketcher's hand tool moves it (the pointer's distance divided by the zoom, taken from minX and
 * minY of the view box), and the active tool is left alone: the middle button never reaches
 * Ketcher's tools. Ketcher's own keys and tools are not changed.
 */
function panWithMiddleButton(root: HTMLElement, ketcher: Ketcher): void {
  const render = () => (ketcher.editor as unknown as { render: Render }).render;
  let last: { x: number; y: number } | null = null;
  root.addEventListener("mousedown", (e) => {
    if (e.button !== 1) return;
    e.preventDefault(); // no autoscroll cursor
    e.stopPropagation();
    last = { x: e.clientX, y: e.clientY };
  }, { capture: true });
  window.addEventListener("mousemove", (e) => {
    if (last === null) return;
    e.stopPropagation();
    const rnd = render();
    const dx = (e.clientX - last.x) / rnd.options.zoom;
    const dy = (e.clientY - last.y) / rnd.options.zoom;
    last = { x: e.clientX, y: e.clientY };
    rnd.setViewBox((view) => ({ ...view, minX: view.minX - dx, minY: view.minY - dy }));
  }, { capture: true });
  window.addEventListener("mouseup", (e) => {
    if (last === null || e.button !== 1) return;
    e.stopPropagation();
    last = null;
    render().update(false);
  }, { capture: true });
  root.addEventListener("auxclick", (e) => { if (e.button === 1) e.preventDefault(); });
}

function reply(message: object): void {
  window.parent.postMessage(message, "*"); // the parent's origin is checked by the parent
}

createRoot(document.getElementById("sketcher")!).render(
  <Editor staticResourcesUrl="" structServiceProvider={provider as never}
    errorHandler={(message) => reply({ type: "qcw:error", message: String(message) })}
    onInit={(ketcher) => {
      panWithMiddleButton(document.getElementById("sketcher")!, ketcher);
      window.addEventListener("message", (event) => {
        if (event.source !== window.parent) return;
        const data = event.data as { type?: unknown; molfile?: unknown } | null;
        if (data?.type === "qcw:get") {
          ketcher.getMolfile().then((molfile) => reply({ type: "qcw:molfile", molfile }),
            (error: unknown) => reply({ type: "qcw:error", message: String(error) }));
        } else if (data?.type === "qcw:load" && typeof data.molfile === "string") {
          ketcher.setMolecule(data.molfile).then(() => reply({ type: "qcw:loaded" }),
            (error: unknown) => reply({ type: "qcw:error", message: String(error) }));
        }
      });
      reply({ type: "qcw:ready" });
    }} />,
);
