// The path to the page the researcher is on: Projects > project > job set > job. Each level
// links to its page; the last item is the current page and is not a link.
import { Fragment } from "react";

export interface Crumb {
  label: string;
  /** A `#/...` address; leave it out for the current page. */
  to?: string;
}

export function Breadcrumbs({ items }: { items: Crumb[] }) {
  return (
    <nav aria-label="Breadcrumbs" className="mb-3 text-[13px] text-muted-foreground">
      <ol className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
        {items.map((item, i) => (
          <Fragment key={`${i}-${item.label}`}>
            {i > 0 && <li aria-hidden="true" className="select-none">›</li>}
            <li className="min-w-0 break-words">
              {item.to !== undefined
                ? <a href={item.to}>{item.label}</a>
                : <span aria-current="page" className="font-medium text-foreground">{item.label}</span>}
            </li>
          </Fragment>
        ))}
      </ol>
    </nav>
  );
}
