// The icons the workbench uses for connection states, from lucide-react. Each connection tone has
// its own shape, so the state reads without colour (spec section 3).
import { Check, KeyRound, RefreshCw, TriangleAlert, X, type LucideIcon } from "lucide-react";
import type { IconName, Tone } from "../live/connection";

export const CONNECTION_ICON: Record<IconName, LucideIcon> = {
  check: Check, sync: RefreshCw, alert: TriangleAlert, cross: X, key: KeyRound,
};

/** The text colour of each connection tone's icon and the header's lower edge. */
export const TONE_TEXT: Record<Tone, string> = {
  ok: "text-dot-ok", busy: "text-dot-busy", warning: "text-dot-warning", error: "text-dot-error",
};

export const TONE_EDGE: Record<Tone, string> = {
  ok: "border-b-dot-ok", busy: "border-b-dot-busy", warning: "border-b-dot-warning", error: "border-b-dot-error",
};
