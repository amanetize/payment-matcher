import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Payment Matcher",
    short_name: "Matcher",
    description: "Match bank credits to the invoices they pay.",
    start_url: "/",
    display: "standalone",
    background_color: "#f4f2ee",
    theme_color: "#1f5e4b",
    icons: [
      { src: "/icon.svg", type: "image/svg+xml", sizes: "any" },
      { src: "/apple-icon.png", type: "image/png", sizes: "180x180" },
    ],
  };
}
