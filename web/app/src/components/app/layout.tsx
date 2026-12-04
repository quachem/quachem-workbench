// The workbench's layout parts, so each screen gets the same panels, fields and hints (Plan 4c).
import { cloneElement, useId, type ComponentProps, type ReactElement, type ReactNode } from "react";
import { cn } from "@/lib/utils";

const PANEL = "mb-5 rounded-xl border border-border bg-surface p-4 shadow-card lg:p-5";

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

/** A labelled control: the label holds only the label text, so the control's accessible name is that text.
 *  The hint follows the control and is its accessible description (aria-describedby). The control is the
 *  one element passed as the child; it receives an id (its own, htmlFor, or a generated one) for the label. */
export function Field({ label, hint, className, htmlFor, children }: {
  label: ReactNode; hint?: ReactNode; className?: string; htmlFor?: string; children: ReactElement;
}) {
  const generated = useId();
  const hintId = useId();
  const childProps = children.props as { id?: string; "aria-describedby"?: string };
  const controlId = childProps.id ?? htmlFor ?? generated;
  const describedBy = [childProps["aria-describedby"], hint ? hintId : undefined].filter(Boolean).join(" ") || undefined;
  const control = cloneElement(children as ReactElement<Record<string, unknown>>, { id: controlId, "aria-describedby": describedBy });
  return (
    <div className={cn("my-2.5 flex flex-col items-stretch gap-1.5", className)}>
      <label htmlFor={controlId} className="text-[13px] font-medium text-foreground">{label}</label>
      {control}
      {hint && <span id={hintId} className="text-xs text-muted-foreground">{hint}</span>}
    </div>
  );
}

export function Hint({ as: As = "p", className, ...props }: { as?: "p" | "span" } & ComponentProps<"p">) {
  return <As className={cn("my-0.5 text-xs text-muted-foreground", className)} {...props} />;
}

export function Fieldset({ legend, className, children, ...props }: { legend: ReactNode } & ComponentProps<"fieldset">) {
  return (
    <fieldset className={cn("my-4 rounded-lg border border-border px-4 pt-1 pb-3", className)} {...props}>
      <legend className="eyebrow px-1.5">{legend}</legend>
      {children}
    </fieldset>
  );
}

export function Facts({ className, ...props }: ComponentProps<"dl">) {
  // Each pair is a row with a quiet dashed rule above it, except the first.
  return <dl className={cn("my-2 grid grid-cols-[max-content_1fr] gap-x-6 [&>dd]:m-0 [&>dd]:max-w-none [&>dd]:py-1.5 [&>dt]:py-1.5 [&>dt]:text-muted-foreground",
    "[&>dd]:border-t [&>dd]:border-dashed [&>dt]:border-t [&>dt]:border-dashed [&>dd:first-of-type]:border-t-0 [&>dt:first-of-type]:border-t-0", className)} {...props} />;
}
