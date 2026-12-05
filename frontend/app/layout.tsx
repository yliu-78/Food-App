// The root layout: the <html>/<body> shell wrapped around EVERY page.
// Next.js calls it with the current page as `children`. Runs on the server only
// (no "use client"), so it's plain HTML with no interactivity.

import type { Metadata } from "next";
import "./globals.css";

// Becomes the <title> and <meta name="description"> tags.
export const metadata: Metadata = {
  title: "Food App",
  description: "AI recipe assistant",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-white text-neutral-900 antialiased">{children}</body>
    </html>
  );
}
