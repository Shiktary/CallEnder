import react from "@vitejs/plugin-react";
import { configDefaults, defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  resolve: { tsconfigPaths: true },
  test: {
    environment: "jsdom",
    // Browser tests run with Playwright (`npm run test:e2e`), not Vitest.
    exclude: [...configDefaults.exclude, "e2e/**"],
  },
});
