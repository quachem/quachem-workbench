// One screenshot of each main screen per theme, and the job list with every accent.
import { test, type Page } from "@playwright/test";

const SCREENS: [string, string, (page: Page) => Promise<void>][] = [
  ["jobs", "#/jobs", async (p) => { await p.getByRole("treegrid", { name: "Jobs" }).waitFor(); }],
  ["job-summary", "#/jobs/job-water", async (p) => { await p.getByTestId("stub-notice").waitFor(); }],
  ["job-spectrum", "#/jobs/job-water", async (p) => { await p.getByRole("tab", { name: "IR spectrum" }).click(); }],
  // Acetaldehyde's C-H stretches lie 8 and 16 cm-1 apart: at the default 10 cm-1 line width they must read as separate bands.
  ["job-spectrum-close-bands", "#/jobs/job-acetaldehyde", async (p) => { await p.getByRole("tab", { name: "IR spectrum" }).click(); await p.locator(".spectrum input[type=number]").first().fill("2700"); await p.locator(".spectrum input[type=number]").nth(1).fill("2900"); }],
  // The crosshair at the strongest band after the keyboard reaches the chart, with two measured peaks.
  ["job-spectrum-hover", "#/jobs/job-water", async (p) => { await p.getByRole("tab", { name: "IR spectrum" }).click(); await p.getByLabel("Measured peaks").fill("1595 m H-O-H bend\n3657 s O-H"); await p.getByText("Saved with the job").waitFor(); await p.getByRole("group", { name: /IR spectrum chart/ }).focus(); await p.locator(".spectrum-tooltip").waitFor(); }],
  ["job-structure", "#/jobs/job-water", async (p) => { await p.getByRole("tab", { name: "Structure" }).click(); await p.getByRole("button", { name: "Reset view" }).waitFor(); }],
  ["job-running", "#/jobs/job-running", async (p) => { await p.getByRole("heading").first().waitFor(); }],
  ["new-job", "#/submit", async (p) => { await p.getByRole("button", { name: "Submit" }).waitFor(); }],
  ["projects", "#/projects", async (p) => { await p.getByRole("table", { name: "Projects" }).waitFor(); }],
  ["project", "#/projects/prj-thesis", async (p) => { await p.getByRole("heading", { name: "Thesis chapter 3" }).waitFor(); }],
  ["job-set", "#/sets/set-c2h4o", async (p) => { await p.getByRole("region", { name: "Side by side" }).waitFor(); }],
  ["approvals", "#/approvals", async (p) => { await p.getByRole("heading", { name: /Approvals|waiting/i }).first().waitFor(); }],
  ["targets", "#/targets", async (p) => { await p.getByRole("heading").first().waitFor(); }],
  ["settings", "#/settings", async (p) => { await p.getByRole("heading", { name: "Appearance" }).waitFor(); }],
];

/** The page scrolls inside <main>, not the window, so a full-page shot first grows the window to
 *  the height of main's content; the next screen starts again at 900 px. */
async function fitContent(page: Page) {
  await page.waitForLoadState("networkidle");
  const measure = () => page.evaluate(() => {
    const main = document.querySelector("main")!;
    return Math.ceil(main.getBoundingClientRect().top + main.scrollHeight);
  });
  // Parts of a screen render after their data arrives, so wait until the height holds steady.
  let height = await measure();
  for (let i = 0; i < 20; i++) {
    await page.waitForTimeout(250);
    const next = await measure();
    if (next === height) break;
    height = next;
  }
  await page.setViewportSize({ width: 1440, height: Math.max(900, height) });
}

async function setAppearance(page: Page, theme: string, accent: string) {
  await page.context().addCookies([{ name: "qcw_appearance", value: `${theme}.${accent}`, url: "http://127.0.0.1:5175" }]);
}

for (const theme of ["light", "dark"]) {
  test(`every main screen in the ${theme} theme`, async ({ page }) => {
    await setAppearance(page, theme, "teal");
    for (const [name, hash, ready] of SCREENS) {
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.goto(`/${hash}`);
      await ready(page);
      await fitContent(page);
      await page.screenshot({ path: `screenshots/${theme}-teal/${name}.png`, fullPage: true });
    }
  });
}

