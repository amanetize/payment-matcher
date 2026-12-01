import type { MetadataRoute } from "next";

export default function sitemap(): MetadataRoute.Sitemap {
  return [
    { url: "https://payment-matcher-six.vercel.app/", changeFrequency: "monthly", priority: 1 },
    { url: "https://payment-matcher-six.vercel.app/eval", changeFrequency: "monthly", priority: 0.6 },
  ];
}
