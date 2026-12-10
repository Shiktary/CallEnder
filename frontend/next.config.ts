import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // The browser test builds into its own folder (playwright.config.ts).
  distDir: process.env.NEXT_DIST_DIR || ".next",
  cacheComponents: true,
  partialPrefetching: true,
  // Development rules live in the root CLAUDE.md, so Next.js must not generate its own.
  agentRules: false,
  experimental: { agentUpgrade: false },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // On every page. Responses the /api rewrite fetches from FastAPI do not get these, so
  // the backend sends the same ones (backend/app/security.py). There is no script-src:
  // a nonce needs every page rendered per request, which the Cache Components static
  // shell cannot do, and without one the inline scripts would need 'unsafe-inline'.
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          {
            key: "Content-Security-Policy",
            value:
              "frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'",
          },
          // For browsers without frame-ancestors.
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "no-referrer" },
        ],
      },
    ];
  },
  // The browser only ever talks to this origin; Next.js forwards /api to FastAPI.
  // Next.js reads this at startup in development and at build time in production.
  async rewrites() {
    const backendUrl = process.env.BACKEND_URL || "http://localhost:8000";
    return [{ source: "/api/:path*", destination: `${backendUrl}/api/:path*` }];
  },
};

export default nextConfig;
