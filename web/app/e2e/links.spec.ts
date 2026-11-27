// Inline links are marked by more than colour (WCAG 1.4.1): they are underlined. Links styled as
// navigation, chips or buttons stay plain. A link inside a marking takes the marking's own tone, so
// it stays on the text-on-fill pairs that tokens.test.ts checks. Against the mock, in the browser.
import { expect, test, type Locator } from "@playwright/test";

const decoration = (link: Locator) => link.evaluate((a) => getComputedStyle(a).textDecorationLine);

test("inline links are underlined, and navigation, chips and button links are not", async ({ page }) => {
  await page.goto("/#/sets/set-c2h4o");
  const inline = page.getByRole("table", { name: /Relative energies/ }).getByRole("link", { name: "acetaldehyde" });
  await inline.waitFor();
  expect(await decoration(inline)).toBe("underline");
  expect(await decoration(page.getByRole("navigation", { name: "Sections" }).getByRole("link", { name: "Jobs" }))).toBe("none");
  expect(await decoration(page.getByRole("link", { name: /go to jobs/ }))).toBe("none");
  expect(await decoration(page.getByTestId("connection-service"))).toBe("none");
  await page.goto("/#/jobs");
  const button = page.getByRole("main").getByRole("link", { name: "New job" });
  await button.waitFor();
  expect(await decoration(button)).toBe("none");
});

test("a link inside a marking takes the colour of the text around it, never the accent, and is underlined", async ({ page }) => {
  // currentColor: the marking's tone, or the foreground of a paragraph inside it; tokens.test.ts
  // checks both on every tone fill.
  await page.goto("/#/settings");
  const marking = page.getByTestId("bundled-component");
  await marking.waitFor();
  const accent = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--accent").trim());
  const links = marking.getByRole("link");
  expect(await links.count()).toBeGreaterThan(0);
  for (const link of await links.all()) {
    const style = await link.evaluate((a) => ({ color: getComputedStyle(a).color,
      around: getComputedStyle(a.parentElement!).color, line: getComputedStyle(a).textDecorationLine }));
    expect([style.color, style.line]).toEqual([style.around, "underline"]);
    const n = Number.parseInt(accent.slice(1), 16);
    expect(style.color).not.toBe(`rgb(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255})`);
  }
});
