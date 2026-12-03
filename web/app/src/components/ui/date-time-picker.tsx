// A date and time field in the workbench's look, in place of the browser's datetime-local input:
// the trigger is a recessed field that shows the chosen time, and it opens a calendar and a time
// field on the non-modal Popover (popover.tsx). shadcn's Calendar needs react-day-picker, so the
// calendar here is the workbench's own: a grid of days that the arrow keys move through (a day,
// or a week up and down), Home and End go to the week's ends, Page Up and Page Down change the
// month, and Enter or Space picks a day. The value is local time as "YYYY-MM-DDTHH:MM", the
// format of the input it replaces (format/time.ts), or "" for no time.
import * as React from "react";
import { CalendarClock, ChevronLeft, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "./button";
import { Input } from "./input";
import { RadioGroup, RadioGroupItem } from "./radio-group";
import { Popover, PopoverContent, PopoverTrigger } from "./popover";

const pad = (n: number) => String(n).padStart(2, "0");
const dayKey = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const sameDay = (a: Date, b: Date) => dayKey(a) === dayKey(b);
const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
/** The same day of another month, or that month's last day when it is shorter. */
function addMonths(d: Date, n: number): Date {
  const last = new Date(d.getFullYear(), d.getMonth() + n + 1, 0).getDate();
  return new Date(d.getFullYear(), d.getMonth() + n, Math.min(d.getDate(), last));
}

/** "14:30" from what the researcher typed: "1430", "14:30" or "9:05"; null for anything else. */
export function parseTime(text: string): string | null {
  const m = /^(\d{1,2}):?(\d{2})$/.exec(text.trim());
  if (!m) return null;
  const [h, min] = [Number(m[1]), Number(m[2])];
  return h < 24 && min < 60 ? `${pad(h)}:${pad(min)}` : null;
}

/** The next whole hour as "HH:MM", the starting time for a start that has none yet. */
function nextHour(): string {
  return `${pad((new Date().getHours() + 1) % 24)}:00`;
}

function parseValue(value: string): Date | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(value);
  return m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), Number(m[4]), Number(m[5])) : null;
}

/** Monday first: the ISO week, which the workbench's dates (YYYY-MM-DD) follow. */
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const weekday = (d: Date) => (d.getDay() + 6) % 7;

