// What a list shows and how to reach the rest. When the service holds more rows than one page,
// this prints "Showing N of TOTAL" (or "Showing 201 to 250 of 250" on a later page) and offers
// Previous and Next buttons, which are ordinary buttons and so reachable with Tab.
import { useEffect } from "react";
import { Button } from "@/components/ui/button";

export interface PageInfo {
  total: number;
  limit: number;
  offset: number;
  count: number;
}

export function pageSummary({ total, offset, count }: Pick<PageInfo, "total" | "offset" | "count">,
                            noun: string): string {
  if (count === 0) return `Showing no ${noun} of ${total}`;
  return offset === 0 ? `Showing ${count} of ${total}` : `Showing ${offset + 1} to ${offset + count} of ${total}`;
}

/** The first row of the last page, for a list that shrank below the page the researcher was on. */
export function lastPageOffset(total: number, limit: number): number {
  return Math.max(0, Math.floor((total - 1) / limit) * limit);
}

export function Pager({ page, noun, label, onOffset }: {
  /** The service's answer for the current page; undefined while the first page loads. */
  page: { total: number; limit: number; offset: number; items: readonly unknown[] } | undefined;
  noun: string;
  label: string;
  onOffset: (offset: number) => void;
}) {
  const stranded = page !== undefined && page.items.length === 0 && page.offset > 0 && page.total > 0;
  useEffect(() => {
    if (stranded && page) onOffset(lastPageOffset(page.total, page.limit));
  }, [stranded, page, onOffset]);
  if (!page || (page.total <= page.limit && page.offset === 0)) return null;
  const { total, limit, offset } = page;
  const count = page.items.length;
  return (
    <nav className="my-2 flex flex-wrap items-center gap-3" aria-label={label}>
      <Button type="button" variant="outline" size="sm" disabled={offset === 0}
        onClick={() => onOffset(Math.max(0, offset - limit))}>Previous page</Button>
      <span role="status" className="text-xs text-muted-foreground">{pageSummary({ total, offset, count }, noun)}</span>
      <Button type="button" variant="outline" size="sm" disabled={offset + limit >= total}
        onClick={() => onOffset(offset + limit)}>Next page</Button>
    </nav>
  );
}
