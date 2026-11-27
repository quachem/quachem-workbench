import { describe, expect, it } from "vitest";
import { formatAgo, formatClock, formatDuration, formatLocal, fromLocalInput, toLocalInput } from "./time";

describe("times", () => {
  it("shows a time in local time in the service's own form", () => {
    expect(formatLocal(new Date(2026, 10, 24, 20, 0).toISOString())).toBe("2026-11-24 20:00");
  });
  it("turns a datetime-local value into UTC and back", () => {
    const iso = fromLocalInput("2026-11-24T20:30");
    expect(iso).toBe(new Date(2026, 10, 24, 20, 30).toISOString().replace(".000Z", "Z"));
    expect(toLocalInput(iso)).toBe("2026-11-24T20:30");
  });
  it("says how long ago a job was last confirmed", () => {
    const now = Date.parse("2026-11-24T09:00:00Z");
    expect(formatAgo("2026-11-24T08:59:30Z", now)).toBe("just now");
    expect(formatAgo("2026-11-24T08:56:00Z", now)).toBe("4 min ago");
    expect(formatAgo("2026-11-24T06:00:00Z", now)).toBe("3 h ago");
  });
  it("writes a run time in minutes and seconds", () => {
    expect(formatDuration("2026-11-24T02:00:00Z", "2026-11-24T02:03:12Z")).toBe("3 min 12 s");
  });
});

describe("the last-heard clock", () => {
  const now = new Date(2026, 10, 25, 20, 0, 5).getTime();
  it("shows only the time for a moment on the current day", () => {
    expect(formatClock(new Date(2026, 10, 25, 9, 3, 4).getTime(), now)).toBe("09:03:04");
  });
  it("shows the date with the time for a moment on another day", () => {
    expect(formatClock(new Date(2026, 10, 24, 23, 59, 1).getTime(), now)).toBe("2026-11-24 23:59:01");
  });
});
