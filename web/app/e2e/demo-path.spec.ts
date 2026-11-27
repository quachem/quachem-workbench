// The one browser path through the demonstration: create a project, submit a molecule to the
// stub target, watch the job finish, and open each result view. It runs against the mock API
// (npm run e2e:mock) and, unchanged, against a real service's stub target (npm run e2e:service,
// which sets QCW_SERVICE_URL), where the stub engine finishes the job in seconds.
import { expect, test, type Page } from "@playwright/test";
import { signInLink } from "./service";

/** Let the mock's scheduler run forward in 5-second steps, as if `seconds` had passed. */
async function fastForward(page: Page, seconds: number) {
  await page.evaluate((total) => {
    const mock = window.__qcwMock;
    if (!mock) return; // against the service, time passes by itself
    const real = Date.now;
    const start = real();
    try {
      for (let s = 5; s <= total; s += 5) {
        Date.now = () => start + s * 1000;
        mock.tick();
      }
    } finally {
      Date.now = real;
    }
  }, seconds);
}

test("create a project, submit a molecule, watch it finish and read its result", async ({ page }) => {
  // Against a service the browser signs in with the file `qcw open` writes; the mock needs none.
  await page.goto(process.env.QCW_SERVICE_URL ? signInLink("/#/projects") : "/?seed=empty#/projects");
  await page.getByLabel("Name").fill("Demo for the group meeting");
  await page.getByRole("button", { name: "Create the project" }).click();
  await expect(page.getByRole("heading", { name: "Demo for the group meeting" })).toBeVisible();

  await page.getByRole("link", { name: "New job in this project" }).click();
  await page.getByRole("textbox", { name: "Name", exact: true }).fill("water");
  await page.getByRole("textbox", { name: "SMILES" }).fill("O");
  await expect(page.getByRole("combobox", { name: "Target", exact: true })).toHaveValue("stub");
  await page.getByRole("button", { name: "Submit" }).click();
  await expect(page.getByRole("heading", { name: "water" })).toBeVisible();

  await fastForward(page, 120);
  await expect(page.getByTestId("state-badge").filter({ hasText: "Finished" })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("stub-notice")).toContainText("no calculation was run");
  await expect(page.getByText(/^Electronic energy/)).toBeVisible();
  await expect(page.getByText("Gibbs energy G")).toBeVisible();

  await page.getByRole("tab", { name: "Structure" }).click();
  await expect(page.getByRole("img", { name: /structure of water: 3 atoms/ })).toBeVisible();
  await page.getByRole("tab", { name: "IR spectrum" }).click();
  await expect(page.getByRole("img", { name: /Predicted IR spectrum of water/ })).toBeVisible();
  await page.getByRole("tab", { name: "Export" }).click();
  await expect(page.getByTestId("methods-paragraph")).toContainText("stand-in values from the workbench's stub engine");
  await expect(page.getByRole("heading", { name: "References" })).toHaveCount(0);
});
