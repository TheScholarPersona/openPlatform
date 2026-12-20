import type { Metadata, Viewport } from "next";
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
      <body>{children}</body>
    </html>
  );
}
