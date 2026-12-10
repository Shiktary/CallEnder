import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";

import { expect, test } from "@playwright/test";

import { APP_URL } from "../playwright.config";

// Pages get it from next.config.ts, /api responses from the backend (app/security.py),
// because Next.js does not add its headers to what the /api rewrite fetches. Comparing
// both against one value catches the two copies drifting apart.
const POLICY = "frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'";

test("the page and the API carry the security headers", async ({ request }) => {
  for (const path of ["/", "/api/health"]) {
    const response = await request.get(path);
    const headers = response.headers();

    expect(headers["content-security-policy"], path).toBe(POLICY);
    expect(headers["x-frame-options"], path).toBe("DENY");
    expect(headers["x-content-type-options"], path).toBe("nosniff");
    expect(headers["referrer-policy"], path).toBe("no-referrer");
  }
});

test.describe("framing", () => {
  // Another site that tries to show the app in a frame. It must be a real local server:
  // Chromium treats a page made up with page.route as public, and its Local Network
  // Access check would then block the frame whatever the app's headers say.
  let otherSite: Server;
  let otherSiteUrl: string;

  test.beforeAll(async () => {
    otherSite = createServer((_, response) => {
      response.setHeader("Content-Type", "text/html");
      response.end(`<!doctype html><title>Other site</title><iframe src="${APP_URL}/"></iframe>`);
    });
    await new Promise<void>((resolve) => otherSite.listen(0, "127.0.0.1", resolve));
    otherSiteUrl = `http://127.0.0.1:${(otherSite.address() as AddressInfo).port}/`;
  });

  test.afterAll(async () => {
    await new Promise((resolve) => otherSite.close(resolve));
  });

  test("another site cannot show the app in a frame", async ({ page }) => {
    const blocked: string[] = [];
    page.on("requestfailed", (request) => {
      if (request.url() === `${APP_URL}/`) blocked.push(request.failure()?.errorText ?? "");
    });
    const response = page.waitForResponse(`${APP_URL}/`);

    await page.goto(otherSiteUrl);
    // The app answered, so a missing app means the browser refused to show it.
    expect((await response).status()).toBe(200);
    const frame = page.frames().find((candidate) => candidate !== page.mainFrame());
    await frame?.waitForLoadState();

    expect(blocked).not.toContain("net::ERR_BLOCKED_BY_LOCAL_NETWORK_ACCESS_CHECKS");
    expect(frame?.url()).not.toBe(`${APP_URL}/`);
    await expect(
      page.frameLocator("iframe").getByRole("button", { name: "Dark mode" }),
    ).toHaveCount(0);
  });
});
