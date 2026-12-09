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
