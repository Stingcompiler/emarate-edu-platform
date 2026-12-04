import { defineConfig } from "@playwright/test";

import base from "../e2e/playwright.config";

/**
 * Shooting the launch film (film/README.md): the same servers and fresh demo data as the
 * end-to-end tests (own API, portal and site), but the "tests" here take the film's stills.
 * Never part of `pnpm e2e` or CI.
 */
export default defineConfig({
  ...base,
  testDir: "./shots",
  outputDir: "./.results",
  retries: 0,
  reporter: "list",
  timeout: 10 * 60_000,
  use: { ...base.use, trace: "off" },
  projects: [{ name: "film" }],
});
