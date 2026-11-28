// A copy button for text the researcher will paste elsewhere. After a successful copy it reads
// "Copied" with a tick for COPIED_MS and a polite live region says "Copied"; when the browser
// refuses the clipboard, a status line says how to copy by hand.
import { Check, Copy } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";

export const COPIED_MS = 2000;
export const REFUSED_MS = 8000;
export const REFUSED_MESSAGE = "The browser did not allow copying. Select the text and press Ctrl+C.";

export function CopyButton({ text, label, variant = "outline", className }:
  { text: string; label: string; variant?: "outline" | "icon"; className?: string }) {
  const [state, setState] = useState<"idle" | "copied" | "refused">("idle");
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  const done = (next: "copied" | "refused") => {
    setState(next);
    timer.current = setTimeout(() => setState("idle"), next === "copied" ? COPIED_MS : REFUSED_MS);
  };
  const copy = () => {
    clearTimeout(timer.current);
    const clipboard = typeof navigator === "undefined" ? undefined : navigator.clipboard;
    if (!clipboard) { done("refused"); return; }
    clipboard.writeText(text).then(() => done("copied"), () => done("refused"));
  };
  const copied = state === "copied";
  const Icon = copied ? Check : Copy;
  return (
    <span className={`inline-flex items-center gap-2 ${className ?? ""}`}>
      <Button type="button" variant="outline" size={variant === "icon" && !copied ? "icon" : "sm"}
        aria-label={`Copy the ${label}`} title={`Copy the ${label}`} onClick={copy}>
        <Icon aria-hidden="true" />
        {variant === "outline" ? (copied ? "Copied" : `Copy the ${label}`) : copied ? "Copied" : null}
      </Button>
      <span role="status" className={state === "refused"
        ? "max-w-64 rounded-md border border-border bg-surface px-2 py-1 text-xs text-muted-foreground" : "sr-only"}>
        {copied ? "Copied" : state === "refused" ? REFUSED_MESSAGE : ""}
      </span>
    </span>
  );
}
