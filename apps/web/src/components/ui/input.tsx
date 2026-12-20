import * as React from "react";
import { cn } from "@/lib/utils";

const field = "min-h-11 w-full min-w-0 rounded-md border border-input bg-white px-3 py-2 text-base text-ink placeholder:text-muted-foreground focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:cursor-not-allowed disabled:opacity-55";

function Input({ className, type, ...props }: React.ComponentProps<"input">) {
  return <input type={type} data-slot="input" className={cn(field, className)} {...props} />;
}

function Textarea({ className, ...props }: React.ComponentProps<"textarea">) {
  return <textarea data-slot="textarea" className={cn(field, "min-h-24 font-mono text-sm", className)} {...props} />;
}

/** Native select (shadcn "native-select"): keeps platform pickers on phones and works with every input method. */
function NativeSelect({ className, ...props }: React.ComponentProps<"select">) {
  return <select data-slot="native-select" className={cn(field, "w-auto cursor-pointer pr-8", className)} {...props} />;
}

export { Input, NativeSelect, Textarea };
