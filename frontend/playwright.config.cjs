const { defineConfig } = require('@playwright/test');

module.exports = defineConfig({
  testMatch: 'audit.e2e.spec.cjs',
  workers: 1,
  reporter: 'list',
  use: {
    headless: true,
    launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_PATH || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe' },
  },
});
