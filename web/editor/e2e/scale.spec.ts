// The editor on large structures (plan Tasks 1, 14 and 36): time from opening a structure to its
// first drawing, the frame time while the view turns, and the round trip of one move, at 300,
// 2,000, 5,000 and 20,000 atoms. The numbers go to the test's output and to
// docs/evidence/2026-12-editor-scale.md, with the machine's GPU and browser. Run it on the
// machine being measured with `npm run e2e -- scale.spec.ts`.
import { expect, test, type Page } from "@playwright/test";
import { signInCode, signInUrl } from "./service";

/** A chain of carbons with two hydrogens each on a 1.5 Å grid, folded into a cube, as a molecule
 *  record: bonds are left to the service's perception. */
function record(atoms: number): string {
  const side = Math.ceil(Math.cbrt(atoms));
  const elements: string[] = [];
  const coordinates: [number, number, number][] = [];
  for (let i = 0; i < atoms; i++) {
    const x = i % side;
    const y = Math.floor(i / side) % side;
    const z = Math.floor(i / (side * side));
    elements.push(i % 3 === 0 ? "C" : "H");
    coordinates.push([x * 1.5, y * 1.5, z * 1.5]);
  }
  return JSON.stringify({ name: `grid ${atoms}`, elements, coordinates_angstrom: coordinates, charge: 0, bonds: [] });
}

async function frameTime(page: Page, frames: number): Promise<number> {
  return page.evaluate(async (n) => {
    const times: number[] = [];
    let last = performance.now();
    for (let i = 0; i < n; i++) {
      await new Promise((resolve) => requestAnimationFrame(resolve));
      const now = performance.now();
      times.push(now - last);
      last = now;
    }
    times.sort((a, b) => a - b);
    return times[Math.floor(times.length / 2)]!;
  }, frames);
}

for (const atoms of [300, 2000, 5000, 20000]) {
  test(`measures the editor at ${atoms} atoms`, async ({ page }) => {
    await page.goto(signInUrl(signInCode(process.env.QCW_E2E_HOME!)));
    await expect(page.getByTestId("status")).toContainText("9 atoms");
    const started = Date.now();
    await page.getByTestId("open-file").setInputFiles({ name: `grid-${atoms}.json`, mimeType: "application/json", buffer: Buffer.from(record(atoms)) });
    await expect(page.getByTestId("status")).toContainText(`${atoms} atoms`, { timeout: 120_000 });
    const openMs = Date.now() - started;
    const input = page.getByTestId("command-input");
    let turning = 0;
    const turns = (async () => {
      for (let i = 0; i < 60; i++) {
        await input.fill("turn y, 6");
        await input.press("Enter");
        turning++;
      }
    })();
    const frameMs = await frameTime(page, 60);
    await turns;
    await input.fill("move index 1, 0.1 0 0");
    await input.press("Enter");
    await expect(page.getByTestId("output")).toContainText("moved 1 atom");
    const moveMs = await page.evaluate(() => {
      const timings = (window as unknown as { qcwEditorClient: { timings: { route: string; ms: number }[] } }).qcwEditorClient.timings;
      return timings.filter((t) => t.route === "/input").at(-1)?.ms ?? -1;
    });
    console.log(JSON.stringify({ atoms, openMs, medianFrameMs: frameMs, moveRoundTripMs: moveMs, turns: turning }));
  });
}
