import { createHash } from 'node:crypto';
import { readdir, readFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';
import { HtmlValidate } from 'html-validate';

const routes = [
  '/',
  '/collections',
  '/products/commander',
  '/cart',
  '/checkout',
  '/confirmation',
  '/tracking',
  '/admin',
];

test('served HTML passes validation and bundled assets are available', async ({
  request,
}) => {
  const validator = new HtmlValidate({
    extends: ['html-validate:recommended'],
    rules: {
      'doctype-style': ['error', { style: 'lowercase' }],
      'void-style': ['error', { style: 'selfclose' }],
    },
  });

  for (const route of routes) {
    const response = await request.get(route);
    expect(response.ok(), route).toBe(true);
    expect(response.headers()['content-type']).toContain('text/html');
    const report = await validator.validateString(await response.text(), route);
    const errors = report.results.flatMap(({ messages }) =>
      messages.map(
        ({ ruleId, line, column, message }) =>
          `${line}:${column} ${ruleId} ${message}`
      )
    );
    expect(errors, route).toEqual([]);
  }

  const mimeTypes = {
    css: /^text\/css/,
    js: /^(text|application)\/(x-)?javascript/,
    webp: /^image\/webp/,
    woff2: /^font\/woff2/,
  };
  const files = await readdir('public');
  const register = await readFile('docs/ASSET_LICENSING_REGISTER.md', 'utf8');
  const reviewed = new Map(
    Array.from(
      register.matchAll(/^\| `public\/([^`]+)` .* `([a-f0-9]{64})` \|$/gm),
      ([, file, digest]) => [file, digest]
    )
  );
  const media = files.filter((file) => /\.(webp|woff2)$/.test(file));
  expect([...reviewed.keys()].sort(), 'Registered media').toEqual(media.sort());
  for (const file of files.filter((name) => !name.endsWith('.html'))) {
    const response = await request.get('/' + file);
    expect(response.ok(), file).toBe(true);
    expect(response.headers()['content-type'], file).toMatch(
      mimeTypes[file.split('.').at(-1)]
    );
    const body = await response.body();
    expect(body.length, file).toBeGreaterThan(0);
    if (reviewed.has(file)) {
      expect(createHash('sha256').update(body).digest('hex'), file).toBe(
        reviewed.get(file)
      );
    }
  }
});
