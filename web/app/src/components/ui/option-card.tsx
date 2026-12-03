// A choice drawn as a card: a title and a sentence of help, with a check mark when chosen. The
// native radio button (or checkbox) is inside the label and visually hidden, so it keeps its
// keyboard behaviour and its accessible name is the card's text.
import type { ComponentProps, ReactNode } from "react";
import { Check } from "lucide-react";
import { cn } from "@/lib/utils";

export function OptionCard({ title, description, className, type = "radio", ...input }: {
  title: ReactNode; description?: ReactNode; type?: "radio" | "checkbox"; className?: string;
} & Omit<ComponentProps<"input">, "type" | "title" | "className">) {
  return (
    <label data-slot="option-card" className={cn("option-card", className)}>
      <input type={type} className="sr-only" {...input} />
      <span className="min-w-0 flex-1">
        <strong className="block font-semibold text-foreground">{title}</strong>
        {description && <span className="mt-0.5 block text-xs text-muted-foreground">{description}</span>}
      </span>
      <span aria-hidden="true" className="option-check"><Check strokeWidth={3} /></span>
    </label>
  );
}
