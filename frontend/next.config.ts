import type { NextConfig } from "next";

const config: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  experimental: { proxyClientMaxBodySize: "51mb" },
  async redirects() {
    return [{ source: "/", has: [{ type: "query", key: "document" }], destination: "/workspace", permanent: false }];
  },
  async rewrites() {
    // Vercel Services routes public requests to the frontend service. Its API
    // Route Handler uses the BACKEND_URL binding at runtime. Local and Compose
    // development keep the direct backend rewrite.
    if (process.env.VERCEL) return [];
    const backend = (process.env.BACKEND_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
    return [{ source: "/api/v1/:path*", destination: `${backend}/api/v1/:path*` }];
  },
  async headers() {
    return [{
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Referrer-Policy", value: "no-referrer" },
        { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
      ],
    }];
  },
};

export default config;