test("the job list with each accent in both themes", async ({ page }) => {
  for (const theme of ["light", "dark"]) {
    for (const accent of ["teal", "blue", "violet", "graphite"]) {
      await setAppearance(page, theme, accent);
      await page.goto("/#/jobs");
      // Going to the same address again only changes the hash, so the page reloads to run the
      // start-up script with the new cookie.
      await page.reload();
      await page.getByRole("treegrid", { name: "Jobs" }).waitFor();
      await page.getByRole("treegrid", { name: "Jobs" }).getByRole("row").nth(1).focus(); // shows the selected row
      await page.screenshot({ path: `screenshots/${theme}-${accent}/jobs-selected.png` });
    }
  }
});

/** The targets screen while a Slurm target is added and while the university cluster's CILogon sign-in runs: the
 *  device-code prompt, the wait for login pod capacity, and the no-capacity error. */
for (const theme of ["light", "dark"]) {
  test(`a Slurm target's sign-in states in the ${theme} theme`, async ({ page }) => {
    await setAppearance(page, theme, "teal");
    const shot = async (name: string) => {
      await fitContent(page);
      await page.screenshot({ path: `screenshots/${theme}-teal/${name}.png`, fullPage: true });
      await page.setViewportSize({ width: 1440, height: 900 });
    };
    await page.goto("/#/targets");
    await page.getByRole("button", { name: "Add a target" }).click();
    const address = page.getByRole("form", { name: "Set up a cluster from its address" });
    await address.getByRole("textbox", { name: "Name", exact: true }).fill("node3");
    await address.getByRole("textbox", { name: "Address", exact: true }).fill("node3.example.org");
    await address.getByRole("textbox", { name: "Your user name there", exact: true }).fill("alex");
    await shot("targets-cluster-address");
    await address.getByRole("button", { name: "Connect and look" }).click();
    const setup = page.getByRole("region", { name: "Set up node3" });
    await setup.getByRole("button", { name: "Stop setting up this cluster" }).waitFor();
    await page.evaluate(async () => {
      const mock = window.__qcwMock!;
      for (const answer of [{ accept_host_key: true }, { responses: ["demo"] }, { responses: ["1"] }]) {
        await mock.answerPrompt((await mock.authPrompts()).find((p) => p.target === "node3")!.prompt_id, answer);
      }
    });
    await setup.getByRole("combobox", { name: "Account to charge" }).click();
    await page.getByRole("option", { name: "def-lee" }).click();
    await setup.getByRole("button", { name: "Show the test job" }).click();
    await setup.getByRole("button", { name: "Submit the test job" }).waitFor();
    await shot("targets-cluster-setup");
    await setup.getByRole("button", { name: "Stop setting up this cluster" }).click();

    await page.getByRole("button", { name: "Add a target" }).click();
    await page.getByRole("radio", { name: /enter the settings myself/ }).check();
    const form = page.getByRole("form", { name: "Add a remote target" });
    await form.getByRole("textbox", { name: "Name", exact: true }).fill("node2");
    await form.getByRole("textbox", { name: "Host", exact: true }).fill("node2.example.org");
    await form.getByRole("textbox", { name: "Your user name there", exact: true }).fill("clg_demo");
    await form.getByRole("textbox", { name: "The workbench's folder there", exact: true }).fill("/home/clg_demo/scratch/qcw");
    await form.getByRole("textbox", { name: "Partition (optional)", exact: true }).fill("compute");
    await form.getByRole("textbox", { name: "Modules to load (optional)", exact: true }).fill("apptainer/1.4.5");
    await form.getByRole("radio", { name: /Pyxis and enroot/ }).waitFor();
    await shot("targets-adding-slurm");

    await page.evaluate(() => window.__qcwMock!.demoLoginFlow("hpc", "cilogon", "waiting"));
    const hpc = page.getByRole("region", { name: "Connection" });
    await hpc.getByRole("button", { name: "Connect", exact: true }).click();
    const prompts = page.getByRole("dialog", { name: "Login needed" });
    await prompts.getByRole("button", { name: "Trust this key" }).click();
    await prompts.getByRole("link", { name: "Open the sign-in page" }).waitFor();
    await shot("targets-device-code");

    await prompts.getByRole("button", { name: "I have signed in" }).click();
    await hpc.getByRole("button", { name: "Stop waiting" }).waitFor();
    await shot("targets-capacity-wait");

    await page.evaluate(() => window.__qcwMock!.demoPodCapacity("hpc", "none"));
    await hpc.getByRole("button", { name: "Connect again" }).waitFor();
    await shot("targets-no-capacity");
  });
}
