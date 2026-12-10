import type { MetadataRoute } from "next";

/**
 * Installable PWA manifest (docs/PWA.md). Android uses name, icons, background_color and
 * theme_color for the splash screen and the standalone window.
 */
export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: "MealMind",
    short_name: "MealMind",
    description:
      "Find where to eat around the University of Dhaka by budget, walking distance and student ratings.",
    lang: "en",
    dir: "ltr",
    start_url: "/?source=pwa",
    scope: "/",
    display: "standalone",
    display_override: ["standalone", "minimal-ui"],
    orientation: "any",
    background_color: "#0d3b31",
    theme_color: "#f4f9f7",
    categories: ["food", "education", "lifestyle"],
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      {
        src: "/icons/icon-maskable-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
      { src: "/icons/icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any" },
    ],
    shortcuts: [
      {
        name: "Explore places",
        short_name: "Explore",
        url: "/places?source=pwa-shortcut",
        icons: [{ src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" }],
      },
      {
        name: "Recommended for you",
        short_name: "For you",
        url: "/recommendations?source=pwa-shortcut",
        icons: [{ src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" }],
      },
    ],
  };
}
