// The 3D editor inside the served interface, against a real service: New job opens the structure in
// the field in the editor page's frame, the service applies a typed command, and the edited
// structure comes back to the form with its command log. Run with `npm run e2e:service` after
// `npm run build` in web/; the global setup and teardown in service.ts start the service and remove
// it and its folders, even after a failed run.
import { expect, test } from "@playwright/test";
import { signInLink } from "./service";

test("edit water in the 3D editor from New job and use it, with the command counted", async ({ page }) => {
  await page.goto(signInLink("/#/submit"));
  await expect(page.getByRole("heading", { name: "New job" })).toBeVisible();
  await page.getByRole("textbox", { name: "SMILES" }).fill("O");
  await page.getByRole("button", { name: "Open in the 3D editor" }).click();
  const editor = page.frameLocator("iframe[title='3D editor']");
  await expect(editor.getByTestId("status")).toContainText("3 atoms", { timeout: 60_000 });
  const line = editor.getByTestId("command-input");
  await line.fill("distance 1, 2, 1.0");
  await line.press("Enter");
  await expect(editor.getByTestId("output")).toContainText("distance 1-2 set to 1.0000 Å");
  await editor.getByRole("button", { name: "Use this structure" }).click();
  await expect(page.getByRole("dialog", { name: "Edit in 3D" })).toHaveCount(0);
  const xyz = page.getByRole("textbox", { name: "XYZ structure" });
  await expect(xyz).toHaveValue(/^3\r?\n/);
  expect(((await xyz.inputValue()).match(/^ *(O|H) /gm) ?? []).length).toBe(3);
  await expect(page.getByText("Edited in the 3D editor (1 command).")).toBeVisible();
});
