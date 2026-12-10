import { afterEach, expect, test, vi } from "vitest";

import nextConfig from "./next.config";

afterEach(() => {
  vi.unstubAllEnvs();
});

test("forwards /api requests to BACKEND_URL", async () => {
  vi.stubEnv("BACKEND_URL", "http://backend:8000");

  await expect(nextConfig.rewrites?.()).resolves.toEqual([
    { source: "/api/:path*", destination: "http://backend:8000/api/:path*" },
  ]);
});

test("forwards to the local backend when BACKEND_URL is empty", async () => {
  vi.stubEnv("BACKEND_URL", "");

  await expect(nextConfig.rewrites?.()).resolves.toEqual([
    { source: "/api/:path*", destination: "http://localhost:8000/api/:path*" },
  ]);
});

test("builds into .next unless NEXT_DIST_DIR names another folder", () => {
  // Read at import; the test runner does not set NEXT_DIST_DIR.
  expect(nextConfig.distDir).toBe(".next");
});

test("sends the security headers on every path", async () => {
  // No script-src: nonces need every page rendered per request, which Cache Components
  // static shells cannot do (PLAN.md, T30). The rest of the policy still applies.
  await expect(nextConfig.headers?.()).resolves.toEqual([
    {
      source: "/:path*",
      headers: [
        {
          key: "Content-Security-Policy",
          value: "frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'",
        },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "no-referrer" },
      ],
    },
  ]);
});
