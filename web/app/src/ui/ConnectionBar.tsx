// The always-visible connection-state display (spec section 3): one chip for the link to the
// service and one for each compute target, each with colour, icon, text label and a tooltip that
// opens on hover and on keyboard focus and closes with Escape. The header's lower edge takes the
// colour of the worst state, so a problem is visible from anywhere on the page.
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useId, useState, type ComponentProps } from "react";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { useApi } from "../app/api-context";
import { serviceView, targetView, type ConnectionView, type Tone } from "../live/connection";
import { useLink } from "../live/LiveProvider";
import { Dialog } from "./Dialog";
import { CONNECTION_ICON, TONE_TEXT } from "./icons";

const RANK: Record<Tone, number> = { ok: 0, busy: 1, warning: 2, error: 3 };

export function worstTone(views: readonly ConnectionView[]): Tone {
  return views.reduce<Tone>((worst, v) => (RANK[v.tone] > RANK[worst] ? v.tone : worst), "ok");
}

/** The first state with the worst tone, which the narrow header shows on its own. */
export function worstView(views: readonly ConnectionView[]): ConnectionView | undefined {
  const tone = worstTone(views);
  return views.find((v) => v.tone === tone);
}

/** "Target hpc · Disconnected, and 3 more": the narrow header's one chip, with a count of the others. */
export function summaryText(views: readonly ConnectionView[]): string {
  const worst = worstView(views);
  if (!worst) return "";
  const others = views.length - 1;
  return `${worst.name} · ${worst.label}` + (others > 0 ? `, and ${others} more` : "");
}

/**
 * The chip's link. While its tooltip is open, Radix adds the tooltip's id to the trigger's
 * aria-describedby, beside any description given to it; this link keeps only its own description,
 * so a screen reader reads the explanation once, whether or not the tooltip is open.
 */
function ChipLink({ description, "aria-describedby": _fromTooltip, ...props }:
  ComponentProps<typeof Link> & { description: string; "aria-describedby"?: string }) {
  return <Link {...props} aria-describedby={description} />;
}

function Chip({ view }: { view: ConnectionView }) {
  const Glyph = CONNECTION_ICON[view.icon];
  // The explanation is always in the page for a screen reader, as the chip's one description; the
  // tooltip shows the same text on hover and keyboard focus.
  const description = useId();
  return (
    <>
    <span id={description} className="sr-only">{view.tooltip}</span>
    <Tooltip>
      <TooltipTrigger asChild>
        <ChipLink to="/targets" description={description} data-testid={`connection-${view.key}`} data-tone={view.tone}
          className="relative inline-flex h-7 items-center gap-1.5 rounded-full border border-border bg-surface px-3 text-xs text-text2 no-underline transition-colors hover:border-control hover:bg-head">
          <Glyph aria-hidden="true" className={cn("size-3.5", TONE_TEXT[view.tone])} strokeWidth={2.25} />
          <span className="text-foreground">{view.name}</span>
          {/* Below 1280 px the chip shows the icon and the name only, so the header stays one row; the
              state stays in the chip's accessible name, and its tooltip explains it. */}
          <span aria-hidden="true" className="text-muted-foreground max-xl:hidden">·</span>
          <span className="font-semibold max-xl:sr-only">{" "}{view.label}</span>
        </ChipLink>
      </TooltipTrigger>
      <TooltipContent side="bottom" align="end">{view.tooltip}</TooltipContent>
    </Tooltip>
    </>
  );
}

export function useConnectionViews(): ConnectionView[] {
  const api = useApi();
  const { link, lastHeard } = useLink();
  const targets = useQuery({ queryKey: ["targets"], queryFn: () => api.targets(),
    refetchInterval: 30_000 });
  return [serviceView(link, lastHeard),
    ...(targets.data ?? []).map((t) => targetView(t, link, lastHeard))];
}

export function ConnectionBar({ views }: { views: ConnectionView[] }) {
  return (
    <TooltipProvider>
      <nav className="flex flex-wrap items-center gap-1.5" aria-label="Connection state">
        {views.map((v) => <Chip key={v.key} view={v} />)}
      </nav>
    </TooltipProvider>
  );
}

/**
 * The header's connection state on a narrow screen: one chip for the worst state with a count of
 * the others. A phone has no hover for the tooltips, so the researcher opens the chip to read
 * every state with its explanation.
 */
export function ConnectionSummary({ views }: { views: ConnectionView[] }) {
  const [open, setOpen] = useState(false);
  const worst = worstView(views);
  if (!worst) return null;
  const Glyph = CONNECTION_ICON[worst.icon];
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} aria-haspopup="dialog" data-testid="connection-summary" data-tone={worst.tone}
        className="inline-flex h-7 min-w-0 max-w-full cursor-pointer items-center gap-1.5 rounded-full border border-border bg-surface px-3 text-xs text-text2 transition-colors hover:border-control hover:bg-head">
        <Glyph aria-hidden="true" className={cn("size-3.5 shrink-0", TONE_TEXT[worst.tone])} strokeWidth={2.25} />
        <span className="truncate text-foreground">{summaryText(views)}</span>
      </button>
      {open && (
        <Dialog title="Connection state" size="sm" onClose={() => setOpen(false)}>
          <ul className="flex flex-col gap-3">
            {views.map((v) => {
              const Icon = CONNECTION_ICON[v.icon];
              return (
                <li key={v.key} data-tone={v.tone}>
                  <p className="m-0 flex items-center gap-1.5 font-medium">
                    <Icon aria-hidden="true" className={cn("size-3.5 shrink-0", TONE_TEXT[v.tone])} strokeWidth={2.25} />
                    {v.name} · {v.label}</p>
                  <p className="m-0 mt-0.5 text-sm text-text2">{v.tooltip}</p>
                </li>
              );
            })}
          </ul>
          <p className="mt-4 mb-0"><Link to="/targets" onClick={() => setOpen(false)}>Open Targets and queues</Link></p>
        </Dialog>
      )}
    </>
  );
}
