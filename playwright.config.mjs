import { defineConfig } from '@playwright/test';

const port = 4317;
const baseURL = `http://127.0.0.1:${port}`;
const browsers = ['chromium', 'firefox', 'webkit'];
const layouts = [
  { name: 'desktop', viewport: { width: 1440, height: 900 }, hasTouch: false },
  { name: 'tablet', viewport: { width: 768, height: 1024 }, hasTouch: true },
  { name: 'mobile', viewport: { width: 320, height: 740 }, hasTouch: true },
];

export default defineConfig({
  testDir: './checks',
  workers: 2,
  use: { baseURL, trace: 'retain-on-failure' },
  projects: [
    { name: 'http', testMatch: 'http.spec.mjs' },
    { name: 'security', testMatch: 'security.spec.mjs', use: { browserName: 'chromium' } },
    ...browsers.flatMap((browserName) =>
      layouts.map(({ name, viewport, hasTouch }) => ({
        name: `${browserName}-${name}`,
        testMatch: 'storefront.spec.mjs',
        use: { browserName, viewport, hasTouch },
      }))
    ),
  ],
  webServer: {
    command: 'python -u checks/serve.py',
    url: baseURL,
    env: { FOAMFIELD_QA_PORT: String(port) },
    reuseExistingServer: false,
  },
});
