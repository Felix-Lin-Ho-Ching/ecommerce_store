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
    {
      name: 'commerce',
      testMatch: 'commerce.spec.mjs',
      use: { browserName: 'chromium', trace: 'off' },
    },
    {
      name: 'publishing',
      testMatch: 'publishing.spec.mjs',
      use: { browserName: 'chromium', trace: 'off' },
    },
    { name: 'http', testMatch: 'http.spec.mjs' },
    {
      name: 'cms',
      testMatch: 'cms.spec.mjs',
      use: {
        browserName: 'chromium',
        baseURL: 'http://127.0.0.1:4319',
        viewport: { width: 1520, height: 1020 },
        trace: 'off',
      },
    },
    {
      name: 'security',
      testMatch: 'security.spec.mjs',
      use: { browserName: 'chromium' },
    },
    {
      name: 'mcf',
      testMatch: 'mcf.spec.mjs',
      use: {
        browserName: 'chromium',
        baseURL: 'http://127.0.0.1:4318',
        trace: 'off',
        viewport: { width: 1440, height: 900 },
      },
    },
    ...browsers.flatMap((browserName) =>
      layouts.map(({ name, viewport, hasTouch }) => ({
        name: `${browserName}-${name}`,
        testMatch: 'storefront.spec.mjs',
        use: { browserName, viewport, hasTouch },
      }))
    ),
  ],
  webServer: [
    {
      command: 'python -u checks/serve.py',
      url: 'http://127.0.0.1:4319',
      env: { FOAMFIELD_QA_PORT: '4319' },
      reuseExistingServer: false,
    },
    {
      command: 'python -u checks/serve.py',
      url: baseURL,
      env: { FOAMFIELD_QA_PORT: String(port) },
      reuseExistingServer: false,
    },
    {
      command: 'python -u -m checks.mcf_demo',
      url: 'http://127.0.0.1:4318',
      env: { FOAMFIELD_QA_PORT: '4318' },
      reuseExistingServer: false,
    },
  ],
});
