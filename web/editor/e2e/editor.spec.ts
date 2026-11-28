// The editor's one browser test: a keyboard-only session in the demo against the real service,
// which opens on ethanol (9 atoms). No step uses the mouse. The language itself is tested in
// Python (tests/unit/editor); this test checks that the browser's keyboard routes reach it and
// that a committed edit's round trip stays short.
import { expect, test, type Page } from "@playwright/test";
import { signInCode, signInUrl } from "./service";

async function command(page: Page, line: string) {
  const input = page.getByTestId("command-input");
  await input.focus();
  await input.fill(line);
  await input.press("Enter");
}

// Hexadecane in its all-trans form: 16 carbons and 34 hydrogens, the spec's molecule size.
function hexadecane(): string {
  const half = Math.acos(-1 / 3) / 2;
  const dx = 1.54 * Math.sin(half);
  const dy = 1.54 * Math.cos(half);
  const rows: string[] = [];
  const carbons = Array.from({ length: 16 }, (_, i): [number, number, number] => [i * dx, i % 2 ? dy / 2 : -dy / 2, 0]);
  carbons.forEach(([x, y]) => rows.push(`C ${x.toFixed(4)} ${y.toFixed(4)} 0.0000`));
  carbons.forEach(([x, y], i) => {
    const out = i % 2 ? 1 : -1;
    for (const z of [0.89, -0.89]) rows.push(`H ${x.toFixed(4)} ${(y + out * 0.63).toFixed(4)} ${z.toFixed(4)}`);
    if (i === 0 || i === 15) rows.push(`H ${(x + (i === 0 ? -1.09 : 1.09)).toFixed(4)} ${y.toFixed(4)} 0.0000`);
  });
  return `${rows.length}\nhexadecane\n${rows.join("\n")}\n`;
}

test("the editor can be used from the keyboard alone, and the median committed edit on a 50-atom molecule round-trips in under 50 ms", async ({ page }) => {
  await page.goto(signInUrl(signInCode(process.env.QCW_E2E_HOME!)));
  const status = page.getByTestId("status");
  const output = page.getByTestId("output");
  const prompt = page.getByTestId("prompt");
  await expect(status).toContainText("9 atoms");

  // A typed selection selects atoms.
  await command(page, "select elem O");
  await expect(status).toContainText("1 selected");

  // A command without arguments prompts for each one; atoms are picked from the keyboard in the
  // 3D view; typing in the view goes to the command line.
  await command(page, "distance");
  await expect(prompt).toHaveText("distance: pick the first atom or type its index:");
  const viewer = page.getByTestId("viewer");
  await viewer.focus();
  await viewer.press("]");
  await expect(page.getByTestId("focused-atom")).toHaveText("atom 1: C");
  await viewer.press("Enter");
  await viewer.press("]");
  await viewer.press("Enter");
  await expect(prompt).toHaveText("distance: type a length in Å, or press Enter to measure:");
  await viewer.press("1");
  await page.keyboard.type(".6");
  await page.keyboard.press("Enter");
  await expect(output).toContainText("distance 1-2 set to 1.6000 Å");

  // Ctrl+Z undoes and Ctrl+Y redoes when the command line is empty; the log records each line
  // with how it was made and the route of the browser session.
  await page.getByTestId("command-input").press("Control+z");
  await expect(output).toContainText("> undo");
  await page.getByTestId("command-input").press("Control+y");
  await expect(page.getByTestId("log")).toContainText("distance 1, 2, 1.6  # typed interface");
  await expect(page.getByTestId("log")).toContainText("undo  # hotkey interface");

  // Escape cancels a command.
  await command(page, "angle");
  await page.getByTestId("command-input").press("Escape");
  await expect(prompt).toHaveText("Command:");
  await expect(output).toContainText("angle cancelled");

  // The Draw tool takes element and bond-order keys and says so; Escape leaves it.
  await command(page, "tool draw");
  await expect(page.getByTestId("mode")).toHaveText("Draw: keys set the element (C) and bond order (1)");
  await viewer.focus();
  await viewer.press("N");
  await viewer.press("2");
  await expect(page.getByTestId("mode")).toHaveText("Draw: keys set the element (N) and bond order (2)");
  await viewer.press("Escape");
  await expect(page.getByTestId("mode")).toHaveText("Keys type commands");

  // A rebound hotkey runs its command, ? lists the hotkeys, and Escape closes the list.
  await command(page, "bind ctrl+k, select elem C");
  await expect(output).toContainText("ctrl+k runs select elem C");
  await page.getByTestId("command-input").press("Control+k");
  await expect(status).toContainText("2 selected");
  await viewer.focus();
  await viewer.press("?");
  await expect(page.getByTestId("keys")).toContainText("ctrl+k");
  await viewer.press("Escape");
  await expect(page.getByTestId("keys")).toHaveCount(0);

  // Delete deletes the selection.
  await page.getByTestId("command-input").press("Delete");
  await expect(status).toContainText("7 atoms");

  // On hexadecane (50 atoms), twenty committed edits from a hotkey: the median round trip of
  // the edits alone stays under 50 ms.
  await page.getByTestId("open-file").setInputFiles({ name: "hexadecane.xyz", mimeType: "text/plain", buffer: Buffer.from(hexadecane()) });
  await expect(status).toContainText("50 atoms");
  await command(page, "bind f2, move 1, 0.001 0 0");
  await expect(output).toContainText("f2 runs move 1, 0.001 0 0");
  await page.evaluate(() => {
    (window as unknown as { qcwEditorClient: { timings: unknown[] } }).qcwEditorClient.timings.length = 0;
  });
  for (let i = 0; i < 20; i++) await page.getByTestId("command-input").press("F2");
  const edits = () => page.evaluate(() =>
    (window as unknown as { qcwEditorClient: { timings: { route: string; kind?: string | null; ms: number }[] } })
      .qcwEditorClient.timings.filter((t) => t.route === "/commands" && t.kind === "edit").map((t) => t.ms));
  await expect.poll(async () => (await edits()).length).toBe(20);
  await expect(page.getByTestId("log")).toContainText("move 1, 0.001 0 0  # hotkey interface");
  const timings = await edits();
  const median = [...timings].sort((a, b) => a - b)[Math.floor(timings.length / 2)] ?? Number.NaN;
  test.info().annotations.push({ type: "median committed edit", description: `${median.toFixed(1)} ms over ${timings.length} edits of a 50-atom molecule` });
  expect(median).toBeLessThan(50);
});
