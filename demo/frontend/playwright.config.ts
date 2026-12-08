import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  timeout: 420_000,
  workers: 1,
  use: {
    baseURL: process.env.WORKSHOP_TEST_URL ?? "http://127.0.0.1:7000",
    channel: process.env.WORKSHOP_BROWSER_CHANNEL,
    viewport: { width: 1360, height: 900 },
  },
});
