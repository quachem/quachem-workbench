// The job input and the files a script job sends, and the form's checks of the script's limits.
import { describe, expect, it } from "vitest";
import { bytesToBase64, readFileBase64, textToBase64 } from "./base64";
import { draftProblems, emptyScript, scriptProblems, toSubmission, type Draft } from "./draft";
import { buildScriptInput, type ScriptDraft } from "./jobInput";
import { hoursToMinutes, withInputs } from "./ScriptStep";
import { stopAfterText, summaryLines } from "./summary";

const SCAN: ScriptDraft = { fileName: "scan.py", text: "print('é')\n", device: "gpu", timeLimitMinutes: 120,
  inputs: [{ name: "angles.csv", bytes: 6, base64: "MTA0LjUK" }] };

const draft = (fields: Partial<Draft> = {}): Draft => ({ project: "prj-thesis", molecules: [], task: "opt-freq", method: null,
  basis: null, mode: "script", script: SCAN, target: "stub", device: "auto", startAt: null, priority: "0", after: [], setName: "",
  ...fields });

describe("base64 for script files", () => {
  it("encodes text as UTF-8 before base64, as the service decodes it", () => {
    expect(textToBase64("print('é')\n")).toBe("cHJpbnQoJ8OpJykK");
  });

  it("encodes bytes above the slice size in one piece", () => {
    const bytes = new Uint8Array(70_000).fill(65);
    expect(atob(bytesToBase64(bytes))).toBe("A".repeat(70_000));
  });

  it("reads a chosen file as its size and base64 text", async () => {
    expect(await readFileBase64(new Blob(["104.5\n"]))).toEqual({ bytes: 6, base64: "MTA0LjUK" });
  });
});

describe("the job input of a script job", () => {
  it("writes the [script] table, then one [[molecule]] entry per molecule, and sends the script and its input as base64", () => {
    const { inputToml, scriptFiles } = buildScriptInput(SCAN, [
      { name: "water", source: { kind: "smiles", smiles: "O" }, charge: null },
      { name: "hydroxide", source: { kind: "xyz", xyz: "O 0 0 0\nH 0 0 0.97" }, charge: -1 }]);
    expect(inputToml).toBe('[script]\nfile = "scan.py"\ninputs = ["angles.csv"]\ndevice = "gpu"\ntime_limit_minutes = 120\n\n' +
      '[[molecule]]\nname = "water"\nsmiles = "O"\n\n[[molecule]]\nname = "hydroxide"\nxyz = "O 0 0 0\\nH 0 0 0.97"\ncharge = -1\n');
    expect(scriptFiles).toEqual({ "scan.py": "cHJpbnQoJ8OpJykK", "angles.csv": "MTA0LjUK" });
  });

  it("leaves out the inputs and the time limit when there are none, so the service applies its default", () => {
    const { inputToml } = buildScriptInput({ ...SCAN, inputs: [], device: "cpu", timeLimitMinutes: null }, []);
    expect(inputToml).toBe('[script]\nfile = "scan.py"\ndevice = "cpu"\n');
  });

  it("is sent with the rows that hold a molecule, script_files, and no device of its own in the body", () => {
    const body = toSubmission(draft({ molecules: [{ name: "", kind: "smiles", text: "", charge: "" },
      { name: "water", kind: "smiles", text: "O", charge: "" }] }));
    expect([body.input_toml.match(/\[\[molecule\]\]/g)?.length, body.device, Object.keys(body.script_files ?? {})])
      .toEqual([1, null, ["scan.py", "angles.csv"]]);
  });
});

describe("the form's checks of a script", () => {
  it("names a script above 256 KiB with its size", () => {
    expect(scriptProblems({ ...emptyScript(), text: "#".repeat(257 * 1024) })).toEqual([
      "The script is 257 KiB (263168 bytes), and a script holds at most 256 KiB (262144 bytes)."]);
  });

  it("names 21 input files as one too many", () => {
    const inputs = Array.from({ length: 21 }, (_, i) => ({ name: `in${i + 1}.txt`, bytes: 1, base64: "MQ==" }));
    expect(scriptProblems({ ...emptyScript(), text: "x = 1\n", inputs })).toEqual([
      "There are 21 input files, and a script job takes at most 20."]);
  });

  it("names input files above 10 MiB together", () => {
    const inputs = [{ name: "a.bin", bytes: 6 * 1024 * 1024, base64: "" }, { name: "b.bin", bytes: 5 * 1024 * 1024, base64: "" }];
    expect(scriptProblems({ ...emptyScript(), text: "x = 1\n", inputs })).toEqual([
      "The input files come to 11 MiB, and a script job takes at most 10 MiB of input files."]);
  });

  it("names a file name without .py, an empty script, a reserved input name and a time limit above 7 days", () => {
    expect(scriptProblems({ fileName: "run.txt", text: " ", device: "cpu", timeLimitMinutes: 10081,
      inputs: [{ name: "structure.xyz", bytes: 1, base64: "MQ==" }] })).toEqual([
      "The script's file name must be 1 to 100 letters, digits, '.', '_' or '-', starting with a letter or digit, and end in .py.",
      "Write a script, upload one or start from a template.",
      "An input file cannot be called structure.xyz, because the job folder holds the molecule under that name.",
      "The time limit must be from 1 minute to 168 hours (7 days), in whole minutes."]);
  });

  it("accepts a script job without a molecule, and ignores empty rows", () => {
    expect(draftProblems(draft({ molecules: [{ name: "", kind: "smiles", text: "", charge: "" }] }))).toEqual([]);
  });
});

describe("the parts of Your script", () => {
  it("reads the hours field as minutes, empty as the default and other text as a problem", () => {
    expect([hoursToMinutes(""), hoursToMinutes("2"), hoursToMinutes("0.5"), Number.isNaN(hoursToMinutes("two"))])
      .toEqual([null, 120, 30, true]);
  });

  it("replaces an input file that is added again under the same name", () => {
    const one = { name: "a.csv", bytes: 1, base64: "MQ==" };
    expect(withInputs([one, { name: "b.csv", bytes: 1, base64: "MQ==" }], [{ ...one, bytes: 2, base64: "MTI=" }]).map((i) => [i.name, i.bytes]))
      .toEqual([["b.csv", 1], ["a.csv", 2]]);
  });

  it("states the script, its device and its time limit in the summary", () => {
    expect(summaryLines(draft(), undefined, undefined)).toEqual(["No molecule: one job runs the script",
      "Your script scan.py, on the GPU, stops after 2 hours", "Runs on stub"]);
    expect([stopAfterText(null), stopAfterText(90), stopAfterText(2880)]).toEqual(["1 day", "1 hour 30 minutes", "2 days"]);
  });
});
