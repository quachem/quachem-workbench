// The workbench's modal dialog, on the browser's own <dialog> element: showModal() makes the
// rest of the page inert, Escape closes it, and the focus returns to the opener when it closes.
import { Maximize2, Minimize2, X } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export interface DialogProps {
  title: ReactNode;
  onClose: () => void;
  children: ReactNode;
  actions?: ReactNode;
  maximisable?: boolean;
  resizable?: boolean;
  size?: "sm" | "md" | "lg";
  className?: string;
}

const WIDTH = { sm: "w-[min(92vw,520px)]", md: "w-[min(94vw,760px)]", lg: "w-[min(96vw,940px)]" };

export function Dialog({ title, onClose, children, actions, maximisable, resizable, size = "md", className }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [maximised, setMaximised] = useState(false);
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
    return () => { if (d?.open) d.close(); };
  }, []);
  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby={titleId} data-maximised={String(maximised)}
      className={cn("qcw-dialog m-auto flex-col rounded-lg border border-input bg-surface p-5 text-foreground shadow-xl backdrop:bg-[rgb(0_0_0/0.45)] open:flex",
        maximised ? "qcw-dialog-max" : WIDTH[size], resizable && !maximised && "qcw-dialog-resizable", className)}>
      <div className="mb-2 flex items-start gap-2">
        <h2 id={titleId} className="m-0 flex-1">{title}</h2>
        {maximisable && (
          <Button type="button" variant="ghost" size="icon" aria-label={maximised ? "Restore" : "Maximise"}
            title={maximised ? "Restore" : "Maximise"} onClick={() => setMaximised(!maximised)}>
            {maximised ? <Minimize2 aria-hidden="true" /> : <Maximize2 aria-hidden="true" />}</Button>
        )}
        <Button type="button" variant="ghost" size="icon" aria-label="Close" title="Close" onClick={() => ref.current?.close()}>
          <X aria-hidden="true" /></Button>
      </div>
      <div className="min-h-0 flex-1">{children}</div>
      {actions && <div className="mt-3 flex flex-wrap gap-2">{actions}</div>}
    </dialog>
  );
}

export function ConfirmDialog({ title, body, confirm, cancel = "Keep it", tone = "destructive", onConfirm, onClose }: {
  title: string; body: ReactNode; confirm: string; cancel?: string; tone?: "destructive" | "default";
  onConfirm: () => void; onClose: () => void;
}) {
  const safe = useRef<HTMLButtonElement>(null);
  useEffect(() => { safe.current?.focus(); }, []);
  return (
    <Dialog title={title} onClose={onClose} size="sm" actions={<>
      <Button ref={safe} type="button" variant="outline" onClick={onClose}>{cancel}</Button>
      <Button type="button" variant={tone} onClick={() => { onConfirm(); onClose(); }}>{confirm}</Button>
    </>}>{body}</Dialog>
  );
}
