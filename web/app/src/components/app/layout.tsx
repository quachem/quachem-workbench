// The workbench's layout parts, so each screen gets the same panels, fields and hints (Plan 4c).
import type { ComponentProps, ReactNode } from "react";
import { cn } from "@/lib/utils";

const PANEL = "mb-4 rounded-lg border border-border bg-surface p-4";

export function Panel({ className, ...props }: ComponentProps<"section">) {
  return <section className={cn(PANEL, className)} {...props} />;
}

export function PanelForm({ className, ...props }: ComponentProps<"form">) {
  return <form className={cn(PANEL, className)} {...props} />;
}

export function PanelHead({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("mb-3 flex flex-wrap items-center gap-3", className)} {...props} />;
}

export function PanelActions({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("ml-auto flex flex-wrap items-center gap-2", className)} {...props} />;
}

/** A labelled control: the label's text, the control, and an optional hint inside the label. */
export function Field({ label, hint, className, htmlFor, children }: {
  label: ReactNode; hint?: ReactNode; className?: string; htmlFor?: string; children: ReactNode;
}) {
  return (
    <label htmlFor={htmlFor} className={cn("my-2 flex flex-col items-stretch gap-1", className)}>
      <span className="font-medium text-foreground">{label}</span>
      {children}
      {hint && <span className="text-xs text-muted-foreground">{hint}</span>}
    </label>
  );
}

export function Hint({ as: As = "p", className, ...props }: { as?: "p" | "span" } & ComponentProps<"p">) {
  return <As className={cn("my-0.5 text-xs text-muted-foreground", className)} {...props} />;
}

export function Fieldset({ legend, className, children, ...props }: { legend: ReactNode } & ComponentProps<"fieldset">) {
  return (
    <fieldset className={cn("my-3 rounded-md border border-border px-3 pt-1 pb-3", className)} {...props}>
      <legend className="px-1 text-[11px] font-semibold tracking-[0.04em] text-head-foreground uppercase">{legend}</legend>
      {children}
    </fieldset>
  );
}

export function Facts({ className, ...props }: ComponentProps<"dl">) {
  return <dl className={cn("my-2 grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 [&_dt]:text-muted-foreground [&_dd]:m-0", className)} {...props} />;
}
