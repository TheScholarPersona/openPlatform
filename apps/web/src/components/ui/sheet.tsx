"use client";

import { XIcon } from "lucide-react";
import { Dialog as SheetPrimitive } from "radix-ui";
import * as React from "react";
import { cn } from "@/lib/utils";

// shadcn/ui sheet on Radix Dialog: focus is trapped while open and returns to the opener on close; Esc closes.
const Sheet = SheetPrimitive.Root;
const SheetTitle = SheetPrimitive.Title;
const SheetDescription = SheetPrimitive.Description;

function SheetContent({ className, children, closeLabel, ...props }:
  React.ComponentProps<typeof SheetPrimitive.Content> & { closeLabel: string }) {
  return (
    <SheetPrimitive.Portal>
      <SheetPrimitive.Overlay className="fixed inset-0 z-40 bg-black/50 data-[state=open]:animate-in data-[state=open]:fade-in-0" />
      <SheetPrimitive.Content data-slot="sheet-content"
        className={cn("fixed inset-y-0 right-0 z-50 flex w-full max-w-[760px] flex-col gap-4 overflow-y-auto border-l bg-card p-4 text-card-foreground shadow-2xl data-[state=open]:animate-in data-[state=open]:slide-in-from-right sm:p-6", className)}
        {...props}>
        {children}
        <SheetPrimitive.Close className="absolute top-4 right-4 inline-flex min-h-11 cursor-pointer items-center gap-1 rounded-md border border-secondary bg-secondary px-3 text-secondary-foreground focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-ring">
          <XIcon className="size-4" aria-hidden="true" />{closeLabel}
        </SheetPrimitive.Close>
      </SheetPrimitive.Content>
    </SheetPrimitive.Portal>
  );
}

export { Sheet, SheetContent, SheetDescription, SheetTitle };
