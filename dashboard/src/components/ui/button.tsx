import { cva, type VariantProps } from "class-variance-authority";
import { clsx } from "clsx";
import { Slot } from "radix-ui";
import type { ComponentProps } from "react";
import { twMerge } from "tailwind-merge";

const buttonStyles = cva("button", {
  variants: { variant: { primary: "button-primary", secondary: "button-secondary", ghost: "button-ghost" } },
  defaultVariants: { variant: "secondary" },
});

export function Button({ className, variant, asChild, type, ...props }: ComponentProps<"button"> & VariantProps<typeof buttonStyles> & { asChild?: boolean }) {
  const Component = asChild ? Slot.Root : "button";
  return <Component {...(!asChild ? { type: type ?? "button" } : {})} className={twMerge(clsx(buttonStyles({ variant }), className))} {...props} />;
}
