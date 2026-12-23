import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** Holds a table that can be wider than a phone's screen: the table scrolls sideways inside this
 *  box, so the page around it keeps the window's width. Chromium lets the keyboard reach a box
 *  that scrolls, so the box needs no tab stop of its own. */
export function TableScroll({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("max-w-full overflow-x-auto", className)}>{children}</div>;
}
