// shadcn/ui's Popover on Radix, in the workbench's look: a soft raised surface. The root is always
// non-modal, because Radix's modal popover locks scrolling with react-remove-scroll, which adds a
// <style> element at run time that the page policy (style-src 'self') refuses; components.test.ts
// checks that this file keeps modal off.
import * as React from "react";
import * as PopoverPrimitive from "@radix-ui/react-popover";
import { cn } from "@/lib/utils";

function Popover(props: Omit<React.ComponentProps<typeof PopoverPrimitive.Root>, "modal">) {
  return <PopoverPrimitive.Root data-slot="popover" {...props} modal={false} />;
}

function PopoverTrigger(props: React.ComponentProps<typeof PopoverPrimitive.Trigger>) {
  return <PopoverPrimitive.Trigger data-slot="popover-trigger" {...props} />;
}

function PopoverAnchor(props: React.ComponentProps<typeof PopoverPrimitive.Anchor>) {
  return <PopoverPrimitive.Anchor data-slot="popover-anchor" {...props} />;
}

/** The element popovers render into, when it is not the page: a modal <dialog> makes everything outside it inert. */
const PopoverContainer = React.createContext<HTMLElement | null>(null);

function PopoverContent({ className, align = "center", sideOffset = 6, collisionPadding = 8, ...props }:
  React.ComponentProps<typeof PopoverPrimitive.Content>) {
  return (
    <PopoverPrimitive.Portal container={React.useContext(PopoverContainer)}>
      <PopoverPrimitive.Content data-slot="popover-content" align={align} sideOffset={sideOffset} collisionPadding={collisionPadding}
        className={cn("z-50 rounded-xl border border-border bg-surface p-3 text-sm text-foreground shadow-raised outline-none", className)}
        {...props} />
    </PopoverPrimitive.Portal>
  );
}

export { Popover, PopoverAnchor, PopoverContainer, PopoverContent, PopoverTrigger };
