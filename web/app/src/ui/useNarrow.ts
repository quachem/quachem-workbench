import { useSyncExternalStore } from "react";

/** Narrower than Tailwind's md breakpoint (48rem, 768 px): the app shell's phone layout. */
export const NARROW_QUERY = "(max-width: 767.98px)";

function query(): MediaQueryList | null {
  return typeof window !== "undefined" && typeof window.matchMedia === "function" ? window.matchMedia(NARROW_QUERY) : null;
}

function subscribe(onChange: () => void) {
  const q = query();
  q?.addEventListener?.("change", onChange);
  return () => q?.removeEventListener?.("change", onChange);
}

/** True while the window is narrower than 768 px. Without matchMedia (some tests) the window counts as wide. */
export function useNarrow(): boolean {
  return useSyncExternalStore(subscribe, () => query()?.matches ?? false, () => false);
}
