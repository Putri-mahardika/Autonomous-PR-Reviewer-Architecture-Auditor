import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    const api = process.env.API_ORIGIN;
    if (!api) return [];
    return [{
      source: "/api/v1/:path*",
      destination: new URL("/api/v1/:path*", api).toString(),
    }];
  },
};

export default nextConfig;
