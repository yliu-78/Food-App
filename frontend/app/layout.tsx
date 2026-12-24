// The root layout: the <html>/<body> shell wrapped around EVERY page.
// Next.js calls it with the current page as `children`. Runs on the server only
// (no "use client"), so it's plain HTML with no interactivity.

import type { Metadata, Viewport } from "next";
import "./globals.css";

// Becomes the <title> and <meta name="description"> tags.
export const metadata: Metadata = {
  title: "Food App",
  description: "AI recipe assistant",
  // iPhone: Safari ignores most of the manifest (app/manifest.ts). These become
  // <meta name="apple-mobile-web-app-..."> tags: open full-screen from the home
  // screen, with this name, and this icon (from frontend/public/).
  appleWebApp: { capable: true, title: "Food App", statusBarStyle: "default" },
  icons: { apple: "/apple-touch-icon.png" },
};

// The browser's own colours: the address/status bar on phones. Next.js keeps it
// in a separate export from `metadata`.
export const viewport: Viewport = {
  themeColor: "#ffffff",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-white text-neutral-900 antialiased">{children}</body>
    </html>
  );
}
