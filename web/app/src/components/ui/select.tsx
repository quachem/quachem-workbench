// A select in shadcn/ui's Select look: the trigger is a recessed field like the inputs, and the list
// opens as a soft raised popover with a tick on the chosen item. It is built on the non-modal Radix
// Popover (popover.tsx) and not on @radix-ui/react-select, because that package renders a <style>
// element and locks scrolling with react-remove-scroll, which adds another at run time; the page
// policy (style-src 'self') refuses both. The trigger and list follow the WAI-ARIA select-only
// combobox pattern: Enter, Space or an arrow key opens the list, the arrows, Home and End move
// through it, typing jumps to an item by its first letters, Enter or Space chooses, and Escape or
// Tab closes it and returns the focus to the trigger. A Field labels the trigger: the id and aria-describedby it gives reach the trigger.
import * as React from "react";
import { CheckIcon, ChevronDownIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import { Popover, PopoverContent, PopoverTrigger } from "./popover";

interface ItemProps { value: string; disabled?: boolean; children: React.ReactNode }

/** One choice of a SelectBox. SelectBox reads its props; it renders nothing by itself. */
function SelectBoxItem(_props: ItemProps): null {
  return null;
}

/** A line between groups of choices. */
function SelectSeparator(_props: { className?: string }): null {
  return null;
}

type Entry = { kind: "item"; value: string; disabled: boolean; label: React.ReactNode; text: string } | { kind: "separator" };

/** The text of a label, for typing to an item and for its accessible name. */
function textOf(node: React.ReactNode): string {
  if (node == null || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (React.isValidElement(node)) return textOf((node.props as { children?: React.ReactNode }).children);
  return "";
}

function entries(children: React.ReactNode): Entry[] {
  const out: Entry[] = [];
  React.Children.forEach(children, (child) => {
    if (!React.isValidElement(child)) return;
    if (child.type === React.Fragment) { out.push(...entries((child.props as { children?: React.ReactNode }).children)); return; }
    if (child.type === SelectSeparator) { out.push({ kind: "separator" }); return; }
    if (child.type === SelectBoxItem) {
      const p = child.props as ItemProps;
      out.push({ kind: "item", value: p.value, disabled: !!p.disabled, label: p.children, text: textOf(p.children) });
    }
  });
  return out;
}

const TRIGGER = cn(
  "flex h-9 w-full min-w-0 items-center justify-between gap-2 rounded-md border border-input bg-field px-3 py-1 text-left text-sm whitespace-nowrap shadow-field transition-[color,background-color,border-color,box-shadow] outline-none hover:border-muted-foreground data-[size=sm]:h-8",
  "focus-visible:border-brand focus-visible:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring focus-visible:outline-solid",
  "disabled:cursor-not-allowed disabled:opacity-50 aria-invalid:border-destructive");

/** The trigger and its list. `children` are SelectBoxItem and SelectSeparator elements. */
function SelectBox({ id, value, onValueChange, disabled, size = "default", className, placeholder, children,
  "aria-describedby": describedBy, "aria-label": ariaLabel, "aria-invalid": invalid }: {
  id?: string; value: string; onValueChange: (value: string) => void; disabled?: boolean; size?: "sm" | "default"; className?: string;
  placeholder?: string; children: React.ReactNode; "aria-describedby"?: string; "aria-label"?: string; "aria-invalid"?: boolean;
}) {
  const list = entries(children);
  const items = list.filter((e): e is Extract<Entry, { kind: "item" }> => e.kind === "item");
  const chosen = items.find((i) => i.value === value);
  const [open, setOpen] = React.useState(false);
  const [active, setActive] = React.useState(-1);
  const listId = React.useId();
  const optionId = (i: number) => `${listId}-option-${i}`;
  const typed = React.useRef({ text: "", at: 0 });
  const listbox = React.useRef<HTMLDivElement>(null);
  const enabled = items.map((it, i) => (it.disabled ? -1 : i)).filter((i) => i >= 0);

  const show = (start?: "first" | "last") => {
    const at = items.findIndex((i) => i.value === value);
    setActive(start === "first" ? enabled[0] ?? -1 : start === "last" ? enabled.at(-1) ?? -1 : at >= 0 ? at : enabled[0] ?? -1);
    setOpen(true);
  };
  const choose = (i: number) => {
    const it = items[i];
    if (!it || it.disabled) return;
    setOpen(false);
    if (it.value !== value) onValueChange(it.value);
  };
  const step = (from: number, by: number) => {
    const pos = enabled.indexOf(from);
    if (pos < 0) return enabled[0] ?? -1;
    return enabled[Math.min(enabled.length - 1, Math.max(0, pos + by))]!;
  };
  /** Typing jumps to the next item whose text starts with the letters typed within half a second. */
  const typeahead = (key: string) => {
    const now = Date.now();
    const text = (now - typed.current.at < 500 ? typed.current.text : "") + key.toLowerCase();
    typed.current = { text, at: now };
    const order = [...enabled.filter((i) => i >= active), ...enabled.filter((i) => i < active)];
    const repeat = text.length > 1 && [...text].every((c) => c === text[0]);
    const startFrom = text.length === 1 || repeat ? [...order.slice(1), order[0]!] : order;
    const hit = startFrom.find((i) => items[i]!.text.toLowerCase().startsWith(repeat ? text[0]! : text));
    if (hit !== undefined) setActive(hit);
  };

  React.useEffect(() => {
    if (open && active >= 0) document.getElementById(optionId(active))?.scrollIntoView?.({ block: "nearest" });
  }, [open, active]); // eslint-disable-line react-hooks/exhaustive-deps

  const triggerKeyDown = (e: React.KeyboardEvent) => {
    if (open) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp" || e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      show();
    } else if (e.key === "Home" || e.key === "End") {
      e.preventDefault();
      show(e.key === "Home" ? "first" : "last");
    }
  };
  const listKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setActive(step(active, 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive(step(active, -1)); }
    else if (e.key === "Home") { e.preventDefault(); setActive(enabled[0] ?? -1); }
    else if (e.key === "End") { e.preventDefault(); setActive(enabled.at(-1) ?? -1); }
    else if (e.key === "Enter" || (e.key === " " && Date.now() - typed.current.at >= 500)) { e.preventDefault(); choose(active); }
    else if (e.key === "Tab") { e.preventDefault(); setOpen(false); } // the focus returns to the trigger
    else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); typeahead(e.key); }
  };

  let index = -1;
  return (
    <Popover open={open} onOpenChange={(o) => (o ? show() : setOpen(false))}>
      <PopoverTrigger asChild disabled={disabled}>
        <button type="button" id={id} role="combobox" aria-haspopup="listbox" aria-expanded={open} aria-controls={open ? listId : undefined}
          aria-describedby={describedBy} aria-label={ariaLabel} aria-invalid={invalid} data-size={size} data-slot="select-trigger"
          className={cn(TRIGGER, className)} onKeyDown={triggerKeyDown}>
          <span data-slot="select-value" className={cn("truncate", !chosen && "text-muted-foreground")}>{chosen ? chosen.label : placeholder}</span>
          <ChevronDownIcon aria-hidden="true" className="pointer-events-none size-4 shrink-0 text-muted-foreground" />
        </button>
      </PopoverTrigger>
      <PopoverContent align="start" sideOffset={4} className="max-h-(--radix-popover-content-available-height) min-w-(--radix-popover-trigger-width) overflow-y-auto rounded-lg p-1"
        onOpenAutoFocus={(e) => { e.preventDefault(); listbox.current?.focus(); }}>
        <div ref={listbox} id={listId} role="listbox" tabIndex={-1} aria-labelledby={id} aria-activedescendant={active >= 0 ? optionId(active) : undefined}
          className="outline-none" onKeyDown={listKeyDown}>
          {list.map((entry, n) => {
            if (entry.kind === "separator") return <div key={`sep-${n}`} role="separator" className="-mx-1 my-1 h-px bg-border" />;
            index += 1;
            const i = index;
            const selected = entry.value === value;
            return (
              <div key={entry.value} id={optionId(i)} role="option" aria-selected={selected} aria-disabled={entry.disabled || undefined}
                data-highlighted={i === active ? "" : undefined} data-state={selected ? "checked" : "unchecked"}
                className="relative flex w-full cursor-pointer items-center gap-2 rounded-md py-1.5 pr-8 pl-2 text-sm select-none aria-disabled:pointer-events-none aria-disabled:opacity-50 data-[highlighted]:bg-head data-[state=checked]:font-medium"
                onPointerMove={() => { if (!entry.disabled && i !== active) setActive(i); }}
                onClick={() => choose(i)}>
                {entry.label}
                {selected && <CheckIcon aria-hidden="true" className="absolute right-2 size-4 text-brand" />}
              </div>
            );
          })}
        </div>
      </PopoverContent>
    </Popover>
  );
}

export { SelectBox, SelectBoxItem, SelectSeparator };
