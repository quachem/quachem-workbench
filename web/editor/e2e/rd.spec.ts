// The editor's research workflows end to end (plan Task 36): a protein is protonated, its
// quantum region cut and an active-site model made; a crystal is shown with its images, built
// into a supercell and saved as POSCAR. The fixtures are the hand-written files in
// tests/fixtures/structures.
import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { signInCode, signInUrl } from "./service";

const FIXTURES = new URL("../../../tests/fixtures/structures/", import.meta.url);

async function command(page: Page, line: string) {
  const input = page.getByTestId("command-input");
  await input.fill(line);
  await input.press("Enter");
}

async function openFixture(page: Page, name: string) {
  await page.getByTestId("open-file").setInputFiles({ name, mimeType: "text/plain", buffer: readFileSync(new URL(name, FIXTURES)) });
}

test("a peptide is protonated, its quantum region cut and an active-site model made", async ({ page }) => {
  await page.goto(signInUrl(signInCode(process.env.QCW_E2E_HOME!)));
  await expect(page.getByTestId("status")).toContainText("9 atoms");
  await openFixture(page, "hdk.pdb");
  await expect(page.getByTestId("structure-panel")).toContainText("Chain A");
  await command(page, "protonate");
  await expect(page.getByTestId("output")).toContainText("protonated at pH 7: 69 atoms, charge 0");
  await expect(page.getByTestId("titratable")).toContainText("HID A2");
  await command(page, "qmregion resn LYS and not name N+H+C+O+CA+HA");
  await expect(page.getByTestId("output")).toContainText("quantum region:");
  await command(page, "cluster");
  await expect(page.getByTestId("status")).toContainText("structure 2 of 2");
});

test("a crystal is shown with its images, built into a supercell and saved as POSCAR", async ({ page }) => {
  await page.goto(signInUrl(signInCode(process.env.QCW_E2E_HOME!)));
  await expect(page.getByTestId("status")).toContainText("9 atoms");
  await openFixture(page, "nacl.cif");
  await expect(page.getByTestId("cell-parameters")).toContainText("a 5.6400");
  await command(page, "images 1 1 1");
  await command(page, "supercell 2 2 2");
  await expect(page.getByTestId("status")).toContainText("64 atoms");
  const download = page.waitForEvent("download");
  await page.getByTestId("save-as").selectOption("poscar");
  expect((await download).suggestedFilename()).toMatch(/\.vasp$/);
});
