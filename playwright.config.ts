import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './browser-tests',
  workers: 1,
  fullyParallel: false,
  timeout: 90_000,
  use: { browserName: 'chromium', headless: true, trace: 'off', screenshot: 'off' },
  reporter: 'list',
});
