// The workbench's modal dialog, on the browser's own <dialog> element: showModal() makes the
// rest of the page inert, Escape closes it, and the focus returns to the opener when it closes.
import { Maximize2, Minimize2, X } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode, type RefObject } from "react";
import { Button } from "@/components/ui/button";
import { PopoverContainer } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

export interface DialogProps {
  title: ReactNode;
  onClose: () => void;
  children: ReactNode;
  /** Buttons under the body. A function receives `close`, the one way to close the dialog, so
   *  that the focus returns to the element that opened it. */
  actions?: ReactNode | ((close: () => void) => ReactNode);
  maximisable?: boolean;
  resizable?: boolean;
  size?: "sm" | "md" | "lg";
  className?: string;
  /** The element that takes the focus when the dialog opens; without it the browser chooses. */
  initialFocus?: RefObject<HTMLElement | null>;
  /** Names the body as the dialog's description, for a dialog that asks a question. */
  describeBody?: boolean;
  /** The title element, for a caller that moves the focus to it; `titleFocusable` lets it take the focus. */
  titleRef?: RefObject<HTMLHeadingElement | null>;
  titleFocusable?: boolean;
}

const WIDTH = { sm: "w-[min(92vw,520px)]", md: "w-[min(94vw,760px)]", lg: "w-[min(96vw,940px)]" };

export function Dialog({ title, onClose, children, actions, maximisable, resizable, size = "md", className,
  initialFocus, describeBody, titleRef, titleFocusable }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const [element, setElement] = useState<HTMLDialogElement | null>(null);
  const titleId = useId();
  const bodyId = useId();
  const [maximised, setMaximised] = useState(false);
  // True while the effect below is cleaning up. React's StrictMode runs the effect twice in
  // development, and the first cleanup's close() queues a close event that the browser delivers
  // after the second showModal(); that event must not reach onClose.
  const cleaning = useRef(false);
  useEffect(() => {
    const d = ref.current;
    setElement(d);
    cleaning.current = false;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (d && !d.open) d.showModal();
    initialFocus?.current?.focus();
    return () => {
      cleaning.current = true;
      if (d?.open) d.close();
      // The browser returns the focus when close() runs; a dialog removed by its parent has
      // not been through close(), so the focus goes back here if it was lost.
      if (opener?.isConnected && !opener.contains(document.activeElement)) opener.focus();
    };
  }, []);
  const close = () => ref.current?.close();
  return (
    <dialog ref={ref} aria-labelledby={titleId} aria-describedby={describeBody ? bodyId : undefined} data-maximised={String(maximised)}
      onClose={() => { if (!cleaning.current && !ref.current?.open) onClose(); }}
      className={cn("qcw-dialog m-auto flex-col rounded-xl border border-border bg-surface p-6 text-foreground shadow-raised backdrop:bg-[rgb(6_20_22/0.5)] open:flex",
        maximised ? "qcw-dialog-max" : WIDTH[size], resizable && !maximised && "qcw-dialog-resizable", className)}>
      <div className="mb-2 flex items-start gap-2">
        <h2 id={titleId} ref={titleRef} tabIndex={titleFocusable ? -1 : undefined} className="m-0 flex-1 outline-none">{title}</h2>
        {maximisable && (
          <Button type="button" variant="ghost" size="icon" aria-label={maximised ? "Restore" : "Maximise"}
            title={maximised ? "Restore" : "Maximise"} onClick={() => setMaximised(!maximised)}>
            {maximised ? <Minimize2 aria-hidden="true" /> : <Maximize2 aria-hidden="true" />}</Button>
        )}
        <Button type="button" variant="ghost" size="icon" aria-label="Close" title="Close" onClick={close}>
          <X aria-hidden="true" /></Button>
      </div>
      {/* A resizable dialog scrolls when its content is taller than it, so its buttons never cover the content. */}
      <div id={bodyId} className={resizable && !maximised ? "flex-[1_0_auto]" : "min-h-0 flex-1"}><PopoverContainer value={element}>{children}</PopoverContainer></div>
      {actions && <div className="mt-3 flex flex-wrap gap-2">{typeof actions === "function" ? actions(close) : actions}</div>}
    </dialog>
  );
}

export function ConfirmDialog({ title, body, confirm, cancel = "Keep it", tone = "destructive", onConfirm, onClose }: {
  title: string; body: ReactNode; confirm: string; cancel?: string; tone?: "destructive" | "default";
  onConfirm: () => void; onClose: () => void;
}) {
  const safe = useRef<HTMLButtonElement>(null);
  // The confirmation closes the dialog first, so the focus returns to the opener, and then runs
  // the action. onClose follows from the close event, once, for either button.
  return (
    <Dialog title={title} onClose={onClose} size="sm" initialFocus={safe} describeBody actions={(close) => (<>
      <Button ref={safe} type="button" variant="outline" onClick={close}>{cancel}</Button>
      <Button type="button" variant={tone} onClick={() => { close(); onConfirm(); }}>{confirm}</Button>
    </>)}>{body}</Dialog>
  );
}
