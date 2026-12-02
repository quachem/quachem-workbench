// The theme (light, dark or the system's), the accent and the colour vision (standard or
// colour-blind safe) the researcher chooses in Settings. The
// choice is a cookie for this browser, which src/boot/appearance-boot.js reads before the first
// paint; this module writes it and re-applies the classes when the researcher changes it.
import { useCallback, useEffect, useState } from "react";
import { ACCENT_NAMES, type AccentName } from "../ui/tokens";

export type ThemeChoice = "light" | "dark" | "system";
/** Standard colours, or the colour-blind-safe ones (tokens.ts, CVD). */
export type VisionChoice = "standard" | "cvd";
export interface Appearance { theme: ThemeChoice; accent: AccentName; vision: VisionChoice }

export const DEFAULT_APPEARANCE: Appearance = { theme: "system", accent: "teal", vision: "standard" };
export const APPEARANCE_COOKIE = "qcw_appearance";
const THEMES: readonly ThemeChoice[] = ["light", "dark", "system"];
const CHANGED = "qcw:appearance";

export function readAppearance(cookie: string): Appearance {
  const entry = cookie.split(/;\s*/).find((c) => c.startsWith(`${APPEARANCE_COOKIE}=`));
  const [theme, accent, vision] = (entry?.slice(APPEARANCE_COOKIE.length + 1) ?? "").split(".");
  return {
    theme: THEMES.includes(theme as ThemeChoice) ? theme as ThemeChoice : DEFAULT_APPEARANCE.theme,
    accent: (ACCENT_NAMES as readonly string[]).includes(accent ?? "") ? accent as AccentName : DEFAULT_APPEARANCE.accent,
    vision: vision === "cvd" ? "cvd" : "standard",
  };
}

export function appearanceCookie(a: Appearance): string {
  return `${APPEARANCE_COOKIE}=${a.theme}.${a.accent}.${a.vision}; Path=/; Max-Age=31536000; SameSite=Strict`;
}

export function resolvedTheme(choice: ThemeChoice, prefersDark: boolean): "light" | "dark" {
  return choice === "system" ? (prefersDark ? "dark" : "light") : choice;
}

export function themeClasses(a: Appearance, prefersDark: boolean): string[] {
  return [resolvedTheme(a.theme, prefersDark), `accent-${a.accent}`, ...(a.vision === "cvd" ? ["cvd"] : [])];
}

export function applyAppearance(root: HTMLElement, a: Appearance, prefersDark: boolean): void {
  root.classList.remove("light", "dark", "cvd", ...ACCENT_NAMES.map((n) => `accent-${n}`));
  root.classList.add(...themeClasses(a, prefersDark));
}

function systemDark(): MediaQueryList | null {
  return typeof window.matchMedia === "function" ? window.matchMedia("(prefers-color-scheme: dark)") : null;
}

/** The current choice, the theme on screen, and a setter that saves and applies a new choice. */
export function useAppearance() {
  const [appearance, setState] = useState(() => readAppearance(document.cookie));
  const [prefersDark, setPrefersDark] = useState(() => systemDark()?.matches ?? false);
  useEffect(() => {
    const media = systemDark();
    const onMedia = () => setPrefersDark(media?.matches ?? false);
    const onChange = () => setState(readAppearance(document.cookie));
    media?.addEventListener("change", onMedia);
    window.addEventListener(CHANGED, onChange);
    return () => { media?.removeEventListener("change", onMedia); window.removeEventListener(CHANGED, onChange); };
  }, []);
  const setAppearance = useCallback((next: Appearance) => {
    document.cookie = appearanceCookie(next);
    applyAppearance(document.documentElement, next, systemDark()?.matches ?? false);
    window.dispatchEvent(new Event(CHANGED)); // the header's button and Settings stay in step
  }, []);
  return { appearance, resolved: resolvedTheme(appearance.theme, prefersDark), setAppearance };
}
