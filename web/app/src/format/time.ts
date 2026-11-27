// Times in the interface: the service sends ISO 8601 times with an offset, and the interface
// shows them in the computer's local time, as the service's own hold messages do.

const pad = (n: number) => n.toString().padStart(2, "0");

/** "2026-11-24 20:00", local time. */
export function formatLocal(iso: string): string {
  const d = new Date(iso);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** "20:00:05", local time; "2026-11-24 20:00:05" when the time is not on the current day. */
export function formatClock(ms: number, now: number = Date.now()): string {
  const d = new Date(ms);
  const time = `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  const today = new Date(now);
  const sameDay = d.getFullYear() === today.getFullYear() && d.getMonth() === today.getMonth() &&
    d.getDate() === today.getDate();
  return sameDay ? time : `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${time}`;
}

/** "just now", "4 min ago", "3 h ago" or "2 days ago". */
export function formatAgo(iso: string, now: number): string {
  const seconds = Math.max(0, Math.round((now - Date.parse(iso)) / 1000));
  if (seconds < 45) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 36) return `${hours} h ago`;
  return `${Math.round(hours / 24)} days ago`;
}

/** The value of an <input type="datetime-local"> for an ISO time, in local time. */
export function toLocalInput(iso: string): string {
  return formatLocal(iso).replace(" ", "T");
}

/** An ISO time (UTC) for the value of an <input type="datetime-local">, read as local time. */
export function fromLocalInput(value: string): string {
  const [date, time] = value.split("T");
  const [y, m, d] = date!.split("-").map(Number);
  const [hh, mm] = time!.split(":").map(Number);
  return new Date(y!, m! - 1, d!, hh!, mm!).toISOString().replace(".000Z", "Z");
}

/** The duration between two ISO times, such as "3 min 12 s". */
export function formatDuration(fromIso: string, toIso: string): string {
  const s = Math.max(0, Math.round((Date.parse(toIso) - Date.parse(fromIso)) / 1000));
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min ${s % 60} s`;
  return `${Math.floor(m / 60)} h ${m % 60} min`;
}
