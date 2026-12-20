import type { Metadata, Viewport } from "next";
import { AppHeader } from "../components/AppHeader";
import { ServiceWorker } from "../components/ServiceWorker";
import { Toaster } from "../components/ui/sonner";
import { SessionProvider } from "../lib/session";
import "./globals.css";

export const metadata: Metadata = {
  title: "EVENTFLOW",
  description: "Live event control",
  manifest: "/manifest.webmanifest",
};

export const viewport: Viewport = { themeColor: "#102723", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <SessionProvider>
          <AppHeader />
          <main>{children}</main>
        </SessionProvider>
        <Toaster />
        <ServiceWorker />
      </body>
    </html>
  );
}
