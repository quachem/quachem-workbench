// The app shell at a phone's width (390 x 844), against the mock served by the dev server: the
// section list opens from the Sections button, and no screen scrolls sideways except inside a
// table's or a chart's own scroll container.
import { expect, test, type Page } from "@playwright/test";

test.use({ viewport: { width: 390, height: 844 } });

const SCREENS: [string, string, (page: Page) => Promise<void>][] = [
  ["the jobs list", "#/jobs", async (p) => { await p.getByRole("treegrid", { name: "Jobs" }).waitFor(); }],
  ["a job's Summary", "#/jobs/job-water", async (p) => { await p.getByRole("tab", { name: "Summary" }).waitFor(); }],
  ["a job's IR spectrum", "#/jobs/job-water", async (p) => { await p.getByRole("tab", { name: "IR spectrum" }).click(); }],
  ["a job's UV-Vis spectrum", "#/jobs/job-acetophenone-uvvis", async (p) => { await p.getByRole("tab", { name: "UV-Vis spectrum" }).click(); }],
  ["New job", "#/submit", async (p) => { await p.getByRole("button", { name: "Submit" }).waitFor(); }],
  ["Targets", "#/targets", async (p) => { await p.getByRole("heading").first().waitFor(); }],
  ["Projects", "#/projects", async (p) => { await p.getByRole("table", { name: "Projects" }).waitFor(); }],
  ["a project", "#/projects/prj-thesis", async (p) => { await p.getByRole("heading", { name: "Thesis chapter 3" }).waitFor(); }],
  ["a job set", "#/sets/set-c2h4o", async (p) => { await p.getByRole("region", { name: "Side by side" }).waitFor(); }],
  ["a job's Structure", "#/jobs/job-water", async (p) => { await p.getByRole("tab", { name: "Structure" }).click(); }],
  ["Approvals", "#/approvals", async (p) => { await p.getByRole("heading").first().waitFor(); }],
  ["Settings", "#/settings", async (p) => { await p.getByRole("heading", { name: "Appearance" }).waitFor(); }],
];

/** How far the page and <main> reach past their own width. A table's or a chart's own scroll
 *  container keeps its overflow inside it, so it adds nothing here. */
function sideways(page: Page) {
  return page.evaluate(() => {
    const main = document.querySelector("main")!;
    return { page: document.documentElement.scrollWidth, main: main.scrollWidth - main.clientWidth };
  });
}

for (const [name, hash, ready] of SCREENS) {
  test(`${name} does not scroll sideways at 390 px`, async ({ page }) => {
    await page.goto(`/${hash}`);
    await ready(page);
    await page.waitForLoadState("networkidle");
    expect(await sideways(page)).toEqual({ page: 390, main: 0 });
  });
}

for (const [name, hash, tab] of [["IR", "job-water", "IR spectrum"], ["UV-Vis", "job-acetophenone-uvvis", "UV-Vis spectrum"]]) {
  test(`the ${name} chart is at least 300 px wide at 390 px`, async ({ page }) => {
    await page.goto(`/#/jobs/${hash}`);
    await page.getByRole("tab", { name: tab }).click();
    const chart = page.getByRole("img", { name: new RegExp(`${tab} of`) }).first();
    expect((await chart.boundingBox())!.width).toBeGreaterThanOrEqual(300);
  });
}

test("the Sections button opens the section list, and Escape closes it and returns the focus", async ({ page }) => {
  await page.goto("/#/jobs");
  const button = page.getByRole("button", { name: "Sections" });
  await button.click();
  const dialog = page.getByRole("dialog", { name: "Sections" });
  await expect(dialog.getByRole("link", { name: "Settings" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await expect(button).toBeFocused();
});

test("the section list returns beside the content at 768 px", async ({ page }) => {
  await page.setViewportSize({ width: 768, height: 844 });
  await page.goto("/#/jobs");
  await expect(page.getByRole("navigation", { name: "Sections" }).getByRole("link", { name: "Projects" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Sections" })).toHaveCount(0);
});
