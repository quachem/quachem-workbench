// The settings of one section of the New job form left at provisional defaults, as one quiet line
// with the list behind a disclosure. It is information about the defaults, not a problem with the
// form, so only the small marker carries the warning colour.
import type { LeftInPlace } from "./MethodPicker";
import { TableScroll } from "../ui/TableScroll";

/** "1 setting uses a provisional default …" or "N settings use provisional defaults …". */
export function provisionalCount(n: number): string {
  return n === 1 ? "1 setting uses a provisional default until a chemist has reviewed it."
    : `${n} settings use provisional defaults until a chemist has reviewed them.`;
}

export function ProvisionalDefaults({ id, items, caption }: { id: string; items: readonly LeftInPlace[]; caption: string }) {
  if (items.length === 0) return null;
  return (
    <div id={id} data-provisional-defaults className="mt-3 rounded-md border border-border bg-head px-3 py-2 text-xs text-muted-foreground">
      <p className="m-0 flex items-baseline gap-2">
        <span aria-hidden="true" className="inline-block size-2 shrink-0 translate-y-[-1px] rounded-full bg-dot-warning" />
        {provisionalCount(items.length)}
      </p>
      <details className="mt-1">
        <summary className="w-fit text-text2 underline underline-offset-2">Show them</summary>
        <TableScroll>
          <table className="rows mt-2 bg-surface">
            <caption className="sr-only">{caption}</caption>
            <thead><tr><th scope="col">Setting</th><th scope="col">Source</th></tr></thead>
            <tbody>
              {items.map((l) => (
                <tr key={l.name}><td className="align-top font-medium whitespace-nowrap text-foreground">{l.name.charAt(0).toUpperCase() + l.name.slice(1)}</td>
                  <td className="align-top">{l.source}</td></tr>
              ))}
            </tbody>
          </table>
        </TableScroll>
      </details>
    </div>
  );
}
