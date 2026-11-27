// @vitest-environment node
import { readdirSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { loadVendored, vendoredProblems } from "../../../scripts/vendored.ts";

const web = join(process.cwd(), "..");

describe("vendored third-party material", () => {
  it("matches the reviewed files and carries each licence text", () => {
    expect(vendoredProblems(web, loadVendored(web))).toEqual([]);
  });

  it("lists every font file the interface ships", () => {
    const listed = loadVendored(web).flatMap((e) => Object.keys(e.files));
    const fonts = readdirSync(join(web, "app/src/fonts")).map((f) => `app/src/fonts/${f}`);
    expect(fonts.filter((f) => !listed.includes(f))).toEqual([]);
  });

  it("reports a font file that differs from the reviewed one", () => {
    const [inter] = loadVendored(web);
    const changed = { ...inter!, files: { "app/src/fonts/InterVariable.woff2": "0".repeat(64) } };
    expect(vendoredProblems(web, [changed])).toEqual([expect.stringContaining("differs from the reviewed file")]);
  });
});
