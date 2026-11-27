// Run windows of a compute target, in the same form the service reads (Plan 2a,
// jobs/windows.py): "<days> HH:MM-HH:MM", where the listed days are the days a window opens.
// The service checks every window again; this copy gives the researcher feedback while typing
// and lets the mock API hold jobs the way the service does.

export const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;
export const WINDOW_FORM =
  "'<days> HH:MM-HH:MM', for example 'mon-fri 20:00-07:00', 'daily 22:00-06:00' or " +
  "'sat,sun 00:00-24:00'";
const PATTERN = /^\s*([a-z,-]+)\s+(\d{2}:\d{2})-(\d{2}:\d{2})\s*$/;

export interface RunWindow {
  text: string;
  days: ReadonlySet<number>; // Monday is 0
  start: number; // minutes after midnight, 0 to 1439
  end: number; // minutes after midnight, 1 to 1440
}

export class WindowError extends Error {}

function minutes(text: string, allow24: boolean): number {
  const hours = Number(text.slice(0, 2));
  const mins = Number(text.slice(3));
  if (mins > 59 || hours > 24 || (hours === 24 && (mins !== 0 || !allow24))) {
    throw new WindowError(`${text} is not a time of day`);
  }
  return hours * 60 + mins;
}

function days(text: string): Set<number> {
  if (text === "daily") {
    return new Set([0, 1, 2, 3, 4, 5, 6]);
  }
  const out = new Set<number>();
  for (const part of text.split(",")) {
    const [first, last] = part.split("-");
    const a = DAYS.indexOf(first as (typeof DAYS)[number]);
    const b = last === undefined ? a : DAYS.indexOf(last as (typeof DAYS)[number]);
    if (a < 0 || b < 0) {
      throw new WindowError(`'${part}' is not a day or a range of days such as mon-fri`);
    }
    if (a <= b) {
      for (let d = a; d <= b; d++) out.add(d);
    } else {
      for (let d = a; d < 7; d++) out.add(d);
      for (let d = 0; d <= b; d++) out.add(d);
    }
  }
  return out;
}

export function parseWindow(text: string): RunWindow {
  const match = PATTERN.exec(text.toLowerCase());
  if (!match) {
    throw new WindowError(`run window '${text}' is not of the form ${WINDOW_FORM}`);
  }
  const start = minutes(match[2]!, false);
  const end = minutes(match[3]!, true);
  if (start === end) {
    throw new WindowError(`run window '${text}' opens and closes at the same time`);
  }
  return { text: text.trim(), days: days(match[1]!), start, end };
}

/** The problem with a window's text, or null when the service will accept it. */
export function windowProblem(text: string): string | null {
  try {
    parseWindow(text);
    return null;
  } catch (error) {
    return (error as Error).message;
  }
}

function weekday(date: Date): number {
  return (date.getDay() + 6) % 7; // JavaScript's Sunday is 0; the service's Monday is 0
}

/** Whether a target with these windows may start a job at `moment`, in local time. */
export function windowOpen(windows: readonly RunWindow[], moment: Date): boolean {
  if (windows.length === 0) {
    return true;
  }
  const minute = moment.getHours() * 60 + moment.getMinutes();
  const day = weekday(moment);
  return windows.some((w) => {
    if (w.start < w.end) {
      return w.days.has(day) && w.start <= minute && minute < w.end;
    }
    return (w.days.has(day) && minute >= w.start) || (w.days.has((day + 6) % 7) && minute < w.end);
  });
}

/** The next time after `moment` at which a window opens; null when one is open or none is set. */
export function nextOpening(windows: readonly RunWindow[], moment: Date): Date | null {
  if (windows.length === 0 || windowOpen(windows, moment)) {
    return null;
  }
  let best: Date | null = null;
  for (let offset = 0; offset < 8; offset++) {
    const day = new Date(moment.getFullYear(), moment.getMonth(), moment.getDate() + offset);
    for (const w of windows) {
      if (!w.days.has(weekday(day))) continue;
      const opens = new Date(day.getFullYear(), day.getMonth(), day.getDate(),
        Math.floor(w.start / 60), w.start % 60);
      if (opens > moment && (best === null || opens < best)) best = opens;
    }
  }
  return best;
}