function Calendar({ selected, onPick }: { selected: Date | null; onPick: (d: Date) => void }) {
  const today = new Date();
  const [focus, setFocus] = React.useState<Date>(selected ?? today);
  const grid = React.useRef<HTMLTableElement>(null);
  const moved = React.useRef(false);
  React.useEffect(() => {
    if (moved.current) grid.current?.querySelector<HTMLButtonElement>(`[data-day="${dayKey(focus)}"]`)?.focus();
  }, [focus]);
  const first = new Date(focus.getFullYear(), focus.getMonth(), 1);
  const start = addDays(first, -weekday(first));
  const weeks = Array.from({ length: 6 }, (_, w) => Array.from({ length: 7 }, (_, i) => addDays(start, w * 7 + i)));
  const title = first.toLocaleDateString(undefined, { month: "long", year: "numeric" });
  const move = (d: Date) => { moved.current = true; setFocus(d); };
  const keyDown = (e: React.KeyboardEvent, d: Date) => {
    const to: Record<string, () => Date> = {
      ArrowLeft: () => addDays(d, -1), ArrowRight: () => addDays(d, 1), ArrowUp: () => addDays(d, -7), ArrowDown: () => addDays(d, 7),
      Home: () => addDays(d, -weekday(d)), End: () => addDays(d, 6 - weekday(d)),
      PageUp: () => addMonths(d, -1), PageDown: () => addMonths(d, 1),
    };
    if (to[e.key]) { e.preventDefault(); move(to[e.key]!()); }
  };
  return (
    <div>
      <div className="mb-2 flex items-center justify-between gap-2">
        <Button type="button" variant="ghost" size="icon" className="size-7" aria-label="Previous month" onClick={() => move(addMonths(focus, -1))}>
          <ChevronLeft aria-hidden="true" /></Button>
        <p className="m-0 text-sm font-semibold" aria-live="polite">{title}</p>
        <Button type="button" variant="ghost" size="icon" className="size-7" aria-label="Next month" onClick={() => move(addMonths(focus, 1))}>
          <ChevronRight aria-hidden="true" /></Button>
      </div>
      <table ref={grid} role="grid" aria-label={title} className="border-collapse">
        <thead>
          <tr>{WEEKDAYS.map((w, i) => <th key={w} scope="col" abbr={WEEKDAY_NAMES[i]} className="size-8 p-0 text-center text-[11px] font-medium text-muted-foreground">{w}</th>)}</tr>
        </thead>
        <tbody>
          {weeks.map((week) => (
            <tr key={dayKey(week[0]!)}>
              {week.map((d) => {
                const inMonth = d.getMonth() === first.getMonth();
                const isSelected = !!selected && sameDay(d, selected);
                return (
                  <td key={dayKey(d)} className="p-0" aria-selected={isSelected}>
                    <button type="button" data-day={dayKey(d)} tabIndex={sameDay(d, focus) ? 0 : -1}
                      aria-label={d.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long", year: "numeric" })}
                      aria-current={sameDay(d, today) ? "date" : undefined}
                      className={cn("size-8 rounded-md text-sm tabular-nums outline-none hover:bg-head focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-ring focus-visible:outline-solid",
                        !inMonth && "text-muted-foreground/60", sameDay(d, today) && "font-semibold text-brand",
                        isSelected && "bg-primary font-semibold text-primary-foreground hover:bg-primary")}
                      onClick={() => { setFocus(d); onPick(d); }} onKeyDown={(e) => keyDown(e, d)}>
                      {d.getDate()}
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The field and its popover. `value` and `onChange` use local time as "YYYY-MM-DDTHH:MM", or "" for none. */
export function DateTimePicker({ id, value, onChange, placeholder = "Not set", noneLabel, "aria-describedby": describedBy, className, disabled, trigger }: {
  id?: string; value: string; onChange: (value: string) => void; placeholder?: string; "aria-describedby"?: string;
  /** For a time that may be left out ("As soon as possible"): the popover opens with a choice between this and "At a set time". Choosing this clears the time and closes the popover; the calendar shows only for a set time. */
  noneLabel?: string;
  className?: string; disabled?: boolean;
  /** A button that opens the popover in place of the field, for a screen that shows the chosen time as text beside it. */
  trigger?: React.ReactElement;
}) {
  const current = parseValue(value);
  const [open, setOpen] = React.useState(false);
  // With no time set, the calendar starts on today, so typing a time alone sets one for today.
  const [day, setDay] = React.useState<Date | null>(current ?? new Date());
  const [timeText, setTimeText] = React.useState(current ? `${pad(current.getHours())}:${pad(current.getMinutes())}` : nextHour());
  // Which option of the choice is selected; it matters only with noneLabel.
  const [mode, setMode] = React.useState<"none" | "set">(current ? "set" : "none");
  const timeId = React.useId();
  const time = parseTime(timeText);
  const reset = () => {
    setDay(current ?? new Date());
    setTimeText(current ? `${pad(current.getHours())}:${pad(current.getMinutes())}` : nextHour());
    setMode(current ? "set" : "none");
  };
  const showCalendar = !noneLabel || mode === "set";
  const apply = () => {
    if (!day || !time) return;
    onChange(`${dayKey(day)}T${time}`);
    setOpen(false);
  };
  const shown = current
    ? `${current.toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric" })}, ${pad(current.getHours())}:${pad(current.getMinutes())}`
    : placeholder;
  return (
    <Popover open={open} onOpenChange={(o) => { if (o) reset(); setOpen(o); }}>
      <PopoverTrigger asChild disabled={disabled}>
        {trigger ?? <button type="button" id={id} aria-describedby={describedBy} aria-haspopup="dialog"
          className={cn("flex h-9 w-full min-w-0 max-w-64 items-center gap-2 rounded-md border border-input bg-field px-3 py-1 text-left text-sm shadow-field outline-none hover:border-muted-foreground",
            "focus-visible:border-brand focus-visible:bg-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring focus-visible:outline-solid disabled:cursor-not-allowed disabled:opacity-50",
            className)}>
          <CalendarClock aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
          <span className={cn("truncate", !current && "text-muted-foreground")}>{shown}</span>
        </button>}
      </PopoverTrigger>
      <PopoverContent align="start" aria-label="Choose a date and time" className="w-auto"
        onOpenAutoFocus={(e) => {
          e.preventDefault();
          (e.currentTarget as HTMLElement | null)?.querySelector<HTMLElement>('[role="radio"][data-state="checked"], [role="grid"] button[tabindex="0"]')?.focus();
        }}>
        {noneLabel && (
          <RadioGroup aria-label="Start" value={mode} className={cn("gap-1.5", showCalendar && "mb-3")}
            onValueChange={(v) => { if (v === "none") { setMode("none"); onChange(""); setOpen(false); } else setMode("set"); }}>
            {([["none", noneLabel], ["set", "At a set time"]] as const).map(([v, text]) => (
              <label key={v} className={cn("flex w-full cursor-pointer items-center gap-2.5 rounded-md border px-3 py-2 text-sm font-medium hover:bg-head",
                mode === v ? "border-primary bg-head ring-1 ring-primary" : "border-input")}>
                <RadioGroupItem value={v} />{text}
              </label>
            ))}
          </RadioGroup>
        )}
        <form onSubmit={(e) => { e.preventDefault(); e.stopPropagation(); apply(); }}>
          {showCalendar && <Calendar selected={day} onPick={setDay} />}
          {showCalendar && <div className="mt-3 flex items-end gap-2 border-t border-dashed border-border pt-3">
            <label htmlFor={timeId} className="flex flex-col gap-1 text-[13px] font-medium">Time
              <Input id={timeId} className="w-20 font-mono" inputMode="numeric" value={timeText} aria-invalid={time === null}
                onChange={(e) => setTimeText(e.target.value)} /></label>
            <div className="ml-auto flex gap-1.5">
              {!noneLabel && value !== "" && <Button type="button" variant="ghost" size="sm" onClick={() => { onChange(""); setOpen(false); }}>Clear</Button>}
              <Button type="submit" size="sm" disabled={!day || !time}>Set</Button>
            </div>
          </div>}
          {showCalendar && time === null && <p className="mt-1 mb-0 text-xs text-error" role="alert">Type the time as HH:MM, for example 21:30.</p>}
        </form>
      </PopoverContent>
    </Popover>
  );
}
