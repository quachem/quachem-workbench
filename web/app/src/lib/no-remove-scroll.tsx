// The build's stand-in for react-remove-scroll, which Radix's Popover imports for its modal mode
// only. The real package adds <style> elements at run time, which the page policy (style-src
// 'self') refuses; components/ui/popover.tsx opens every popover non-modal, so this stand-in is
// never rendered, and with it the bundle carries no code that creates <style> elements
// (scripts/check-bundle.mjs). vite.config.ts points the package name here.
import type { ReactNode } from "react";

export function RemoveScroll({ children }: { children?: ReactNode }) {
  return <>{children}</>;
}
