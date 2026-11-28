// @vitest-environment node
// The interface's words contain none of the project's internal phrases (U31). The test reads the
// text a person reads: JSX text between tags (also across lines), quoted text in the attributes a
// reader sees, and sentences in double-quoted strings. Comments are not interface text, and text
// inside `backquotes` names a key the researcher types, so both are left out before matching.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const JARGON = ["documented limit", "tier C", "tier A", "Workbench display choice", "Workbench choice,",
  "provisional default:", "grid_level", "scf_conv_tol", "opt_convergence", "opt_max_steps", "pressure_pa",
  "temperature_k", "SetThreadExecutionState", "submitted input:"];

const ROOTS = ["src", "../editor/src"];

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    if (statSync(p).isDirectory()) return n === "mock" || n === "test" ? [] : files(p);
    return /\.tsx?$/.test(n) && !/\.test\.tsx?$/.test(n) && !n.endsWith(".d.ts") ? [p] : [];
  });
}

/** The source with its comments blanked out and its line breaks kept. */
function withoutComments(source: string): string {
  const blank = (s: string) => s.replace(/[^\n]/g, " ");
  return source.replace(/\/\*[\s\S]*?\*\//g, blank)
    .replace(/(^|[^:"'`\\])(\/\/[^\n]*)/gm, (_m, before: string, comment: string) => before + blank(comment));
}

/** Text a person reads, with the line it starts on. */
function readable(raw: string): { line: number; text: string }[] {
  const source = withoutComments(raw);
  const out: { line: number; text: string }[] = [];
  const lineOf = (index: number) => source.slice(0, index).split("\n").length;
  for (const m of source.matchAll(/>([^<>{}]*[A-Za-z][^<>{}]*)</g)) {
    out.push({ line: lineOf(m.index + 1), text: m[1]!.replace(/\s+/g, " ") });
  }
  source.split("\n").forEach((l, i) => {
    for (const m of l.matchAll(/\b(?:title|placeholder|aria-label|label|hint|legend)=["{]`?"?([^"`}]+)/g)) out.push({ line: i + 1, text: m[1]! });
    // Words in double-quoted strings: any string with a space, as messages built in TypeScript are.
    for (const m of l.matchAll(/"([^"]*\s[^"]*)"/g)) out.push({ line: i + 1, text: m[1]! });
  });
  return out.map(({ line, text }) => ({ line, text: text.replace(/`[^`]*`/g, "") }));
}

describe("the interface's words", () => {
  it("contain none of the project's internal phrases", () => {
    const found = ROOTS.flatMap((root) => files(root)).flatMap((f) => readable(readFileSync(f, "utf8"))
      .flatMap(({ line, text }) => JARGON.filter((j) => text.includes(j)).map((j) => `${f}:${line}: ${j}`)));
    expect(found).toEqual([]);
  });

  it("never title a column Confirmed", () => {
    const found = ROOTS.flatMap((root) => files(root))
      .filter((f) => /header: "Confirmed"|<th[^>]*>\s*Confirmed\s*</.test(readFileSync(f, "utf8")));
    expect(found).toEqual([]);
  });
});
