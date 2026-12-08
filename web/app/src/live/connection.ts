// What the connection-state display shows (spec section 3): for the service link and for each
// compute target, a tone (which sets the colour), an icon, a text label and a tooltip that says
// what happens next. Colour never carries the meaning alone: every tone has its own icon shape
// and label. SSH and Slurm targets (Plan 3) carry their connection state, which the service
// describes in plain words; remoteLook gives each state its tone, icon and label.
import type { LinkState } from "../api/port";
import type { TargetOut } from "../api/types";
import { formatClock } from "../format/time";

export type Tone = "ok" | "busy" | "warning" | "error";
export type IconName = "check" | "sync" | "alert" | "cross" | "key";

export interface ConnectionView {
  key: string;
  name: string;
  tone: Tone;
  icon: IconName;
  label: string;
  tooltip: string;
}

/** The link between this browser and the service: "connecting" until the first answer. */
export type ServiceLink = LinkState | "connecting";

export function serviceView(link: ServiceLink, lastHeard: number | null, now: number = Date.now()): ConnectionView {
  const since = lastHeard === null ? "" : ` The states shown were last confirmed at ${formatClock(lastHeard, now)}.`;
  switch (link) {
    case "open":
      return { key: "service", name: "Workbench service", tone: "ok", icon: "check", label: "Live",
        tooltip: "This window receives job changes as they happen." };
    case "connecting":
      return { key: "service", name: "Workbench service", tone: "busy", icon: "sync", label: "Connecting",
        tooltip: "The window is opening its link to the workbench service on this computer." };
    case "retrying":
      return { key: "service", name: "Workbench service", tone: "warning", icon: "sync",
        label: "Reconnecting",
        tooltip: "The window lost its link to the workbench service and retries every few seconds. " +
          "Jobs keep running, and no job is marked failed because of this." + since +
          " If the service stopped, start it with qcw service start." };
    case "signed-out":
      return { key: "service", name: "Workbench service", tone: "error", icon: "key", label: "Signed out",
        tooltip: "This browser is not signed in to the workbench. Run qcw open in a terminal to sign " +
          "it in. Jobs keep running in the meantime." };
  }
}

export function targetView(target: TargetOut, link: ServiceLink, lastHeard: number | null,
                           now: number = Date.now()): ConnectionView {
  const name = `Target ${target.name}`;
  if (link !== "open") {
    return { key: target.name, name, tone: "warning", icon: "alert", label: "Unknown",
      tooltip: `The window cannot reach the workbench service, so the state of target ${target.name} ` +
        "is shown as last known" + (lastHeard === null ? "." : `, from ${formatClock(lastHeard, now)}.`) };
  }
  const base = settledTargetView(target);
  // A remote target's state is its connection, which the service reports at once, so a check of
  // whether it can start jobs adds nothing to the chip.
  if (!target.checking || target.connection) return base;
  if (target.checked_at === null) {
    return { key: target.name, name, tone: "busy", icon: "sync", label: "Checking…",
      tooltip: `The workbench has not yet had an answer from target ${target.name} and is checking it now. ` +
        "The state shown here updates when the check ends. Queued jobs wait, and no job is marked failed " +
        "because of this." };
  }
  // The last known state stays on screen, with its own tone and icon, until the check ends.
  return { ...base, label: `${base.label}, checking…`,
    tooltip: `The workbench is checking target ${target.name} now. The state shown is from the check at ` +
      `${formatClock(Date.parse(target.checked_at), now)} and updates here when the check ends; no job ` +
      `is marked failed because of this. ${base.tooltip}` };
}

/** The tone, icon and label of each remote connection state (spec section 3). */
export const REMOTE_LOOK: Record<NonNullable<TargetOut["connection"]>["summary"], [Tone, IconName, string]> = {
  connected: ["ok", "check", "Connected"],
  automation_only: ["warning", "sync", "Automation host only"],
  connecting: ["busy", "sync", "Connecting"],
  waiting_for_you: ["warning", "key", "Login needed"],
  waiting_for_capacity: ["busy", "sync", "Waiting for login pod capacity"],
  disconnected: ["error", "cross", "Disconnected"],
};

function settledTargetView(target: TargetOut): ConnectionView {
  const name = `Target ${target.name}`;
  if (target.connection) {
    const c = target.connection;
    const checked = c.last_checked_at ? ` Jobs were last checked at ${formatClock(Date.parse(c.last_checked_at))}.` : "";
    const [tone, icon, label] = REMOTE_LOOK[c.summary];
    const remote = target.config.remote;
    const guard = target.automation_guard?.outdated && remote
      ? ` The guard script on ${remote.automation?.host ?? remote.host} is outdated, so the workbench cannot read progress there; see Targets and queues.` : "";
    return { key: target.name, name, tone, icon, label,
      tooltip: c.message + checked + guard + " If the connection drops, your jobs keep running there; the workbench checks them again when it reconnects." };
  }
  const load = `${target.running} running and ${target.queued} queued; at most ` +
    `${target.config.max_concurrent} at once.`;
  if (target.available === null) {
    return { key: target.name, name, tone: "warning", icon: "alert", label: "Not checked yet",
      tooltip: `The workbench has not yet checked whether target ${target.name} can start jobs. ` +
        "Queued jobs wait for the check, and no job is marked failed because of this. " + load };
  }
  if (!target.available) {
    const reason = target.unavailable_reason ?? `target ${target.name} cannot be reached`;
    return { key: target.name, name, tone: "error", icon: "cross", label: "Unavailable",
      tooltip: `${reason}. Queued jobs wait, and running jobs keep their last known state until ` +
        "the target can be reached again; no job is marked failed because of this. " + load };
  }
  if (target.config.kind === "stub") {
    return { key: target.name, name, tone: target.running > 0 ? "busy" : "ok",
      icon: target.running > 0 ? "sync" : "check", label: "stand-in values",
      tooltip: `This service runs with the demonstration target, whose results are stand-in values. ${load}` };
  }
  return { key: target.name, name, tone: target.running > 0 ? "busy" : "ok",
    icon: target.running > 0 ? "sync" : "check", label: target.running > 0 ? "Running" : "Ready",
    tooltip: `Target ${target.name} can start jobs. ${load}` };
}
