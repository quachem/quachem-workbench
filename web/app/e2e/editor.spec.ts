// The 3D editor inside the served interface, against a real service: New job opens the structure in
// the field in the editor page's frame, the service applies a typed command, and the edited
// structure comes back to the form with its command log; the job runs on the stub target and its
// Provenance tab shows the edits. Opening and closing the editor many times in a row stays within
// the service's 32 open sessions, because the dialog closes each one. Run with
// `npm run e2e:service` after `npm run build` in web/; the global setup and teardown in service.ts
// start the service and remove it and its folders, even after a failed run.
import { expect, test } from "@playwright/test";
import { signInLink } from "./service";

test("edit water in the 3D editor from New job, use it, and run it with its edits in the provenance", async ({ page }) => {
  await page.goto(signInLink("/#/projects"));
  await page.getByLabel("Name").fill("Edited structures");
  await page.getByRole("button", { name: "Create the project" }).click();
  await expect(page.getByRole("heading", { name: "Edited structures" })).toBeVisible();
  await page.getByRole("link", { name: "New job in this project" }).click();
  await expect(page.getByRole("heading", { name: "New job", exact: true })).toBeVisible();
  await page.getByRole("textbox", { name: "Name", exact: true }).fill("edited water");
  await page.getByRole("textbox", { name: "SMILES" }).fill("O");
  await page.getByRole("button", { name: "Open in the 3D editor" }).click();
  const editor = page.frameLocator("iframe[title='3D editor']");
  await expect(editor.getByTestId("status")).toContainText("3 atoms", { timeout: 60_000 });
  const line = editor.getByTestId("command-input");
  await line.fill("distance 1, 2, 1.0");
  await line.press("Enter");
  await expect(editor.getByTestId("output")).toContainText("distance 1-2 set to 1.0000 Å");
  await page.getByRole("dialog", { name: "Edit in 3D" }).getByRole("button", { name: "Use this structure" }).click();
  await expect(page.getByRole("dialog", { name: "Edit in 3D" })).toHaveCount(0);
  const xyz = page.getByRole("textbox", { name: "XYZ structure" });
  await expect(xyz).toHaveValue(/^3\r?\n/);
  expect(((await xyz.inputValue()).match(/^ *(O|H) /gm) ?? []).length).toBe(3);
  await expect(page.getByText("Edited in the 3D editor (1 command).")).toBeVisible();

  await expect(page.getByRole("combobox", { name: "Target", exact: true })).toContainText("stub");
  await page.getByRole("button", { name: "Submit" }).click();
  await expect(page.getByRole("heading", { name: "edited water" })).toBeVisible();
  await expect(page.getByTestId("state-badge").filter({ hasText: "Finished" })).toBeVisible({ timeout: 60_000 });
  await page.getByRole("tab", { name: "Provenance" }).click();
  await expect(page.getByRole("heading", { name: "Edited in the 3D editor" })).toBeVisible();
  await expect(page.getByTestId("edit-log")).toContainText("distance 1, 2, 1.0");
  await expect(page.getByTestId("edit-start")).toContainText('"elements": ["O","H","H"]');
  await expect(page.getByText(/qcw edit run start\.json --replay edits\.log/)).toBeVisible();
});

