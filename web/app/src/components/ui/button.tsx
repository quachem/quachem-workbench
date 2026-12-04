import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import * as Slot from "@radix-ui/react-slot";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex shrink-0 items-center justify-center gap-2 rounded-md text-[13px] font-medium whitespace-nowrap no-underline select-none transition-[color,background-color,border-color,box-shadow,translate] duration-150 enabled:active:translate-y-px outline-none focus-visible:outline-2 focus-visible:outline-solid focus-visible:outline-offset-2 focus-visible:outline-ring cursor-pointer disabled:cursor-not-allowed disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  {
    variants: {
      variant: {
        // The one strong action on a screen: the solid accent with a faint top highlight.
        default: "bg-primary font-semibold text-primary-foreground shadow-primary hover:bg-primary/90 active:bg-primary/85 active:shadow-none",
        // Red text on the error fill; the border darkens under the pointer.
        destructive: "border border-error/35 bg-error-bg text-error shadow-control hover:border-error active:shadow-none",
        // Secondary: a soft fill with a hairline edge and a faint shadow. Its text label identifies it
        // (4.5:1 on the fill, tokens.test.ts), so it needs no 3:1 border.
        outline: "border border-border bg-button text-foreground shadow-control hover:bg-button-hover active:bg-button-hover active:shadow-none",
        secondary: "border border-border bg-button text-foreground shadow-control hover:bg-button-hover active:bg-button-hover active:shadow-none",
        // A way to start, such as the molecule sources: the accent on its tint, with an icon.
        source: "border border-brand/25 bg-brand-tint text-brand hover:border-brand/60 active:shadow-none",
        ghost: "text-text2 hover:bg-button hover:text-foreground active:bg-button-hover",
        link: "text-brand underline-offset-4 hover:underline",
      },
      size: {
        default: "h-9 px-4 has-[>svg]:px-3.5",
        sm: "h-8 gap-1.5 px-3 text-xs has-[>svg]:px-2.5",
        icon: "size-9",
        "icon-sm": "size-7 rounded-md [&_svg]:size-3.5",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

function Button({ className, variant = "default", size = "default", asChild = false, ...props }:
  React.ComponentProps<"button"> & VariantProps<typeof buttonVariants> & { asChild?: boolean }) {
  const Comp = asChild ? Slot.Root : "button";
  return <Comp data-slot="button" data-variant={variant} data-size={size}
    className={cn(buttonVariants({ variant, size, className }))} {...props} />;
}

export { Button, buttonVariants };
