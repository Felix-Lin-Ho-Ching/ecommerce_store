import { expect, test } from '@playwright/test';

const button = (page, name) => page.getByRole('button', { name, exact: true });
const tab = (page) => page.getByRole('heading', { name: 'Amazon MCF' });

async function signIn(page, email, password) {
  await page.getByLabel('Email', { exact: true }).fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await button(page, 'Sign in').click();
}

async function orderPuzzle(customer) {
  await customer.goto('/products/toy-' + '1'.repeat(20));
  await button(customer, 'Add to cart').click();
  await expect(customer.getByText('Added to your cart.')).toBeVisible();
  await customer.goto('/checkout');
  await expect(customer.locator('main input[name=email]')).toHaveValue(
    'buyer@fixture.test'
  );
  await customer.getByLabel('Full name').fill('Sample Customer');
  await customer.getByLabel('Street address').fill('1 Imaginary Lane');
  await customer.getByLabel('Suburb').fill('Example Bay');
  await customer.getByLabel('Postcode').fill('2000');
  await expect(
    customer.getByLabel('Delivery method').locator('option')
  ).toHaveText(['Amazon Standard']);
  await button(customer, 'Review order').click();
  await expect(customer.locator('#quote')).toContainText('estimated delivery');
  await expect(customer.locator('#quote')).toContainText('$7.50');
  await button(customer, 'Continue to demo payment').click();
  await expect(
    customer.getByRole('heading', { name: 'Demo payment' })
  ).toBeVisible();
  await button(customer, 'Simulate payment').click();
  await expect(
    customer.getByRole('heading', { name: 'Order confirmed' })
  ).toBeVisible();
  await customer
    .locator('main')
    .getByRole('link', { name: 'Track order', exact: true })
    .click();
  await expect(customer.locator('main')).toContainText('Payment paid');
  return customer.locator('main .entry strong').first().innerText();
}

async function control(scope, page, name) {
  const [response] = await Promise.all([
    page.waitForResponse(
      (r) => r.url().endsWith('/api/mcf') && r.request().method() === 'POST'
    ),
    page.waitForResponse(
      (r) => r.url().endsWith('/api/mcf') && r.request().method() === 'GET'
    ),
    button(scope, name).click(),
  ]);
  expect(response.ok()).toBeTruthy();
  await expect(page.locator('.mcf-panel')).not.toContainText('Syncing', {
    timeout: 10000,
  });
}

test('MCF is visible but inactive in the default storefront', async ({
  browser,
}) => {
  const admin = await browser.newPage({ baseURL: 'http://127.0.0.1:4317' });
  try {
    await admin.goto('/admin');
    await signIn(admin, 'dispatch@foamfield.test', 'demo-dispatch');
    await button(admin, 'Amazon MCF').click();
    await expect(tab(admin)).toBeVisible();
    await expect(admin.getByText('Disabled', { exact: true })).toBeVisible();
    await expect(button(admin, 'Sync inventory')).toHaveCount(0);
    await expect(button(admin, 'Enable')).toHaveCount(0);
    await button(admin, 'Orders').click();
    await expect(admin.getByRole('heading', { name: 'Orders' })).toBeVisible();
  } finally {
    await admin.close();
  }
});

test('verified toy, paid checkout, customer tracking, cancellation and inventory', async ({
  browser,
  page: admin,
  baseURL,
}, testInfo) => {
  test.setTimeout(90000);
  const customer = await browser.newPage({ baseURL });
  const errors = [];
  for (const p of [admin, customer])
    p.on('pageerror', (e) => errors.push(e.message));
  const row = (ref) =>
    admin
      .getByRole('row')
      .filter({ has: admin.getByRole('link', { name: ref }) });
  const dashboard = async () =>
    await (await admin.request.get('/api/mcf')).json();
  const pollOrder = (ref, field) =>
    expect.poll(
      async () =>
        (await dashboard()).orders.find((o) => o.ref === ref)?.[field],
      { timeout: 10000 }
    );
  try {
    await admin.goto('/admin');
    await signIn(admin, 'dispatch@foamfield.test', 'demo-dispatch');
    await button(admin, 'Amazon MCF').click();
    await expect(tab(admin)).toBeVisible();
    await expect(admin.getByText(/MOCK · FE/)).toBeVisible();
    await control(admin, admin, 'Enable');
    await expect(admin.getByText('Verified', { exact: true })).toBeVisible();
    await control(admin, admin, 'Sync inventory');
    await expect(
      admin.getByRole('cell', { name: '25', exact: true })
    ).toBeVisible();

    await customer.goto('/');
    await button(customer, 'Account').click();
    await signIn(
      customer.getByRole('dialog'),
      'buyer@fixture.test',
      'fictional-buyer'
    );
    await expect(
      customer.getByRole('heading', { name: 'Your orders' })
    ).toBeVisible();
    expect((await customer.request.get('/api/mcf')).status()).toBe(403);

    const ref = await orderPuzzle(customer);
    await pollOrder(ref, 'phase').toBe('accepted');
    await button(admin, 'Refresh').click();
    await expect(row(ref)).toContainText('Payment paid');
    await control(row(ref), admin, 'Reconcile');
    await pollOrder(ref, 'pending').toBe(0);
    await control(row(ref), admin, 'Reconcile');
    await pollOrder(ref, 'state').toBe('shipped');
    await expect(row(ref)).toContainText('IN TRANSIT');
    const number = 'MOCK-' + ref + '-1';
    await expect(row(ref)).toContainText(number);
    await customer.reload();
    await expect(customer.locator('main')).toContainText(number);
    await expect(customer.locator('main')).toContainText('IN TRANSIT');
    await button(customer, 'Account').click();
    await expect(customer.getByRole('dialog')).toContainText(number);

    const cancelRef = await orderPuzzle(customer);
    await pollOrder(cancelRef, 'phase').toBe('accepted');
    await button(admin, 'Refresh').click();
    await expect(button(row(cancelRef), 'Request cancellation')).toBeVisible();
    await expect(
      admin.getByRole('cell', { name: '23', exact: true })
    ).toBeVisible();
    await admin.screenshot({
      path: testInfo.outputPath('mcf-orders.png'),
      fullPage: true,
    });
    admin.once('dialog', (dialog) => dialog.accept());
    await control(row(cancelRef), admin, 'Request cancellation');
    await pollOrder(cancelRef, 'phase').toBe('cancel_sent');
    await control(row(cancelRef), admin, 'Reconcile');
    await pollOrder(cancelRef, 'phase').toBe('closed');
    await expect(row(cancelRef)).toContainText('cancelled');
    await expect(button(row(cancelRef), 'Request cancellation')).toHaveCount(0);
    await expect(
      admin.getByRole('cell', { name: '24', exact: true })
    ).toBeVisible();
    await customer.reload();
    await expect(customer.locator('main')).toContainText('Delivery cancelled');
    await admin.getByText('Synchronisation history').click();
    await expect(admin.locator('.mcf-history')).toContainText(
      'order · cancellation requested'
    );
    await admin.screenshot({
      path: testInfo.outputPath('mcf-cancellation.png'),
      fullPage: true,
    });
    await row(cancelRef).getByRole('link').click();
    await expect(button(admin, 'Confirm full refund')).toBeVisible();
    await button(admin, 'Amazon MCF').click();
    await control(admin, admin, 'Disable');
    await expect(button(admin, 'Enable')).toBeVisible();
    expect((await dashboard()).orders).toHaveLength(2);
    expect(errors).toEqual([]);
  } finally {
    await customer.close();
  }
});
