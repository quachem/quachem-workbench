// Every control the keyboard reaches shows a 2 px solid outline in the focus colour (WCAG 2.4.7
// and 1.4.11), in the real browser: Tailwind's outline-none on a component must not cancel the
// outline its focus-visible style draws. Against the mock, served by the dev server.
import { expect, test, type Page } from "@playwright/test";

async function outlineOf(page: Page) {
  return page.evaluate(async () => {
    const a = document.activeElement as HTMLElement;
    // A button's colour transition also eases its outline colour in; read it once that has ended.
    await Promise.all(a.getAnimations().map((animation) => animation.finished));
    const cs = getComputedStyle(a);
    const focus = getComputedStyle(document.documentElement).getPropertyValue("--focus").trim();
    return { name: a.getAttribute("aria-label") ?? a.textContent?.trim().slice(0, 30) ?? a.tagName,
      style: cs.outlineStyle, width: cs.outlineWidth, focus: cs.outlineColor === hexToRgb(focus) };
    function hexToRgb(hex: string) {
      const n = Number.parseInt(hex.slice(1), 16);
      return `rgb(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255})`;
    }
  });
}

test("each kind of control shows a 2 px solid outline in the focus colour when the keyboard reaches it", async ({ page }) => {
  await page.goto("/#/submit");
  await page.getByRole("heading", { name: "New job", exact: true }).waitFor();
  await page.getByText("Scheduling", { exact: true }).click(); // the Start field is folded under Scheduling
  const controls = [
    page.getByRole("combobox", { name: "Project", exact: true }), // NativeSelect
    page.getByRole("textbox", { name: "Name", exact: true }), // Input
    page.getByRole("button", { name: "Draw it" }), // Button, outline variant
    page.getByRole("button", { name: "Submit" }), // Button, primary
    page.locator('input[type="datetime-local"]'), // the Start field: an Input whose segments take the focus
  ];
  for (const control of controls) {
    await control.focus();
    await page.keyboard.press("Shift+Tab");
    await page.keyboard.press("Tab"); // reached from the keyboard, so :focus-visible applies
    const o = await outlineOf(page);
    expect([o.name, o.style, o.width, o.focus]).toEqual([o.name, "solid", "2px", true]);
  }
  // Every stop inside the Start field: its six date and time segments and its calendar button.
  await page.locator('input[type="datetime-local"]').focus();
  for (let stop = 0; stop < 7; stop++) {
    const o = await outlineOf(page);
    expect([stop, o.style, o.width, o.focus]).toEqual([stop, "solid", "2px", true]);
    await page.keyboard.press("Tab");
  }
  // A link styled as a button (asChild), and a textarea.
  await page.goto("/#/jobs");
  await page.getByRole("link", { name: "New job" }).first().waitFor();
  await page.locator("#job-search").focus();
  await page.keyboard.press("Tab");
  expect(await outlineOf(page)).toMatchObject({ name: "New job", style: "solid", width: "2px", focus: true });
  await page.goto("/#/jobs/job-water");
  await page.getByRole("tab", { name: "IR spectrum" }).click();
  await page.getByLabel("Measured peaks").focus();
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Tab");
  expect(await outlineOf(page)).toMatchObject({ style: "solid", width: "2px", focus: true });
});
