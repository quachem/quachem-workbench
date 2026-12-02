import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it, vi } from "vitest";
import { ACCENT_NAMES } from "../ui/tokens";
import { appearanceCookie, readAppearance, themeClasses, type ThemeChoice } from "./appearance";

const BOOT = readFileSync(join(process.cwd(), "src/boot/appearance-boot.js"), "utf8");

/** Runs the start-up script as the page does, with this cookie and system setting. */
function boot(cookie: string, prefersDark: boolean): string[] {
  document.documentElement.className = "";
  vi.spyOn(Document.prototype, "cookie", "get").mockReturnValue(cookie);
  window.matchMedia = vi.fn().mockReturnValue({ matches: prefersDark, addEventListener: vi.fn() }) as never;
  new Function(BOOT)();
  return [...document.documentElement.classList].sort();
}

describe("the theme, accent and colour-vision choice", () => {
  it("reads a saved choice and falls back to following the system with the teal accent", () => {
    expect(readAppearance("a=1; qcw_appearance=dark.violet; b=2")).toEqual({ theme: "dark", accent: "violet", vision: "standard" });
    expect(readAppearance("")).toEqual({ theme: "system", accent: "teal", vision: "standard" });
    expect(readAppearance("qcw_appearance=purple.neon.x")).toEqual({ theme: "system", accent: "teal", vision: "standard" });
    expect(readAppearance("qcw_appearance=light")).toEqual({ theme: "light", accent: "teal", vision: "standard" });
    expect(readAppearance("qcw_appearance=dark.blue.cvd")).toEqual({ theme: "dark", accent: "blue", vision: "cvd" });
  });

  it("saves the choice in a cookie for this site, kept for a year", () => {
    expect(appearanceCookie({ theme: "light", accent: "graphite", vision: "cvd" }))
      .toBe("qcw_appearance=light.graphite.cvd; Path=/; Max-Age=31536000; SameSite=Strict");
  });

  it("puts exactly one theme class and one accent class on the page, resolving the system setting", () => {
    expect(themeClasses({ theme: "system", accent: "blue", vision: "standard" }, true)).toEqual(["dark", "accent-blue"]);
    expect(themeClasses({ theme: "system", accent: "blue", vision: "standard" }, false)).toEqual(["light", "accent-blue"]);
    expect(themeClasses({ theme: "light", accent: "teal", vision: "standard" }, true)).toEqual(["light", "accent-teal"]);
    expect(themeClasses({ theme: "light", accent: "teal", vision: "cvd" }, false)).toEqual(["light", "accent-teal", "cvd"]);
  });

  it("gives the start-up script the same classes as the interface for every choice", () => {
    for (const theme of ["light", "dark", "system"] as ThemeChoice[]) {
      for (const accent of ACCENT_NAMES) {
        for (const prefersDark of [false, true]) {
          for (const vision of ["standard", "cvd"] as const) {
            expect(boot(`qcw_appearance=${theme}.${accent}.${vision}`, prefersDark), `${theme} ${accent} ${vision} ${prefersDark}`)
              .toEqual(themeClasses({ theme, accent, vision }, prefersDark).sort());
          }
        }
      }
    }
  });

  it("makes the start-up script follow the system with the teal accent when the cookie is missing or unknown", () => {
    expect(boot("", true)).toEqual(["accent-teal", "dark"]);
    expect(boot("qcw_appearance=x.y", false)).toEqual(["accent-teal", "light"]);
  });
});
