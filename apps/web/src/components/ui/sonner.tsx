"use client";

import { Toaster as Sonner, type ToasterProps } from "sonner";

/** Confirmations ("Revision 2 published.") as toasts; sonner announces them in a polite live region. */
function Toaster(props: ToasterProps) {
  return (
    <Sonner position="top-center" closeButton
      toastOptions={{ classNames: { toast: "!rounded-lg !border !border-ink !bg-ivory !text-ink !text-base !shadow-lg" } }}
      {...props} />
  );
}

export { Toaster };
