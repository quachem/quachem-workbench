import { describe, expect, it } from "vitest";
import { nextOpening, parseWindow, windowOpen, windowProblem } from "./windows";

// Local wall-clock times: new Date(year, monthIndex, day, hours, minutes). 2026-11-23 is a Monday.
const monday = (h: number, m = 0) => new Date(2026, 10, 23, h, m);

describe("run windows", () => {
  it("a window within one day is open from its start until just before its end", () => {
    const w = [parseWindow("mon-fri 09:00-17:00")];
    expect(windowOpen(w, monday(9))).toBe(true);
    expect(windowOpen(w, monday(16, 59))).toBe(true);
    expect(windowOpen(w, monday(17))).toBe(false);
  });

  it("a window across midnight stays open until its end the next morning", () => {
    const w = [parseWindow("mon 20:00-07:00")];
    expect(windowOpen(w, monday(21))).toBe(true);
    expect(windowOpen(w, new Date(2026, 10, 24, 6, 59))).toBe(true);
    expect(windowOpen(w, new Date(2026, 10, 24, 7, 0))).toBe(false);
    expect(windowOpen(w, monday(6))).toBe(false);
  });

  it("no run windows means the target may always start jobs", () => {
    expect(windowOpen([], monday(3))).toBe(true);
  });

  it("the next opening of a closed window is its next start", () => {
    const w = [parseWindow("daily 20:00-07:00")];
    expect(nextOpening(w, monday(12))).toEqual(monday(20));
  });

  it("a range of days that wraps past Sunday covers the weekend", () => {
    expect([...parseWindow("fri-mon 10:00-12:00").days].sort()).toEqual([0, 4, 5, 6]);
  });

  it("window text that cannot be read names the expected form", () => {
    expect(windowProblem("weeknights")).toBe(
      "run window 'weeknights' is not of the form '<days> HH:MM-HH:MM', for example " +
      "'mon-fri 20:00-07:00', 'daily 22:00-06:00' or 'sat,sun 00:00-24:00'");
  });

  it("a window that opens and closes at the same time is rejected", () => {
    expect(windowProblem("daily 08:00-08:00")).toBe(
      "run window 'daily 08:00-08:00' opens and closes at the same time");
  });

  it("24:00 is accepted only as a closing time", () => {
    expect(windowProblem("sat,sun 00:00-24:00")).toBeNull();
    expect(windowProblem("sat 24:00-06:00")).toBe("24:00 is not a time of day");
  });
});
