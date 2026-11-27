// The interface page loads its own typefaces under the service's page policy (font-src 'self').
// A browser fetches a face only when text needs it, so the test asks for each of the three faces
// (Inter, JetBrains Mono at 400 and at 500) and then checks that each one loaded.
import { expect, test } from "@playwright/test";
import { signInLink } from "./service";

test("the interface page loads Inter and JetBrains Mono from the service with no policy violation", async ({ page }) => {
  const violations: string[] = [];
  const fonts: string[] = [];
  page.on("console", (m) => { if (/Content.Security.Policy/i.test(m.text())) violations.push(m.text()); });
  page.on("response", (r) => { if (r.url().endsWith(".woff2")) fonts.push(`${r.status()} ${r.headers()["content-type"]}`); });
  await page.goto(signInLink("/#/jobs"));
  await page.getByRole("heading", { name: "Jobs" }).waitFor();
  const faces = ['13px "Inter"', '400 12px "JetBrains Mono"', '500 12px "JetBrains Mono"'];
  const loaded = await page.evaluate(async (wanted) => {
    for (const face of wanted) await document.fonts.load(face);
    await document.fonts.ready;
    return wanted.map((face) => document.fonts.check(face));
  }, faces);
  expect(loaded).toEqual([true, true, true]);
  expect(fonts).toEqual(["200 font/woff2", "200 font/woff2", "200 font/woff2"]);
  expect(violations).toEqual([]);
});

test("a font from any other origin is refused by the interface page's policy", async ({ page }) => {
  await page.goto(signInLink("/#/jobs"));
  await page.getByRole("heading", { name: "Jobs" }).waitFor();
  // The refusal is the policy's, not the network's: the browser reports which directive refused it.
  const outcome = await page.evaluate(async () => {
    const refused = new Promise<string>((resolve) => document.addEventListener("securitypolicyviolation",
      (e) => resolve(`${e.effectiveDirective} ${e.blockedURI}`), { once: true }));
    const face = new FontFace("Elsewhere", "url(https://fonts.example.org/elsewhere.woff2)");
    const status = await face.load().then(() => "loaded", () => face.status);
    return [status, await refused];
  });
  expect(outcome).toEqual(["error", "font-src https://fonts.example.org/elsewhere.woff2"]);
});

test("the sketcher page fetches no font file and not the interface's Tailwind stylesheet", async ({ page }) => {
  const fetchedBySketcher: string[] = [];
  page.on("response", (r) => {
    if (r.frame().url().endsWith("/sketcher.html")) fetchedBySketcher.push(new URL(r.url()).pathname);
  });
  await page.goto(signInLink("/#/submit"));
  await page.getByRole("button", { name: "Draw it" }).click();
  await expect(page.getByRole("button", { name: "Use this structure" })).toBeEnabled({ timeout: 90_000 });
  expect(fetchedBySketcher.length).toBeGreaterThan(0);
  expect(fetchedBySketcher.filter((path) => /\.woff2?$|\/main-[^/]*\.css$/.test(path))).toEqual([]);
});
