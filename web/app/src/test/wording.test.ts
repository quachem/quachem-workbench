// @vitest-environment node
// The interface's words contain none of the project's internal phrases (U31). The test parses each
// source file with the TypeScript compiler and reads every piece of text in it: JSX text, string
// literals wherever they are (attributes, object properties such as header: and label:, JSX
// expressions, arguments) and the static parts of template literals. Comments are not part of the
// syntax tree. Code that is not text is left out: module paths in imports and exports, string
// literal types, and the keys of element lookups such as settings["grid_level"]. Text inside
// `backquotes` within a string names a key the researcher types, so it is left out before matching.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import ts from "typescript";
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

/** True for a string that is code rather than text: a module path, a literal type or a lookup key. */
function isCode(node: ts.Node): boolean {
  const parent = node.parent;
  return ts.isImportDeclaration(parent) || ts.isExportDeclaration(parent) || ts.isExternalModuleReference(parent)
    || ts.isLiteralTypeNode(parent) || (ts.isElementAccessExpression(parent) && parent.argumentExpression === node)
    || (ts.isCallExpression(parent) && parent.expression.kind === ts.SyntaxKind.ImportKeyword);
}

/** Every piece of text in a source file, with the line it starts on. */
function readable(source: string, name = "probe.tsx"): { line: number; text: string }[] {
  const file = ts.createSourceFile(name, source, ts.ScriptTarget.Latest, true,
    name.endsWith(".ts") ? ts.ScriptKind.TS : ts.ScriptKind.TSX);
  const out: { line: number; text: string }[] = [];
  const add = (node: ts.Node, text: string) => {
    if (/[A-Za-z]/.test(text)) out.push({ line: file.getLineAndCharacterOfPosition(node.getStart(file)).line + 1, text });
  };
  const visit = (node: ts.Node): void => {
    if (ts.isJsxText(node)) add(node, node.text.replace(/\s+/g, " "));
    else if ((ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) && !isCode(node)) add(node, node.text);
    else if (ts.isTemplateHead(node) || ts.isTemplateMiddle(node) || ts.isTemplateTail(node)) add(node, node.text);
    ts.forEachChild(node, visit);
  };
  visit(file);
  return out.map(({ line, text }) => ({ line, text: text.replace(/`[^`]*`/g, "") }));
}

const jargonIn = (source: string) => readable(source).flatMap(({ text }) => JARGON.filter((j) => text.includes(j)));
const confirmedIn = (source: string, name?: string) => readable(source, name).filter(({ text }) => text.trim() === "Confirmed");

describe("the interface's words", () => {
  it("contain none of the project's internal phrases", () => {
    const found = ROOTS.flatMap((root) => files(root)).flatMap((f) => readable(readFileSync(f, "utf8"), f)
      .flatMap(({ line, text }) => JARGON.filter((j) => text.includes(j)).map((j) => `${f}:${line}: ${j}`)));
    expect(found).toEqual([]);
  });

  it("never title a column Confirmed", () => {
    const found = ROOTS.flatMap((root) => files(root))
      .flatMap((f) => confirmedIn(readFileSync(f, "utf8"), f).map(({ line }) => `${f}:${line}`));
    expect(found).toEqual([]);
  });
});

describe("the wording scan's probes", () => {
  it("reads a string in an object property", () => {
    expect(jargonIn(`const columns = [{ header: "grid_level", label: "tier C" }];`)).toEqual(["grid_level", "tier C"]);
  });

  it("reads the static parts of a template literal", () => {
    expect(jargonIn("const hint = `Workbench choice, ${x} and more`;")).toEqual(["Workbench choice,"]);
  });

  it("reads a string in a JSX expression", () => {
    expect(jargonIn(`const cell = <td>{"temperature_k"}</td>;`)).toEqual(["temperature_k"]);
  });

  it("reads a template literal in a JSX expression", () => {
    expect(jargonIn("const p = <p>{`Workbench choice, ${x}`}</p>;")).toEqual(["Workbench choice,"]);
  });

  it("reads JSX text across lines and an attribute", () => {
    expect(jargonIn(`const p = <p title="a documented limit">The\n  tier A runs</p>;`)).toEqual(["documented limit", "tier A"]);
  });

  it("reads a single-quoted string passed to a function", () => {
    expect(jargonIn(`notify('the submitted input: bad');`)).toEqual(["submitted input:"]);
  });

  it("leaves out comments, lookup keys, literal types, module paths and backquoted keys", () => {
    expect(jargonIn([
      `// grid_level in a comment`, `/* tier C */`, `import x from "./grid_level";`,
      `const v = settings["grid_level"];`, `type K = "grid_level";`,
      "const t = \"set `grid_level` in the input\";",
    ].join("\n"))).toEqual([]);
  });

  it("finds a Confirmed column in a JSX expression, a single-quoted header and table text", () => {
    expect(confirmedIn(`const a = <th>{"Confirmed"}</th>;`)).toHaveLength(1);
    expect(confirmedIn(`const b = { header: 'Confirmed' };`)).toHaveLength(1);
    expect(confirmedIn(`const c = <th className="x"> Confirmed </th>;`)).toHaveLength(1);
  });
});
