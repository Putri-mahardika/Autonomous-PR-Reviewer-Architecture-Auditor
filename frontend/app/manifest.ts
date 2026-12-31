import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/",
    name: "Putri PR Reviewer",
    short_name: "PR Reviewer",
    description: "Review GitHub pull requests and track architecture findings.",
    start_url: "/dashboard",
    scope: "/",
    display: "standalone",
    background_color: "#09090b",
    theme_color: "#09090b",
    icons: [
      { src: "/pr-192.png", sizes: "192x192", type: "image/png" },
      { src: "/pr-512.png", sizes: "512x512", type: "image/png" },
      { src: "/pr-maskable.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
