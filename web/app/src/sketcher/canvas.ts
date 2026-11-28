/**
 * Whether an event's target is inside Ketcher's drawing canvas (ketcher-react 3.21 marks it with
 * data-testid="ketcher-canvas"). Only there does the middle button pan; in the toolbars and in the
 * text fields it keeps its own meaning, such as pasting the selection on Linux.
 */
export function isInsideCanvas(target: EventTarget | null): boolean {
  return target instanceof Element && target.closest('[data-testid="ketcher-canvas"]') !== null;
}
