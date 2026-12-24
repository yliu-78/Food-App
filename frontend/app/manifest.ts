// The web app manifest: a small JSON file that tells a phone how to install the
// site as an app (name under the icon, the icon itself, colours, and "open
// full-screen without the address bar"). Next.js serves what this function returns
// at /manifest.webmanifest and adds the <link rel="manifest"> tag to every page.
//
// Installable, but NOT offline: there's no service worker (HANDOFF §3), so the
// app still needs a connection, exactly like the website.
// Explainer: docs/learning/pilot-polish.md

import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Food App",
    short_name: "Food App", // shown under the home-screen icon: keep it short
    description: "AI recipe assistant",
    start_url: "/", // what opens when the icon is tapped
    display: "standalone", // own window, no browser address bar
    background_color: "#ffffff", // splash screen while the app loads
    theme_color: "#ffffff", // Android status bar colour
    icons: [
      // Files in frontend/public/ are served from the site root.
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      // "maskable": Android may crop it to a circle or squircle. The drawing sits
      // in the middle, so the same file works.
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
