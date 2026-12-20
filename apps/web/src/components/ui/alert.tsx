import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";
import { cn } from "@/lib/utils";

const alertVariants = cva(
  "flex w-full flex-wrap items-center gap-2 rounded-lg border border-l-4 bg-card px-4 py-3 text-card-foreground [&>svg]:size-5 [&>svg]:shrink-0",
  {
    variants: {
      variant: {
        default: "border-l-gold",
        destructive: "border-l-destructive",
        info: "border-l-mint",
      },
    },
    defaultVariants: { variant: "default" },
  },
);

/** Inline message. Pass role="alert" only where it must interrupt (errors, blockers). */
function Alert({ className, variant, ...props }: React.ComponentProps<"div"> & VariantProps<typeof alertVariants>) {
  return <div data-slot="alert" className={cn(alertVariants({ variant }), className)} {...props} />;
}

export { Alert };
