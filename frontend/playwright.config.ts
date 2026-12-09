import { defineConfig, devices } from "@playwright/test";

// The browser test runs the real frontend and backend, with Google and Gemini faked inside
// the backend (backend/tests/e2e_server.py). Ports differ from development so a running
// `npm run dev` or Docker Compose stack is left alone.
export const APP_URL = "http://localhost:3100";
export const BACKEND_URL = "http://localhost:8100";

export default defineConfig({
  testDir: "./e2e",
  // One backend with one fake calendar: tests share it, so they run one at a time.
  workers: 1,
  forbidOnly: !!process.env.CI,
  reporter: "list",
  use: {
    baseURL: APP_URL,
    timezoneId: "Europe/Istanbul",
    trace: "retain-on-failure",
  },
  // Headless on the full Chromium ("new headless"), so no separate headless shell is needed.
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], channel: "chromium" },
    },
  ],
  webServer: [
    {
      name: "backend",
      command: "uv run python -m tests.e2e_server",
      cwd: "../backend",
      url: `${BACKEND_URL}/api/health`,
      // Never reuse a server: one left running would carry an old fake calendar.
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      name: "frontend",
      // A production build in its own folder, so it cannot disturb `npm run dev` or `.next`.
      command: "npx next build && npx next start --port 3100 --hostname localhost",
      env: {
        ...process.env,
        BACKEND_URL,
        NEXT_DIST_DIR: ".next-e2e",
      } as Record<string, string>,
      url: APP_URL,
      reuseExistingServer: false,
      timeout: 240_000,
    },
  ],
});
