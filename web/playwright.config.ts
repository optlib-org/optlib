import {defineConfig} from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  testMatch: 'product.spec.ts',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 45_000,
  expect: {timeout: 12_000},
  reporter: 'list',
  outputDir: process.env.OPTLIB_QA_OUTPUT_DIR || '../cache/product-qa/test-results',
  use: {
    baseURL: process.env.OPTLIB_QA_BASE_URL || 'http://127.0.0.1:8766',
    browserName: 'chromium',
    headless: true,
    viewport: {width: 1512, height: 1100},
    locale: 'en-US',
    colorScheme: 'dark',
    contextOptions: {reducedMotion: 'reduce'},
    launchOptions: {args: ['--no-sandbox']},
    acceptDownloads: true,
    trace: 'off',
    video: 'off',
    screenshot: 'only-on-failure',
  },
});
