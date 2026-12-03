// A table whose rows the researcher moves through with the arrow keys, Home and End, and opens
// with Enter or one click. One row is in the tab order at a time (a roving tab index), so Tab
// leaves the table in one step. The first cell is a link to the row's page when `rowHref` is given.
// Rows can form a two-level outline (`level` and `expandable`). The table is then a treegrid: each
// row carries aria-level, aria-setsize and aria-posinset, a row with rows under it carries
// aria-expanded and a chevron button, Right and Left expand and collapse it, and Left on a row
// under it moves to it. The focus stays on whole rows in either form.
import { ChevronRight } from "lucide-react";
import { useRef, useState, type KeyboardEvent, type MouseEvent, type ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface Column<T> {
  header: string;
  cell: (row: T) => ReactNode;
  className?: string;
  /**
   * For a column of long text: the cell stays on one line with an ellipsis, and this text is its
   * title. The whole text stays in the cell, so a screen reader reads it in full; the page that
   * Enter opens shows it in full too.
   */
  fullText?: (row: T) => string;
}

const INTERACTIVE = "a, button, input, select, textarea, summary, label";

function openOnClick<T>(row: T, onOpen: ((row: T) => void) | undefined) {
  return (event: MouseEvent<HTMLTableRowElement>) => {
    if (!onOpen || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if ((event.target as Element).closest(INTERACTIVE)) return; // the element handles its own click
    const selection = window.getSelection();
    if (selection && !selection.isCollapsed && selection.toString() !== "") return; // selecting text
    onOpen(row);
  };
}

export interface Expansion {
  open: boolean;
  toggle: () => void;
  /** The chevron button's name, such as "Show the jobs of C2H4O isomers". */
  label: string;
}

export function RowTable<T>({ rows, columns, rowKey, onOpen, rowHref, level, expandable, onKey, label, empty }: {
  rows: readonly T[];
  columns: Column<T>[];
  rowKey: (row: T) => string;
  onOpen?: (row: T) => void;
  /** The `#/...` address of a row's page: the first cell becomes a link to it (a middle click opens a new tab). */
  rowHref?: (row: T) => string;
  /** A row's depth, 1 or 2, given to it as aria-level; a row at level 2 is indented. */
  level?: (row: T) => number;
  /** For a row with rows under it: whether they show, how to show or hide them, and the chevron's label. */
  expandable?: (row: T) => Expansion | null;
  /** Extra keys on a row, such as Alt+Up to move a queued job; return true when handled. */
  onKey?: (row: T, event: KeyboardEvent<HTMLTableRowElement>) => boolean;
  label: string;
  empty: string;
}) {
  // The row in the tab order, by its key, so it stays the same row when rows are added above it
  // or a set's jobs are shown or hidden.
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const body = useRef<HTMLTableSectionElement>(null);
  const focusRow = (index: number) => {
    const clamped = Math.max(0, Math.min(rows.length - 1, index));
    setActiveKey(rowKey(rows[clamped]!));
    (body.current?.children[clamped] as HTMLElement | undefined)?.focus();
  };
  const keyDown = (row: T, index: number, event: KeyboardEvent<HTMLTableRowElement>) => {
    // A key pressed on a control inside the row belongs to that control.
    if (event.target !== event.currentTarget && (event.target as Element).closest(INTERACTIVE)) return;
    if (onKey?.(row, event)) {
      event.preventDefault();
      return;
    }
    const expansion = expandable?.(row);
    if (expansion && !event.altKey && ((event.key === "ArrowRight" && !expansion.open) ||
        (event.key === "ArrowLeft" && expansion.open))) {
      event.preventDefault();
      expansion.toggle();
      return;
    }
    const depth = level?.(row) ?? 1;
    if (event.key === "ArrowLeft" && depth > 1 && !event.altKey) {
      event.preventDefault();
      let parent = index - 1;
      while (parent > 0 && (level?.(rows[parent]!) ?? 1) >= depth) parent -= 1;
      focusRow(parent);
      return;
    }
    const moves: Record<string, number> = { ArrowDown: index + 1, ArrowUp: index - 1, Home: 0,
      End: rows.length - 1 };
    if (event.key in moves && !event.altKey) {
      event.preventDefault();
      focusRow(moves[event.key]!);
    } else if (event.key === "Enter" && onOpen) {
      event.preventDefault();
      onOpen(row);
    }
  };
  if (rows.length === 0) return <p className="text-muted-foreground">{empty}</p>;
  const keys = rows.map(rowKey);
  const current = Math.max(0, activeKey === null ? 0 : keys.indexOf(activeKey));
  const outline = level !== undefined || expandable !== undefined;
  const depths = outline ? rows.map((row) => level?.(row) ?? 1) : [];
  // aria-setsize and aria-posinset: each row's place among the rows of its level under the same parent.
  const sets = depths.map((depth, i) => {
    let start = i;
    while (start > 0 && depths[start - 1]! >= depth) start -= 1;
    let end = i;
    while (end < depths.length - 1 && depths[end + 1]! >= depth) end += 1;
    const peers = depths.slice(start, end + 1).map((d, j) => [d, start + j] as const).filter(([d]) => d === depth);
    return { size: peers.length, pos: peers.findIndex(([, j]) => j === i) + 1 };
  });
  // The class names depend only on the columns, so they are joined once per render, not once per
  // cell: a page of 200 jobs has 1,200 cells.
  const rowClass = cn("h-10 border-t border-row-line text-text2 outline-none transition-colors duration-100 hover:bg-head",
    "focus:bg-brand-tint focus:shadow-[inset_3px_0_0_var(--accent)]", onOpen && "cursor-pointer");
  const cellClass = columns.map((c, i) => cn("px-3.5 py-1.5 align-middle whitespace-nowrap", i === 0 && "font-medium text-foreground",
    c.fullText && "max-w-0 w-1/3", c.className));
  return (
    <div className="overflow-x-auto rounded-xl border border-border bg-surface shadow-card">
      <table className="w-full border-collapse text-[13px]" aria-label={label} role={outline ? "treegrid" : undefined}>
        <thead>
          <tr className="h-9 border-b border-border bg-head">
            {columns.map((c) => (
              <th key={c.header} scope="col"
                className={cn("px-3.5 text-left text-xs [&.num]:text-right font-medium whitespace-nowrap text-head-foreground", c.className)}>
                {c.header}</th>
            ))}
          </tr>
        </thead>
        <tbody ref={body}>
          {rows.map((row, index) => {
            const expansion = outline ? expandable?.(row) ?? null : null;
            return (
            <tr key={keys[index]} tabIndex={index === current ? 0 : -1}
              className={rowClass}
              {...(outline ? { "aria-level": depths[index], "aria-setsize": sets[index]!.size,
                "aria-posinset": sets[index]!.pos, "aria-expanded": expansion ? expansion.open : undefined } : {})}
              onFocus={() => setActiveKey(keys[index]!)} onKeyDown={(e) => keyDown(row, index, e)}
              onClick={openOnClick(row, onOpen)}>
              {columns.map((c, i) => (
                <td key={c.header} className={cellClass[i]} role={outline ? "gridcell" : undefined}>
                  {i === 0 && outline
                    ? <Outline depth={depths[index]!} expansion={expansion}>
                      {cellContent(c, row, rowHref ? rowHref(row) : undefined)}</Outline>
                    : cellContent(c, row, i === 0 && rowHref ? rowHref(row) : undefined)}
                </td>
              ))}
            </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** The first cell of an outline row: indented by depth, with the chevron of a row that expands. */
function Outline({ depth, expansion, children }: { depth: number; expansion: Expansion | null; children: ReactNode }) {
  return (
    <span className={cn("flex min-w-0 items-center gap-1", depth > 1 && "pl-7")}>
      {expansion ? (
        <button type="button" tabIndex={-1} aria-label={expansion.label}
          onClick={(event) => {
            // The row keeps the focus, so Right, Left and the arrows go on working after a click.
            const row = event.currentTarget.closest("tr");
            expansion.toggle();
            row?.focus();
          }}
          className="inline-flex size-6 shrink-0 cursor-pointer items-center justify-center rounded border-0 bg-transparent p-0 text-muted-foreground hover:bg-brand-tint hover:text-foreground">
          <ChevronRight aria-hidden="true" className={cn("size-4 transition-transform", expansion.open && "rotate-90")} />
        </button>
      ) : depth === 1 && <span aria-hidden="true" className="size-6 shrink-0" />}
      <span className="min-w-0 flex-1">{children}</span>
    </span>
  );
}

function cellContent<T>(column: Column<T>, row: T, href: string | undefined): ReactNode {
  const content = href === undefined ? column.cell(row) : (
    <a href={href} tabIndex={-1}
      className="font-medium text-foreground underline decoration-border underline-offset-2 hover:decoration-current">
      {column.cell(row)}</a>);
  return column.fullText ? <span className="block truncate" title={column.fullText(row)}>{content}</span> : content;
}
