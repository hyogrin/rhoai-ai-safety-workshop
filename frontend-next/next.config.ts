import type { NextConfig } from "next";

const apiOrigin = process.env.WORKSHOP_API_ORIGIN;

const nextConfig: NextConfig = {
  devIndicators: false,
  output: apiOrigin ? "standalone" : undefined,
  async rewrites() {
    return [
      {
        source: "/api/v1/workshop/:path*",
        destination: `${apiOrigin ?? "http://127.0.0.1:7001"}/api/v1/workshop/:path*`,
      },
    ];
  },
};

export default nextConfig;
