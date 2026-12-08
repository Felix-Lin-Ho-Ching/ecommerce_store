import { defineConfig } from '@playwright/test';

const port = 4317;
const baseURL = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: './checks',
  workers: 2,
  use: { baseURL, trace: 'retain-on-failure' },
  projects: [
    { name: 'http', testMatch: 'http.spec.mjs' },
    {
      name: 'desktop',
      testMatch: 'storefront.spec.mjs',
      use: { viewport: { width: 1440, height: 900 } },
    },
    {
      name: 'tablet',
      testMatch: 'storefront.spec.mjs',
      use: { viewport: { width: 768, height: 1024 }, hasTouch: true },
    },
    {
      name: 'mobile',
      testMatch: 'storefront.spec.mjs',
      use: { viewport: { width: 320, height: 740 }, hasTouch: true },
    },
  ],
  webServer: {
    command: 'python -u checks/serve.py',
    url: baseURL,
    env: { FOAMFIELD_QA_PORT: String(port) },
    reuseExistingServer: false,
  },
});
