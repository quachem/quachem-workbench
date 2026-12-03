// A choice of one among a few short options, drawn as segments in a recessed track. Each segment
// is a native radio button inside its label, so the group keeps radio semantics: Tab enters it at
// the chosen option and the arrow keys move the choice, as the browser does for any radio group.
import { useId, type ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface SegmentOption<T extends string | boolean> { value: T; label: ReactNode; disabled?: boolean }

export function SegmentedControl<T extends string | boolean>({ label, value, options, onChange, name, disabled, size = "default", className }: {
  /** The group's accessible name. */
  label: string; value: T; options: readonly SegmentOption<T>[]; onChange: (value: T) => void;
  name?: string; disabled?: boolean; size?: "default" | "sm"; className?: string;
}) {
  const generated = useId();
  const group = name ?? generated;
  return (
    <div role="radiogroup" aria-label={label} data-slot="segmented-control" data-size={size}
      className={cn("segmented", disabled && "opacity-50", className)}>
      {options.map((o) => (
        <label key={String(o.value)} data-slot="segment">
          <input type="radio" name={group} className="sr-only" checked={value === o.value}
            disabled={disabled || o.disabled} onChange={() => onChange(o.value)} />
          {o.label}
        </label>
      ))}
    </div>
  );
}
