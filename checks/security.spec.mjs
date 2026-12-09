import { expect, test } from '@playwright/test';

test('the store locator renders listing text without creating markup', async ({ page }) => {
  const name = '<b data-review="fixture">Example Retail & Toys</b>';
  const address = '9 Imaginary Lane, "Example Bay"';
  const hours = "Monday <em>09:00</em> to 17:00";
  await page.route('**/api/locations', route => route.fulfill({
    json: { locations: [{ id: 'fictional-store', name, address, postcode: '2000', hours }] },
  }));
  await page.goto('/');
  await page.getByRole('navigation', { name: 'Main' })
    .getByRole('button', { name: 'Find a store' }).click();
  const listing = page.getByRole('dialog').locator('#location-results');
  await expect(listing.getByText(name, { exact: true })).toBeVisible();
  await expect(listing.getByText(hours, { exact: true })).toBeVisible();
  await expect(listing.locator('[data-review], em')).toHaveCount(0);
  const directions = listing.getByRole('link', { name: /Directions/ });
  const url = new URL(await directions.getAttribute('href'));
  expect(url.origin).toBe('https://www.google.com');
  expect(url.searchParams.get('query')).toBe(`${address} 2000 Australia`);
  await expect(directions).toHaveAttribute('rel', 'noopener noreferrer');
});

test('newsletter fallback keeps a fictional email out of the URL', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, javaScriptEnabled: false });
  try {
    const page = await context.newPage();
    await page.goto('/');
    await page.locator('#subscribeEmail').fill('newsletter-sample@fixture.test');
    const [response] = await Promise.all([
      page.waitForResponse(response => new URL(response.url()).pathname === '/api/subscribe'),
      page.locator('#subscribe').getByRole('button').click(),
    ]);
    expect(response.request().method()).toBe('POST');
    expect(new URL(response.url()).search).toBe('');
    expect(response.status()).toBe(403);
  } finally {
    await context.close();
  }
});

test('demo enrollment requires a private invitation and shows a generic denial', async ({ page }) => {
  const [catalog] = await Promise.all([
    page.waitForResponse('**/api/catalog'),
    page.goto('/'),
  ]);
  expect((await catalog.json()).demo).toBe(true);
  await page.getByRole('button', { name: 'Account', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('button', { name: 'Create an account' }).click();
  const invitation = dialog.getByLabel('Private invitation');
  await expect(invitation).toHaveAttribute('type', 'password');
  await dialog.getByLabel('Email').fill('browser-enrollment@fixture.test');
  await dialog.getByLabel('Password', { exact: true }).fill('fictional demo password');
  await invitation.fill('z'.repeat(32));
  await dialog.getByRole('button', { name: 'Create account', exact: true }).click();
  await expect(dialog.locator('output')).toHaveText('A valid private demo invitation is required.');
  await expect(page).toHaveURL('/');
});
