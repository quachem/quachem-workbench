// The 2D sketcher against a real service: the built interface and the sketcher page are served by
// `qcw service start --demo` on a temporary data folder, the browser signs in with the file that
// `qcw open` writes, and the drawing is prepared by the service's RDKit. Run with
// `npm run e2e:service` after `npm run build` in web/; the global setup and teardown in
// service.ts start the service and remove it and its folders, even after a failed run.
import { expect, test, type Frame, type Page } from "@playwright/test";
import { serviceUrl, signInLink } from "./service";

async function openSketcher(page: Page): Promise<Frame> {
  await page.goto(signInLink("/#/submit"));
  await expect(page.getByRole("heading", { name: "New job", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Draw it" }).click();
  const use = page.getByRole("button", { name: "Use this structure" });
  await expect(use).toBeEnabled({ timeout: 90_000 }); // the sketcher page is a large file
  const frame = page.frames().find((f) => f.url().endsWith("/sketcher.html"));
  if (!frame) throw new Error("the sketcher frame is not open");
  return frame;
}

/**
 * Draw ethanol with the Single Bond tool and the O atom tool, as a researcher would. At 100% zoom
 * a bond is 40 px wide and 23 px high, and the chain zigzags: the three carbons of a click, a click
 * on the second atom and the zigzag are at (0, 0), (40, -23) and (80, 0) from the first click
 * (measured from the MOL block Ketcher returned for the same clicks).
 */
async function drawEthanol(page: Page, frame: Frame): Promise<void> {
  const box = (await page.locator("iframe[title='2D sketcher']").boundingBox())!;
  const x0 = box.x + box.width / 2;
  const y0 = box.y + box.height / 2;
  await frame.getByRole("button", { name: "Single Bond (1)", exact: true }).click();
  await page.mouse.click(x0, y0); // two carbons
  await page.mouse.click(x0 + 40, y0 - 23); // a third, from the second
  await frame.getByRole("button", { name: "O", exact: true }).click();
  await page.mouse.click(x0 + 80, y0); // the third atom becomes oxygen: C-C-O
}

test("draw ethanol, insert it, and see the structure the service prepared", async ({ page }) => {
  const frame = await openSketcher(page);
  await drawEthanol(page, frame);
  await page.getByRole("button", { name: "Use this structure" }).click();
  await expect(page.getByText(/^From the drawing: C2H6O\./)).toBeVisible({ timeout: 30_000 });
  const xyz = page.getByRole("textbox", { name: "XYZ structure" });
  await expect(xyz).toHaveValue(/^9\r?\n/); // ethanol: 2 C, 1 O and 6 H
  expect(((await xyz.inputValue()).match(/^ *(C|O|H) /gm) ?? []).length).toBe(9);
});

test("a drawing of two molecules becomes two molecules in the form", async ({ page }) => {
  const frame = await openSketcher(page);
  const box = (await page.locator("iframe[title='2D sketcher']").boundingBox())!;
  const x0 = box.x + box.width / 2;
  const y0 = box.y + box.height / 2;
  await frame.getByRole("button", { name: "O", exact: true }).click();
  await page.mouse.click(x0 - 120, y0); // an oxygen atom on its own
  await frame.getByRole("button", { name: "C", exact: true }).click();
  await page.mouse.click(x0 + 120, y0); // a carbon atom, separate from the oxygen
  await page.getByRole("button", { name: "Use this structure" }).click();
  await page.getByRole("button", { name: "Add each as its own molecule" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0); // the choice and the sketcher have closed
  await expect(page.getByRole("group", { name: "Molecule 1" }).getByLabel("Name", { exact: true })).toHaveValue("H2O");
  await expect(page.getByRole("group", { name: "Molecule 2" }).getByLabel("Name", { exact: true })).toHaveValue("CH4");
});

test("an empty drawing is refused in the dialog and nothing is prepared", async ({ page }) => {
  await openSketcher(page);
  await page.getByRole("button", { name: "Use this structure" }).click();
  await expect(page.getByRole("alert")).toHaveText("The drawing is empty. Draw a molecule, then choose Use this structure.");
});

// Ketcher 3.21's own toolbar titles, read from a service run (the hotkey is part of the title).
const SELECT = "Rectangle Selection (Shift+Tab)";
const HAND = "Hand tool (Ctrl+Alt+H)";

/** Ketcher marks the active tool's button with a "selected" class from its CSS module. */
async function isActive(frame: Frame, title: string): Promise<boolean> {
  return frame.getByRole("button", { name: title, exact: true }).evaluate((b) => /_selected_/.test(b.className));
}

test("the sketcher opens with the select tool active", async ({ page }) => {
  const frame = await openSketcher(page);
  expect([await isActive(frame, SELECT), await isActive(frame, HAND)]).toEqual([true, false]);
});

test("the sketcher opens with the select tool active when it starts from the structure in the form", async ({ page }) => {
  await page.goto(signInLink("/#/submit"));
  await page.getByRole("textbox", { name: "SMILES" }).fill("CCO");
  await page.getByRole("button", { name: "Draw it" }).click();
  await expect(page.getByRole("button", { name: "Use this structure" })).toBeEnabled({ timeout: 90_000 });
  const frame = page.frames().find((f) => f.url().endsWith("/sketcher.html"))!;
  await expect(frame.locator("svg text", { hasText: "O" }).first()).toBeVisible({ timeout: 15_000 }); // ethanol's oxygen is drawn
  expect([await isActive(frame, SELECT), await isActive(frame, HAND)]).toEqual([true, false]);
});

test("holding the middle button pans the drawing without changing the tool", async ({ page }) => {
  const frame = await openSketcher(page);
  await drawEthanol(page, frame);
  await frame.getByRole("button", { name: SELECT, exact: true }).click();
  const atom = frame.locator("svg text", { hasText: "O" }).first(); // the oxygen's label
  const before = (await atom.boundingBox())!;
  const box = (await page.locator("iframe[title='2D sketcher']").boundingBox())!;
  await page.mouse.move(box.x + 60, box.y + box.height - 60);
  await page.mouse.down({ button: "middle" });
  await page.mouse.move(box.x + 140, box.y + box.height - 60, { steps: 8 });
  await page.mouse.up({ button: "middle" });
  const after = (await atom.boundingBox())!;
  expect(Math.round(after.x - before.x)).toBe(80);
  expect(await isActive(frame, SELECT)).toBe(true);
});

test("a middle press on a toolbar button or in a text field is left alone, and on the canvas it is taken for panning", async ({ page }) => {
  const frame = await openSketcher(page);
  const prevented = await frame.evaluate(() => {
    const field = document.createElement("textarea");
    document.getElementById("sketcher")!.append(field);
    const press = (target: Element) => {
      const down = new MouseEvent("mousedown", { button: 1, buttons: 4, bubbles: true, cancelable: true });
      target.dispatchEvent(down);
      target.dispatchEvent(new MouseEvent("mouseup", { button: 1, bubbles: true, cancelable: true }));
      return down.defaultPrevented;
    };
    const button = document.querySelector("button[title^='Hand tool']")!;
    const canvas = document.querySelector("[data-testid='ketcher-canvas'] svg")!;
    return { button: press(button), field: press(field), canvas: press(canvas) };
  });
  expect(prevented).toEqual({ button: false, field: false, canvas: true });
});

test("Ketcher's own full-screen button takes the sketcher full screen", async ({ page }) => {
  const frame = await openSketcher(page);
  await frame.getByRole("button", { name: /^Fullscreen mode/ }).click();
  await expect.poll(() => frame.evaluate(() => document.fullscreenElement !== null)).toBe(true);
});

test("the dialog fills the window after Maximise", async ({ page }) => {
  await openSketcher(page);
  await page.getByRole("button", { name: "Maximise" }).click();
  const box = (await page.getByRole("dialog", { name: "Draw the molecule" }).boundingBox())!;
  const size = page.viewportSize()!;
  expect([Math.round(box.width), Math.round(box.height)]).toEqual([size.width, size.height]);
});

test("the sketcher frame has an opaque origin and cannot reach the cookie, the session key, storage or the API", async ({ page }) => {
  const frame = await openSketcher(page);
  const key = await page.evaluate(() => sessionStorage.getItem("qcwSessionKey"));
  expect(key).toMatch(/^[A-Za-z0-9_-]{43,}$/);
  const seen = await frame.evaluate(async () => {
    const attempt = async (f: () => unknown) => { try { return String(await f()); } catch (e) { return `${(e as Error).name}`; } };
    return {
      origin: self.origin,
      cookie: await attempt(() => document.cookie),
      parentDocument: await attempt(() => window.parent.document.title),
      parentStorage: await attempt(() => window.parent.sessionStorage.getItem("qcwSessionKey")),
      ownSessionKey: await attempt(() => sessionStorage.getItem("qcwSessionKey")),
      api: await attempt(() => fetch("/api/v1/service").then((r) => r.status)),
      apiWithCookie: await attempt(() => fetch("/api/v1/service", { credentials: "include" }).then((r) => r.status)),
    };
  });
  expect(seen.origin).toBe("null");
  expect(seen.cookie).toBe("SecurityError");
  expect(seen.parentDocument).toBe("SecurityError");
  expect(seen.parentStorage).toBe("SecurityError");
  expect(seen.ownSessionKey).toBe("null"); // the frame's in-memory store, which never held the key
  expect(seen.api).toBe("TypeError"); // refused: the API sends no CORS header
  expect(seen.apiWithCookie).toBe("TypeError");
});

test("opened on its own, the sketcher page is sandboxed by the server, not only by the interface's frame", async ({ page, request }) => {
  await page.goto(signInLink("/"));
  await expect(page.getByRole("link", { name: /Quachem Workbench/ }).first()).toBeVisible();
  const response = await page.goto(`${serviceUrl()}/sketcher.html`);
  expect(response!.headers()["content-security-policy"]).toMatch(/^sandbox allow-scripts; /);
  const seen = await page.evaluate(() => {
    const attempt = (f: () => unknown) => { try { return String(f()); } catch (e) { return `${(e as Error).name}`; } };
    return { origin: self.origin, cookie: attempt(() => document.cookie) };
  });
  expect(seen).toEqual({ origin: "null", cookie: "SecurityError" });
  const main = await request.get(`${serviceUrl()}/`);
  expect(main.headers()["content-security-policy"]).toBe("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; " +
    "connect-src 'self'; img-src 'self' blob:; frame-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'");
});

test("the interface page and the sketcher raise no policy violations", async ({ page }) => {
  const problems: string[] = [];
  page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") problems.push(m.text()); });
  await openSketcher(page);
  expect(problems).toEqual([]);
});
