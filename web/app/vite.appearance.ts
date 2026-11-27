// Puts src/boot/appearance-boot.js in the interface page's <head>, right after <meta charset>, as
// a classic, blocking script loaded from a file of the bundle, so it runs before the stylesheet
// applies and the page policy (script-src 'self') allows it. The sketcher page does not get it.
import { readFileSync } from "node:fs";
import type { Plugin } from "vite";

const SOURCE = new URL("./src/boot/appearance-boot.js", import.meta.url);
const NAME = "appearance-boot.js";

export function appearanceBoot(): Plugin {
  let build = false;
  return {
    name: "qcw-appearance-boot",
    configResolved(config) { build = config.command === "build"; },
    buildStart() {
      if (build) this.emitFile({ type: "asset", name: NAME, source: readFileSync(SOURCE, "utf8") });
    },
    transformIndexHtml: {
      order: "post",
      handler(html, ctx) {
        if (ctx.filename.endsWith("sketcher.html")) return html;
        let src = "/src/boot/appearance-boot.js"; // the dev server serves the file itself
        if (ctx.bundle) {
          const asset = Object.values(ctx.bundle).find((f) => {
            const names = f as { names?: string[]; name?: string };
            return f.type === "asset" && (names.names ?? [names.name]).includes(NAME);
          });
          if (!asset) throw new Error(`${NAME} was not emitted`);
          src = `./${asset.fileName}`;
        }
        // Right after <meta charset>, which stays the first element of <head> (check-bundle.mjs).
        const charset = /<meta\s+charset=[^>]*>/i.exec(html);
        if (!charset) throw new Error("index.html has no <meta charset> to put the appearance script after");
        const at = charset.index + charset[0].length;
        return `${html.slice(0, at)}\n    <script src="${src}"></script>${html.slice(at)}`;
      },
    },
  };
}