test("mark a reaction coordinate in the 3D editor and scan it from New job", async ({ page }) => {
  await page.goto(signInLink("/#/submit"));
  await page.getByRole("textbox", { name: "SMILES" }).fill("C#N");
  // The scan's fields are open with their starting values before the editor hands over a coordinate.
  await page.getByText("Relaxed scan", { exact: true }).click();
  await page.getByRole("button", { name: "Open in the 3D editor" }).click();
  const editor = page.frameLocator("iframe[title='3D editor']");
  await expect(editor.getByTestId("status")).toContainText("3 atoms", { timeout: 60_000 });
  const dialog = page.getByRole("dialog", { name: "Edit in 3D" });
  await expect(dialog.getByRole("button", { name: "Scan this coordinate" })).toBeDisabled();
  const line = editor.getByTestId("command-input");
  await line.fill("distance 1, 3, 1.1");
  await line.press("Enter");
  await line.fill("rc 1, 3");
  await line.press("Enter");
  await expect(editor.getByTestId("output")).toContainText("reaction coordinate: distance 1-3, 1.1000 Å");
  await expect(dialog.getByText("Marked reaction coordinate: distance 1-3, 1.100 Å.")).toBeVisible();
  await dialog.getByRole("button", { name: "Scan this coordinate" }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole("textbox", { name: "Atoms of scan coordinate 1" })).toHaveValue("1 3");
  await expect(page.getByRole("spinbutton", { name: "Start of scan coordinate 1" })).toHaveValue("1.1");
  await expect(page.getByRole("spinbutton", { name: "End of scan coordinate 1" })).toHaveValue("2.1");
});

test("open and close the 3D editor 33 times in a row without a 503 from the service", async ({ page }) => {
  test.setTimeout(600_000);
  const refused: string[] = [];
  let closed = 0;
  page.on("response", (response) => {
    if (response.status() === 503) refused.push(response.url());
    if (response.request().method() === "DELETE" && response.url().includes("/api/v1/editor/sessions/")) closed += 1;
  });
  await page.goto(signInLink("/#/submit"));
  await page.getByRole("textbox", { name: "SMILES" }).fill("O");
  const editor = page.frameLocator("iframe[title='3D editor']");
  for (let n = 1; n <= 33; n += 1) {
    await page.getByRole("button", { name: "Open in the 3D editor" }).click();
    await expect(editor.getByTestId("status"), `opening ${n}`).toContainText("3 atoms", { timeout: 60_000 });
    await page.getByRole("dialog", { name: "Edit in 3D" }).getByRole("button", { name: "Cancel" }).click();
    await expect(page.getByRole("dialog", { name: "Edit in 3D" })).toHaveCount(0);
  }
  expect(refused).toEqual([]);
  await expect.poll(() => closed).toBeGreaterThanOrEqual(33);
});

test("open a CIF file in the 3D editor, fix an atom, and hand the crystal to the form for crystals", async ({ page }) => {
  const cif = ["data_silicon", "_cell_length_a 5.431", "_cell_length_b 5.431", "_cell_length_c 5.431", "_cell_angle_alpha 90", "_cell_angle_beta 90",
    "_cell_angle_gamma 90", "_symmetry_space_group_name_H-M 'F d -3 m :1'", "loop_", "_atom_site_label", "_atom_site_type_symbol", "_atom_site_fract_x",
    "_atom_site_fract_y", "_atom_site_fract_z", "Si1 Si 0 0 0", ""].join("\n");
  await page.goto(signInLink("/#/submit"));
  await page.getByLabel(/Read a structure file/).setInputFiles({ name: "silicon.cif", mimeType: "text/plain", buffer: Buffer.from(cif) });
  const editor = page.frameLocator("iframe[title='3D editor']");
  await expect(editor.getByTestId("status")).toContainText("8 atoms", { timeout: 60_000 });
  const line = editor.getByTestId("command-input");
  for (const command of ["primitive", "group fixed, 1"]) {
    await line.fill(command);
    await line.press("Enter");
  }
  await expect(editor.getByTestId("status")).toContainText("2 atoms");
  await page.getByRole("dialog", { name: "Edit in 3D" }).getByRole("button", { name: "Use this structure" }).click();
  await expect(page.getByRole("heading", { name: "Crystals and slabs" })).toBeVisible();
  // The service read the structure: the k-mesh is its own.
  await expect(page.getByTestId("kmesh")).toHaveText("k-mesh: 7 × 7 × 7");
  await page.getByText("Relax the atoms", { exact: true }).click();
  await expect(page.getByRole("textbox", { name: "Fixed atoms" })).toHaveValue("1");
  await expect(page.getByTestId("periodic-job")).toContainText("Crystal of 2 atoms (Si2), 1 fixed");
});
