// Text the researcher may want to copy, with an icon copy button in the top-right corner. The
// button shows while the pointer is over the block or focus is inside it, and always on touch
// screens, where there is no hover.
import type { ReactNode } from "react";
import { CopyButton } from "./CopyButton";

export function CopyBlock({ label, text, children, as: Tag = "p", className = "", testId }:
  { label: string; text: string; children: ReactNode; as?: "p" | "pre" | "ol"; className?: string; testId?: string }) {
  return (
    <div className="group relative">
      <Tag className={`${className} pr-11`} data-testid={testId}>{children}</Tag>
      <CopyButton text={text} label={label} display="icon"
        className="absolute top-1.5 right-1.5 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100 data-[state=copied]:opacity-100 data-[state=refused]:opacity-100 [@media(hover:none)]:opacity-100" />
    </div>
  );
}
