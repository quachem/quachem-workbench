import { EditorView } from "@codemirror/view";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { SCRIPT_TEMPLATES } from "../api/mock/scripts";
import { ApiProvider } from "../app/api-context";
import { choose } from "../test/select";
import { emptyScript } from "./draft";
import type { ScriptDraft } from "./jobInput";
import ScriptEditor from "./ScriptEditor";
import { ScriptStep } from "./ScriptStep";

function Harness({ start }: { start: ScriptDraft }) {
  const [v, setV] = useState(start);
  return <><ScriptStep value={v} onChange={setV} /><output data-testid="script">{JSON.stringify(v)}</output></>;
}

function setup(start: ScriptDraft = emptyScript()) {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}><Harness start={start} /></QueryClientProvider></ApiProvider>);
  return userEvent.setup();
}

const current = () => JSON.parse(screen.getByTestId("script").textContent!) as ScriptDraft;
/** The editor's text as CodeMirror holds it. */
const editorText = async () => EditorView.findFromDOM((await screen.findByRole("textbox", { name: "Script" })))!.state.doc.toString();
const SINGLE_POINT = SCRIPT_TEMPLATES[0]!;

describe("Your script", () => {
  it("fills the editor, the file name and the device from a template chosen while the editor is empty", async () => {
    const user = setup();
    await choose(user, screen.getByLabelText("Start from a template"), "Single point");
    await waitFor(async () => expect(await editorText()).toBe(SINGLE_POINT.text));
    expect([current().fileName, current().device, current().text]).toEqual(["single_point.py", "cpu", SINGLE_POINT.text]);
  });

  it("asks before a template replaces a script, and keeps the script when the researcher says so", async () => {
    const user = setup({ ...emptyScript(), text: "x = 1\n" });
    await choose(user, screen.getByLabelText("Start from a template"), "Single point");
    await user.click(await screen.findByRole("button", { name: "Keep my script" }));
    expect(current().text).toBe("x = 1\n");
    await choose(user, screen.getByLabelText("Start from a template"), "Single point");
    await user.click(await screen.findByRole("button", { name: "Replace it" }));
    await waitFor(() => expect(current().text).toBe(SINGLE_POINT.text));
  });

  it("reads an uploaded .py file into the editor under the file's name", async () => {
    const user = setup();
    await user.upload(screen.getByLabelText("Read a Python script"), new File(["import qcw_script\n"], "mine.py", { type: "text/x-python" }));
    await waitFor(() => expect([current().fileName, current().text]).toEqual(["mine.py", "import qcw_script\n"]));
  });

  it("adds input files with their sizes and base64 text, and removes one", async () => {
    const user = setup();
    await user.upload(screen.getByLabelText("Read input files"), [new File(["104.5\n"], "angles.csv"), new File(["1"], "one.txt")]);
    await waitFor(() => expect(current().inputs).toEqual([{ name: "angles.csv", bytes: 6, base64: "MTA0LjUK" },
      { name: "one.txt", bytes: 1, base64: "MQ==" }]));
    await user.click(screen.getByRole("button", { name: "Remove one.txt" }));
    expect(current().inputs.map((i) => i.name)).toEqual(["angles.csv"]);
  });

  it("records the device and the time limit in minutes", async () => {
    const user = setup();
    await user.click(screen.getByRole("radio", { name: "GPU" }));
    await user.type(screen.getByLabelText("Stop after (hours)"), "1.5");
    expect([current().device, current().timeLimitMinutes]).toEqual(["gpu", 90]);
  });
});

describe("the script editor", () => {
  it("reports its whole text through onChange after an edit, and calls onSave for Ctrl+S", async () => {
    const onChange = vi.fn();
    const onSave = vi.fn();
    render(<ScriptEditor value={"x = 1\n"} label="Script" onChange={onChange} onSave={onSave} />);
    const content = screen.getByRole("textbox", { name: "Script" });
    const view = EditorView.findFromDOM(content)!;
    view.dispatch({ changes: { from: view.state.doc.length, insert: "y = 2\n" }, userEvent: "input.type" });
    expect(onChange).toHaveBeenLastCalledWith("x = 1\ny = 2\n");
    content.focus();
    await userEvent.setup().keyboard("{Control>}s{/Control}");
    expect(onSave).toHaveBeenCalledTimes(1);
  });

  it("indents by four spaces with Tab", async () => {
    const onChange = vi.fn();
    render(<ScriptEditor value={""} label="Script" onChange={onChange} onSave={() => {}} />);
    screen.getByRole("textbox", { name: "Script" }).focus();
    await userEvent.setup().keyboard("{Tab}");
    expect(onChange).toHaveBeenLastCalledWith("    ");
  });
});
