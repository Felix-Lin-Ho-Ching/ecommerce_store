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

test('a restored demo omits public staff password hints on both sign-in screens', async ({ page }) => {
  await page.route('**/api/catalog', async (route) => {
    const response = await route.fetch();
    await route.fulfill({ json: { ...await response.json(), restored_demo: true } });
  });
  await page.goto('/#staff');
  await expect(page.locator('#products article').first()).toBeVisible();
  await expect(page.locator('footer [data-view="staff"], footer a[href="/admin"]')).toHaveCount(0);
  const panel = page.getByRole('dialog');
  await expect(panel.getByLabel('Password')).toBeVisible();
  await expect(panel).not.toContainText(/demo-dispatch|demo-driver/);
  await page.goto('/admin');
  await expect(page.getByLabel('Password')).toBeVisible();
  await expect(page.locator('body')).not.toContainText(/demo-dispatch|demo-driver/);
});

test('driver view renders the reduced active delivery response', async ({ page }) => {
  await page.route('**/api/me', (route) => route.fulfill({
    json: { user: { role: 'driver', email: 'driver@fixture.test' } },
  }));
  await page.route('**/api/orders', (route) => route.fulfill({
    json: {
      orders: [{
        id: 'FF-DRIVER-ACTIVE', method: 'local', payment: 'paid', state: 'assigned',
        name: 'Fictional Recipient', address: '9 Imaginary Lane', postcode: '2000',
        items: [{ name: 'Sample pack', qty: 2 }],
      }],
      drivers: [], requests: [],
    },
  }));
  await page.goto('/#staff');
  await expect(page.locator('footer [data-view="staff"], footer a[href="/admin"]')).toHaveCount(0);
  const panel = page.getByRole('dialog');
  await expect(panel).toHaveAccessibleName('My deliveries');
  await expect(panel).toContainText('9 Imaginary Lane');
  await expect(panel).toContainText('2 × Sample pack');
  await expect(panel).not.toContainText(/undefined|NaN|Transaction|Order history/);
  await expect(panel.getByRole('button', { name: 'Mark out for delivery' })).toBeVisible();
});

test('tracking accepts both link formats and keeps invalid input out of the URL', async ({
  page,
  baseURL,
}) => {
  const token = 'a'.repeat(32);
  const currentLink = `${baseURL}/tracking?token=${token}`;
  const historicalLink = `${baseURL}/?track=${token}`;
  const lookup = {
    id: 'SAMPLE-ORDER',
    payment: 'paid',
    state: 'delivered',
    method: 'parcel',
    items: [],
    shipping: 0,
    discount: { amount: 50 },
    total: 0,
    history: [],
    return_requested: false,
  };
  await page.route('**/api/track?*', (route) => {
    if (new URL(route.request().url()).searchParams.get('token') === token) {
      return route.fulfill({ json: lookup });
    }
    return route.fulfill({
      status: 404,
      json: { error: 'Order tracking link not found.' },
    });
  });
  await page.route('**/api/return', (route) =>
    route.fulfill({
      status: 409,
      json: { error: 'Fixture response. No return was recorded.' },
    })
  );

  await page.goto('/tracking');
  const field = page.getByLabel('Tracking code or link');
  await field.fill('unrelated-sample@fixture.test');
  await page.getByRole('button', { name: 'Track order', exact: true }).click();
  await expect(page.locator('main output')).toHaveText(
    'Enter a valid tracking link or code.'
  );
  await expect(page).toHaveURL('/tracking');
  await field.fill(historicalLink);
  await page.getByRole('button', { name: 'Track order', exact: true }).click();
  await expect(page).toHaveURL(currentLink);
  await expect(page.getByText(lookup.id)).toBeVisible();
  await expect(page.getByText(/Discount · −\$0.50/)).toBeVisible();

  await page.getByRole('button', { name: 'Request a return' }).click();
  const panel = page.getByRole('dialog');
  await panel.getByLabel('Tracking link or code').fill(currentLink);
  await panel.getByLabel('Reason').fill('Fictional test note');
  const [request] = await Promise.all([
    page.waitForRequest('**/api/return'),
    panel.getByRole('button', { name: 'Submit request' }).click(),
  ]);
  expect(request.postDataJSON().token).toBe(token);
  await expect(panel.locator('output')).toContainText(
    'No return was recorded.'
  );
  await page.goto(`/tracking?token=${'b'.repeat(32)}`);
  await expect(page.locator('main output')).toHaveText(
    'Order tracking link not found.'
  );
  await expect(field).toBeVisible();
});

test('the catalog remains usable when writing browser storage is blocked', async ({
  page,
}) => {
  await page.addInitScript(() => {
    Storage.prototype.setItem = () => {
      throw new DOMException('Fixture storage restriction', 'SecurityError');
    };
  });
  await page.goto('/collections');
  await expect(
    page.getByRole('heading', { name: 'Shop', exact: true })
  ).toBeVisible();
  await page
    .getByRole('button', { name: 'Add to cart: Nerf Elite 2.0 Commander RD-6' })
    .click();
  await expect(page.getByRole('link', { name: 'Cart items 1' })).toBeVisible();
  await page.goto('/cart');
  await expect(page.locator('.shop-cart-item')).toHaveCount(1);
});
