import { expect, test } from '@playwright/test';
import { execFileSync, spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { once } from 'node:events';

const button = (page, name) => page.getByRole('button', { name, exact: true });
const click = (page, name) => button(page, name).click();
const fill = async (p, fields) => {
  for (const [name, value] of Object.entries(fields))
    await p.locator(`[name="${name}"]`).fill(value);
};
const open = async (p, name) =>
  p
    .locator('summary')
    .getByText(name, { exact: true })
    .or(p.locator('summary').filter({ hasText: new RegExp('^' + name + '$') }))
    .first()
    .click();
async function send(page, scope, label) {
  const [res] = await Promise.all([
    page.waitForResponse(
      (r) =>
        r.url().includes('/api/operations/') && r.request().method() === 'POST'
    ),
    click(scope, label),
  ]);
  expect(res.status(), await res.text()).toBe(200);
  await expect(page.locator('#toast')).toContainText('Changes saved');
}
test('mixed gallery uploads, orders, plays on demand and zooms on mobile', async ({
  browser,
}, testInfo) => {
  const child = spawn(
    'python',
    ['-u', '-m', 'checks.commerce_demo', '--clean'],
    {
      stdio: ['pipe', 'pipe', 'inherit'],
    }
  );
  const lines = createInterface({ input: child.stdout })[
    Symbol.asyncIterator
  ]();
  const baseURL = (await lines.next()).value;
  const admin = await browser.newPage({ baseURL });
  const shopper = await browser.newPage({
    baseURL,
    viewport: { width: 375, height: 812 },
    hasTouch: true,
  });
  const errors = [],
    requests = [];
  for (const p of [admin, shopper])
    p.on('pageerror', (e) => errors.push(e.message));
  shopper.on('request', (r) => {
    if (r.url().endsWith('.mp4')) requests.push(r.url());
  });
  admin.on('dialog', (d) => d.accept());
  try {
    const img = await shopper.screenshot({
      clip: { x: 0, y: 0, width: 48, height: 48 },
    });
    const mp4 = Buffer.from(
      execFileSync('python', ['-m', 'checks.video_fixture'], {
        encoding: 'utf8',
      }).trim(),
      'base64'
    );
    const api = async (route, data) => {
      const res = await admin.request.post('/api/' + route, { data });
      expect(res.status(), await res.text()).toBe(200);
      return res.json();
    };
    await api('login', {
      email: 'dispatch@foamfield.test',
      password: 'demo-dispatch',
    });
    const { id } = await api('manage-catalog', {
      action: 'save',
      name: 'Test journal',
      category: 'Books',
      series: 'Paper',
      price: '18',
      description: 'A notebook',
      feature: 'Pocket size',
      photo: img.toString('base64'),
    });
    await api('manage-variant', {
      product_id: id,
      id,
      sku: 'PAPER-1',
      price: 1800,
      active: true,
      label: 'Standard',
      change: 5,
      reason: 'Initial stock',
    });
    await admin.goto('/admin?section=products');
    await click(admin, 'Gallery');
    const panel = admin.getByRole('dialog');
    const rows = panel.locator('.media-editor li');
    await panel.getByLabel('Photos and videos').setInputFiles([
      { name: 'clip.mp4', mimeType: 'video/mp4', buffer: mp4 },
      { name: 'cover.png', mimeType: 'image/png', buffer: img },
    ]);
    await panel.getByLabel('Media label 1').fill('Turning pages');
    await panel.getByLabel('Media label 2').fill('Linen texture');
    await click(panel, 'Upload media');
    await expect(panel.locator('output')).toContainText('Uploaded 2 of 2');
    await expect(rows).toHaveCount(3);
    await click(panel, 'Make main photo Linen texture');
    await expect(rows.first()).toContainText('Linen texture');
    const cover = await rows.first().locator('img').getAttribute('src');
    await rows.last().dragTo(rows.nth(1));
    await expect(rows.nth(1)).toContainText('Turning pages');
    await click(panel, 'Move down Turning pages');
    await expect(rows.last()).toContainText('Turning pages');
    await click(panel, 'Move up Turning pages');
    await expect(rows.nth(1)).toContainText('Turning pages');
    await admin.setViewportSize({ width: 375, height: 812 });
    await expect
      .poll(() => panel.evaluate((el) => el.scrollWidth <= el.clientWidth))
      .toBeTruthy();
    await admin.screenshot({ path: testInfo.outputPath('gallery-admin.png') });

    await shopper.goto('/collections');
    const card = shopper.locator('#collection-grid .card-link');
    await expect(card.locator('img')).toHaveAttribute('src', cover);
    await card.click();
    await expect(shopper.locator('meta[property="og:image"]')).toHaveAttribute(
      'content',
      new RegExp(cover + '$')
    );
    const gallery = shopper.getByRole('region', { name: 'Product gallery' });
    const photo = shopper.locator('#main-photo');
    await expect(photo).toHaveAttribute('src', cover);
    await expect(gallery.locator('video')).toHaveCount(0);
    expect(requests).toEqual([]);
    await shopper.screenshot({
      path: testInfo.outputPath('gallery-mobile.png'),
    });
    await click(gallery, 'Full screen');
    await click(shopper, 'Zoom in');
    await expect
      .poll(() =>
        photo.evaluate((el) => el.clientWidth > el.parentElement.clientWidth)
      )
      .toBeTruthy();
    const enlarged = shopper.getByRole('group', { name: /Zoomed photo/ });
    await expect(enlarged).toBeFocused();
    const left = await enlarged.evaluate((el) => el.scrollLeft);
    await shopper.keyboard.press('ArrowRight');
    await expect
      .poll(() => enlarged.evaluate((el) => el.scrollLeft))
      .toBeGreaterThan(left);
    await expect(gallery.locator('video')).toHaveCount(0);
    await shopper.keyboard.press('Escape');
    await expect(shopper.getByRole('dialog')).toHaveCount(0);
    await click(gallery, 'Play video: Turning pages');
    const player = gallery.locator('video');
    await expect(player).toHaveAttribute('controls', '');
    await expect.poll(() => requests.length).toBeGreaterThan(0);
    await expect
      .poll(() => player.evaluate((v) => v.currentTime))
      .toBeGreaterThan(0);
    await click(gallery, 'Next media');
    await expect(player).toHaveCount(0);
    await expect(button(gallery, 'Product photo')).toHaveAttribute(
      'aria-pressed',
      'true'
    );
    const stage = gallery.locator('.gallery-stage');
    await stage.scrollIntoViewIfNeeded();
    const rect = await stage.boundingBox();
    const cdp = await shopper.context().newCDPSession(shopper);
    for (const [type, offset] of [
      ['touchStart', 0.8],
      ['touchMove', 0.5],
      ['touchMove', 0.2],
      ['touchEnd', 0],
    ]) {
      await cdp.send('Input.dispatchTouchEvent', {
        type,
        touchPoints: offset
          ? [{ x: rect.x + rect.width * offset, y: rect.y + rect.height / 2 }]
          : [],
      });
    }
    await expect(photo).toHaveAttribute('src', cover);
    await button(gallery, 'Linen texture').focus();
    await shopper.keyboard.press('ArrowRight');
    await expect(player).toBeVisible();
    await shopper.keyboard.press('ArrowLeft');
    await expect(player).toHaveCount(0);
    await click(panel, 'Remove Turning pages');
    await expect(rows).toHaveCount(2);
    await shopper.reload();
    await expect(shopper.locator('.gallery-buttons button')).toHaveCount(2);
    await expect(photo).toHaveAttribute('src', cover);
    expect(errors).toEqual([]);
  } finally {
    await admin.close();
    await shopper.close();
    const stopped = once(child, 'exit');
    child.stdin.end();
    await stopped;
  }
});

test('first administrator personalizes an empty store and the mobile cart', async ({
  browser,
}, testInfo) => {
  const child = spawn(
    'python',
    ['-u', '-m', 'checks.commerce_demo', '--us', '--clean'],
    {
      stdio: ['pipe', 'pipe', 'inherit'],
    }
  );
  const lines = createInterface({ input: child.stdout })[
    Symbol.asyncIterator
  ]();
  const baseURL = (await lines.next()).value;
  expect(baseURL).toMatch(/^http:\/\/127\.0\.0\.1:/);
  const admin = await browser.newPage({ baseURL });
  const visitor = await browser.newPage({
    baseURL,
    viewport: { width: 375, height: 800 },
  });
  admin.on('dialog', (d) => d.accept());
  try {
    await visitor.goto('/');
    await expect(visitor).toHaveTitle('Store');
    await expect(visitor.locator('body')).not.toContainText(/nerf|blaster/i);
    await admin.goto('/admin');
    await fill(admin.locator('main'), {
      email: 'dispatch@foamfield.test',
      password: 'demo-dispatch',
    });
    await click(admin, 'Sign in');
    const setup = admin.getByRole('link', { name: /Edit store name/ });
    await expect(setup).toBeVisible();
    await admin.screenshot({ path: testInfo.outputPath('setup.png') });
    await setup.click();
    await admin.getByLabel('Website name', { exact: true }).fill('Ocean & Sky');
    await admin.getByLabel('Title suffix', { exact: true }).fill('Gifts');
    await admin
      .getByLabel('Empty cart message', { exact: true })
      .fill('Nothing here yet');
    await admin
      .getByLabel('Continue shopping link', { exact: true })
      .fill('Explore & shop');
    await click(admin, 'Save draft');
    await expect(button(admin, 'Apply to demo')).toBeEnabled();
    await visitor.reload();
    await expect(visitor).toHaveTitle('Store');
    await click(admin, 'Apply to demo');
    await expect(admin.locator('.cms-state')).toContainText('Applied');
    await visitor.reload();
    await expect(visitor).toHaveTitle('Ocean & Sky | Gifts');
    await visitor.goto('/cart');
    await expect(visitor.locator('main')).toContainText('Nothing here yet');
    await expect(
      visitor.getByRole('link', { name: 'Explore & shop' })
    ).toBeVisible();
    await admin.reload();
    await expect(admin).toHaveTitle('Ocean & Sky Admin');
    await expect(admin.getByLabel('Website name', { exact: true })).toHaveValue(
      'Ocean & Sky'
    );
    await admin.setViewportSize({ width: 375, height: 812 });
    const picker = admin.getByRole('combobox', { name: 'Admin section' });
    await picker.selectOption('readiness');
    await expect(admin.locator('main h1').first()).toHaveText('Launch & tasks');
    await expect(picker).toHaveValue('readiness');
    expect(
      await admin.evaluate(() => document.documentElement.scrollWidth)
    ).toBe(375);
    await visitor.goto('/admin?section=editor&panel=brand');
    await expect(button(visitor, 'Sign in')).toBeVisible();
    await expect(visitor.getByLabel('Website name')).toHaveCount(0);
  } finally {
    await admin.close();
    await visitor.close();
    const stopped = once(child, 'exit');
    child.stdin.end();
    await stopped;
  }
});

test('desktop administrator and mobile customer complete a synthetic sale and return', async ({
  browser,
}) => {
  test.setTimeout(90000);
  const child = spawn('python', ['-u', '-m', 'checks.commerce_demo'], {
    stdio: ['pipe', 'pipe', 'inherit'],
  });
  const lines = createInterface({ input: child.stdout })[
    Symbol.asyncIterator
  ]();
  const baseURL = (await lines.next()).value;
  expect(baseURL).toMatch(/^http:\/\/127\.0\.0\.1:/);
  const admin = await browser.newPage({
    baseURL,
    viewport: { width: 1440, height: 960 },
  });
  const mobile = await browser.newPage({
    baseURL,
    viewport: { width: 390, height: 844 },
    hasTouch: true,
  });
  const errors = [];
  for (const p of [admin, mobile])
    p.on('pageerror', (e) => errors.push(e.message));
  admin.on('dialog', (d) => d.accept());
  const modal = admin.getByRole('dialog');
  const panel = mobile.getByRole('dialog');
  const email = 'shopper@sample.test',
    password = 'fictional example password';
  const tab = async (name) => {
    await click(admin.locator('#admin-nav'), name);
    await expect(admin.locator('#admin-nav [aria-current]')).toHaveText(name);
  };
  try {
    await admin.goto('/admin');
    await fill(admin.locator('main'), {
      email: 'dispatch@foamfield.test',
      password: 'demo-dispatch',
    });
    await click(admin, 'Sign in');
    await tab('Products');
    await click(admin, 'Add product');
    await fill(modal, {
      name: 'Paper puzzle',
      series: 'Sample',
      price: '10.00',
      feature: 'Foldable',
      description: 'Original paper puzzle',
    });
    await modal.getByLabel('Category').fill('Paper goods');
    const png = await admin.evaluate(() => {
      const canvas = document.createElement('canvas');
      canvas.width = canvas.height = 360;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#202d50';
      ctx.fillRect(0, 0, 360, 360);
      ctx.fillStyle = '#ffa473';
      ctx.fillRect(70, 70, 220, 220);
      ctx.fillStyle = '#fff';
      ctx.fillRect(70, 70, 110, 110);
      return canvas.toDataURL().split(',')[1];
    });
    await modal.locator('[type=file]').setInputFiles({
      name: 'pattern.png',
      mimeType: 'image/png',
      buffer: Buffer.from(png, 'base64'),
    });
    const [created] = await Promise.all([
      admin.waitForResponse(
        (r) =>
          r.url().endsWith('manage-catalog') && r.request().method() === 'POST'
      ),
      click(modal, 'Save product'),
    ]);
    const { id } = await created.json();
    await expect(
      admin.getByText('Paper puzzle', { exact: true })
    ).toBeVisible();
    await expect(admin.getByText('Paper goods', { exact: true })).toBeVisible();
    await mobile.goto('/collections?category=Paper%20goods');
    await expect(mobile.locator('#category')).toHaveValue('Paper goods');
    await expect(mobile.locator('#collection-grid')).toContainText(
      'Paper puzzle'
    );
    await tab('Inventory');
    const row = admin.getByRole('row').filter({ hasText: 'Paper puzzle' });
    await click(row, 'Adjust stock');
    await fill(modal, { change: '5', reason: 'Synthetic stock' });
    await click(modal, 'Save variant');
    await expect(row).toContainText('Low stock');
    await tab('Tax & invoices');
    await open(admin, 'Add jurisdiction');
    const tax = admin.locator('[data-operation=add]');
    await fill(tax, {
      name: 'Sample zone',
      low: '2000',
      high: '2000',
      bps: '1000',
    });
    await tax.locator('[name=mode]').selectOption('exclusive');
    await send(admin, tax, 'Save rule');
    await expect(admin.locator('main')).toContainText('Sample zone');
    await tab('Financials');
    await open(row, 'Edit cost');
    await fill(row, { cents: '350' });
    await send(admin, row, 'Save cost');
    await expect(row).toContainText('$3.50');
    await tab('Employees');
    await open(admin, 'Invite employee');
    const invite = admin.locator('[data-operation=invite]');
    await fill(invite, {
      email: 'staff@sample.test',
      department: 'Distribution',
      responsibility: 'Deliver parcels',
    });
    await send(admin, invite, 'Invite employee');
    await expect(admin.locator('main')).toContainText('Invited');
    await tab('Marketing');
    await open(admin, 'Search and social metadata');
    await open(admin, 'Paper puzzle');
    const seo = admin.locator('form[data-operation=seo]:visible');
    await fill(seo, { title: 'Paper craft', description: 'Original sample' });
    await send(admin, seo, 'Save metadata');
    await mobile.goto('/');
    await click(mobile, 'Account');
    await click(panel, 'Register by email');
    await fill(panel, { email });
    await click(panel, 'Send link');
    await expect(panel).toContainText('Check your email');
    child.stdin.write(email + '\n');
    const url = (await lines.next()).value;
    await mobile.goto(baseURL + url);
    await fill(panel, { password });
    await click(panel, 'Confirm email and password');
    await fill(panel, { email, password });
    await click(panel, 'Sign in');
    await click(panel, 'Profile & privacy');
    await fill(panel, { name: 'Sam Example' });
    await click(panel, 'Save name');
    await expect(panel.locator('[name=name]')).toHaveAttribute(
      'value',
      'Sam Example'
    );
    await fill(panel, {
      street: '1 Sample St',
      suburb: 'Example',
      state: 'NSW',
      postcode: '2000',
    });
    await click(panel, 'Save address');
    await expect(panel).toContainText('1 Sample St');
    await mobile.goto('/products/' + id);
    await expect(mobile).toHaveTitle('Paper craft');
    await click(mobile, 'Add to cart');
    await expect(mobile.locator('main')).toContainText('Added to your cart.');
    await mobile.goto('/cart');
    await expect(mobile.locator('main')).toContainText('Paper puzzle');
    await mobile.locator('[data-cart-change="1"]').click();
    await expect(mobile.locator('.quantity-buttons b')).toHaveText('2');
    // Keep autofill pending so a slow profile response cannot overwrite typed input.
    const { promise: profileReady, resolve: releaseProfile } =
      Promise.withResolvers();
    await mobile.route(
      '**/api/profile',
      async (route) => {
        await profileReady;
        await route.continue();
      },
      { times: 1 }
    );
    try {
      await Promise.all([
        mobile.waitForRequest('**/api/profile'),
        mobile.goto('/checkout'),
      ]);
      await expect(mobile.locator('main input[name=name]')).toHaveCount(0);
    } finally {
      releaseProfile();
    }
    await click(mobile, 'Use 1 Sample St, Example');
    await expect(mobile.locator('main [name=name]')).toHaveValue('Sam Example');
    await click(mobile, 'Review order');
    await expect(mobile.locator('#quote')).toContainText('$31.95');
    await mobile.screenshot({
      path: 'work/qa-puzzle-checkout.png',
      fullPage: true,
    });
    await click(mobile, 'Continue to demo payment');
    await click(mobile, 'Simulate decline');
    await expect(mobile.locator('main')).toContainText('Test payment declined');
    await click(mobile, 'Simulate payment');
    await expect(mobile.locator('main')).toContainText('Order confirmed');
    await expect(mobile.locator('main')).toContainText('Invoice');
    await mobile
      .locator('main')
      .getByRole('link', { name: 'Track order', exact: true })
      .click();
    await expect(mobile.locator('main')).toContainText('Delivery timeline');
    await tab('Payments');
    await send(admin, admin, 'Reconcile');
    await expect(admin.locator('tbody').first()).toContainText('mock');
    for (const label of [
      'Launch & tasks',
      'Catalog tools',
      'Purchasing',
      'Service desk',
      'Promotions & insights',
      'Bookkeeping',
      'Packing & labels',
    ]) {
      await tab(label);
      await expect(admin.locator('main h1').first()).toHaveText(label);
    }
    await admin
      .locator('details')
      .filter({ has: admin.locator('[data-scan]') })
      .first()
      .locator('summary')
      .first()
      .click();
    const scan = admin.locator('[data-scan]').first();
    const sku = await admin
      .locator('.pick-check [data-sku]')
      .first()
      .getAttribute('data-sku');
    await scan.fill('invalid-SKU');
    await scan.press('Enter');
    await expect(admin.locator('.pick-check output').first()).toContainText(
      'Check this code'
    );
    await scan.fill(sku);
    await scan.press('Enter');
    await expect(admin.locator('.pick-check strong').first()).toContainText(
      '1 /'
    );
    await tab('Shipments');
    await open(admin, 'Dispatch');
    await fill(admin.locator('[data-operation=dispatch]'), {
      carrier: 'Sample Post',
      tracking: 'BOX-01',
    });
    await send(admin, admin, 'Dispatch');
    await open(admin, 'Confirm delivery');
    await send(admin, admin, 'Confirm delivery');
    await expect(admin.locator('main')).toContainText('Delivered');
    await mobile.reload();
    await click(mobile.locator('main'), 'Request a return');
    await fill(panel, { reason: 'Sample return' });
    await click(panel, 'Submit request');
    await expect(mobile.locator('main')).toContainText('Return requested');
    await tab('Orders');
    await click(admin, 'View order');
    await admin.locator('[name=restock]').check();
    await click(admin, 'Issue partial refund');
    await expect(admin.locator('main')).toContainText('Refunded $11.00');
    await click(admin, 'Confirm full refund');
    await expect(admin.locator('main')).toContainText('Refunded $31.95');
    await click(admin, 'Restock returned items');
    await expect(admin.locator('main')).toContainText(
      'Returned items restocked'
    );
    await tab('Email');
    await expect(admin.locator('main')).toContainText('receipt');
    await tab('Financials');
    await expect(
      admin.locator('.kpi').filter({ hasText: 'Estimated gross profit' })
    ).toContainText('$0.00');
    await expect(row.filter({ hasText: 'Edit cost' })).toContainText('$17.50');
    await expect(admin.locator('#toast')).toBeEmpty();
    await admin.screenshot({ path: 'work/financials.png', fullPage: true });
    await mobile.reload();
    await expect(mobile.locator('main')).toContainText('Credit note');
    expect(
      await mobile.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth
      )
    ).toBeTruthy();
    expect(errors).toEqual([]);
  } finally {
    await admin.close();
    await mobile.close();
    const stopped = once(child, 'exit');
    child.stdin.end();
    await stopped;
  }
});

test('US business, ZIP pricing and tax reach mobile checkout and financials', async ({
  browser,
}) => {
  const child = spawn('python', ['-u', '-m', 'checks.commerce_demo', '--us'], {
    stdio: ['pipe', 'pipe', 'inherit'],
  });
  const lines = createInterface({ input: child.stdout })[
    Symbol.asyncIterator
  ]();
  const baseURL = (await lines.next()).value;
  const admin = await browser.newPage({
    baseURL,
    viewport: { width: 1440, height: 900 },
  });
  const mobile = await browser.newPage({
    baseURL,
    viewport: { width: 375, height: 812 },
  });
  const errors = [];
  for (const page of [admin, mobile])
    page.on('pageerror', (e) => errors.push(e.message));
  try {
    await admin.goto('/admin');
    await fill(admin.locator('main'), {
      email: 'dispatch@foamfield.test',
      password: 'demo-dispatch',
    });
    await click(admin, 'Sign in');
    await click(admin, 'US market');
    const profile = admin.locator('[data-operation=business]');
    await profile.locator('[name=company]').fill('Sample Books LLC');
    await profile
      .locator('[name=timezone]')
      .selectOption('America/Los_Angeles');
    await send(admin, profile, 'Save business details');
    await expect(profile.locator('[name=company]')).toHaveValue(
      'Sample Books LLC'
    );
    admin.on('dialog', (d) => d.accept());
    const review = admin.locator('details.ops-fold').filter({hasText: 'Commander'}).first();
    await review.locator('summary').click();
    await review.locator('[name=route]').selectOption({label: 'Store parcel (flagged products)'});
    await fill(review, {age: '18', stateAges: 'MA 21', warning: 'Fictional product warning', denyCities: 'MA Cambridge'});
    await review.locator('[name=hazmat]').check();
    await review.locator('[name=prop65]').check();
    await send(admin, review, 'Save product review');
    // A previous save's toast can linger while this dashboard refreshes.
    await expect(review.locator('summary')).toContainText('Store parcel (flagged products)');
    await open(admin, 'Add shipping zone');
    const zone = admin.locator('[data-operation=zone]').first();
    await fill(zone, {
      name: 'Test ZIP',
      states: 'MA',
      low: '02108',
      high: '02108',
      fee: '3.25',
    });
    await zone.locator('[name=ground]').check();
    await send(admin, zone, 'Create zone');
    await expect(
      admin.locator('summary').filter({ hasText: 'Test ZIP' })
    ).toBeVisible();
    await click(admin, 'Tax & invoices');
    await open(admin, 'Add jurisdiction');
    const rule = admin.locator('[data-operation=add]').first();
    await rule.locator('[name=state]').selectOption('MA');
    await fill(rule, { name: 'Test rate', rate: '8.875' });
    await send(admin, rule, 'Save rule');
    await expect(
      admin.locator('summary').filter({ hasText: 'Test rate' })
    ).toBeVisible();
    await mobile.goto('/products/commander');
    await expect(mobile.locator('main')).toContainText('Fictional product warning');
    await click(mobile, 'Add to cart');
    await expect(mobile.locator('main')).toContainText('Added to your cart.');
    await mobile.goto('/checkout');
    const form = mobile.locator('main form[data-route-form=review]');
    await fill(form, {
      name: 'Example Buyer',
      email: 'buyer@example.test',
      street: '1 Test Street',
      suburb: 'Boston',
      postcode: '02108-1234',
    });
    await form.locator('[name=state]').selectOption('MA');
    await expect(form).toContainText('Fictional product warning');
    await expect(form).toContainText('California Proposition 65');
    await expect(form.locator('[name=method] option')).toHaveCount(1);
    await expect(form.locator('[name=method] option')).toContainText('Ground');
    await click(mobile, 'Review order');
    await expect(mobile.locator('#quote')).not.toContainText('Total USD');
    await form.getByLabel('I confirm I am at least 21 years old.').check();
    await form.locator('[name=termsAccepted]').check();
    await click(mobile, 'Review order');
    await expect(mobile.locator('#quote')).toContainText('Total USD');
    await expect(mobile.locator('#quote')).toContainText('$30.41');
    await expect(mobile.locator('#quote .review-line strong')).toHaveCSS('white-space', 'nowrap');
    await expect(mobile.locator('#quote')).not.toContainText('Discount');
    await mobile.screenshot({
      path: 'work/qa-us-checkout.png',
      fullPage: true,
    });
    await expect(mobile.locator('body')).not.toContainText('AUD');
    expect(
      await mobile.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth
      )
    ).toBe(true);
    await click(mobile, 'Continue to demo payment');
    await click(mobile, 'Simulate payment');
    await expect(mobile.locator('main')).toContainText('Order confirmed');
    await click(admin, 'Financials');
    await expect(admin.locator('main')).toContainText('America/Los_Angeles');
    await expect(admin.locator('main')).toContainText('$30.41');
    await click(admin, 'Tax & invoices');
    const report = admin.locator('.ops-card').filter({ hasText: 'Sales by destination state' });
    await expect(report).toContainText('MA');
    await expect(report).toContainText('$28.20');
    await expect(report).toContainText('$2.21');
    expect(errors).toEqual([]);
  } finally {
    child.stdin.end();
    await admin.close();
    await mobile.close();
  }
});

test('sellable prices, missing pages, shared cart edits and withdrawn products', async ({
  browser,
}) => {
  const child = spawn(
    'python',
    ['-u', '-m', 'checks.commerce_demo', '--us', '--clean', '--cart'],
    { stdio: ['pipe', 'pipe', 'inherit'] }
  );
  const lines = createInterface({ input: child.stdout })[
    Symbol.asyncIterator
  ]();
  const baseURL = (await lines.next()).value;
  expect(baseURL).toMatch(/^http:\/\/127\.0\.0\.1:/);
  const context = await browser.newContext({
    baseURL,
    viewport: { width: 390, height: 844 },
  });
  try {
    const first = await context.newPage();
    await first.goto('/collections');
    const listing = first
      .locator('#collection-grid .card')
      .filter({ hasText: 'Notebook' });
    await expect(listing).toContainText('$20.00');
    await expect(listing).not.toContainText('$10.00');
    expect((await first.goto('/products/unknown')).status()).toBe(404);
    await expect(
      first.getByRole('link', { name: 'Browse available products' })
    ).toBeVisible();
    await first.goto('/products/puzzle');
    const add = async (page) => {
      const [res] = await Promise.all([
        page.waitForResponse(
          (r) =>
            r.url().endsWith('/api/basket') && r.request().method() === 'POST'
        ),
        click(page, 'Add to cart'),
      ]);
      expect(res.status()).toBe(200);
    };
    await add(first);
    const second = await context.newPage();
    await second.goto('/products/notebook');
    await second.locator('select[name=variant]').selectOption('large');
    await expect(second.locator('.product-price')).toHaveText('$20.00');
    await Promise.all([add(first), add(second)]);
    await second.goto('/cart');
    await expect(second.locator('#count')).toHaveText('3');
    await expect(second.locator('main')).toContainText('$50.00');
    const checkDelivery = async (page, localCount) => {
      await page.goto('/checkout');
      await page.locator('main [name=postcode]').fill('02108');
      await page.locator('main [name=state]').selectOption('MA');
      const methods = page.locator('main [name=method]');
      await expect(methods.locator('option[value=parcel]')).toHaveCount(1);
      await expect(methods.locator('option[value=local]')).toHaveCount(localCount);
    };
    await checkDelivery(second, 0);
    child.stdin.write('archive\n');
    expect((await lines.next()).value).toBe('archived');
    await first.goto('/cart');
    await expect(first.locator('main')).toContainText('no longer available');
    await expect(first.locator('.shop-cart-item')).toHaveCount(1);
    await checkDelivery(first, 1);
  } finally {
    await context.close();
    const stopped = once(child, 'exit');
    child.stdin.end();
    await stopped;
  }
});

async function privateFixture(browser, run) {
  const child = spawn(
    'python',
    ['-u', '-m', 'checks.commerce_demo', '--us', '--clean', '--privacy'],
    { stdio: ['pipe', 'pipe', 'inherit'] }
  );
  const lines = createInterface({ input: child.stdout })[
    Symbol.asyncIterator
  ]();
  const baseURL = (await lines.next()).value;
  expect(baseURL).toMatch(/^http:\/\/127\.0\.0\.1:/);
  const context = await browser.newContext({ baseURL });
  try {
    await run(context);
  } finally {
    await context.close();
    const stopped = once(child, 'exit');
    child.stdin.end();
    await stopped;
  }
}
const sampleLogin = async (
  page,
  path,
  email,
  password = 'fictional session password'
) => {
  await page.goto(path);
  await fill(page.locator('main'), { email, password });
  await click(page.locator('main'), 'Sign in');
};

for (const action of ['sign out', 'delete account', 'expire session']) {
  test(
    'Open tabs forget private addresses on ' + action,
    async ({ browser }) => {
      await privateFixture(browser, async (context) => {
        if (action === 'delete account')
          await context.addInitScript(() => {
            delete window.BroadcastChannel;
          });
        const profile = await context.newPage();
        await sampleLogin(profile, '/account', 'member@sample.test');
        await click(profile, 'Profile & privacy');
        await expect(profile.locator('main')).toContainText(
          '34 Fictional Avenue'
        );
        const other = await context.newPage();
        await other.goto('/account');
        await expect(button(other, 'Sign out')).toBeVisible();
        if (action === 'sign out') await click(other, 'Sign out');
        else if (action === 'delete account') {
          other.on('dialog', (dialog) => dialog.accept());
          await click(other, 'Profile & privacy');
          await open(other, 'Delete account');
          await fill(other.locator('main'), {
            password: 'fictional session password',
          });
          await click(other, 'Delete permanently');
        } else {
          await context.clearCookies();
          await profile.bringToFront();
          await profile.evaluate(() =>
            window.dispatchEvent(new Event('focus'))
          );
        }
        await expect(button(profile, 'Sign in')).toBeVisible();
        await expect(profile.locator('body')).not.toContainText(
          '34 Fictional Avenue'
        );
        await expect(profile.locator('body')).not.toContainText(
          'member@sample.test'
        );
        if (action !== 'expire session')
          await expect(button(other, 'Sign in')).toBeVisible();
      });
    }
  );
}
test('Limited employee can complete their assigned work in admin', async ({
  browser,
}) => {
  await privateFixture(browser, async (context) => {
    const employee = await context.newPage();
    await sampleLogin(employee, '/admin', 'employee@sample.test');
    await expect(employee.locator('main h1')).toHaveText('My tasks');
    await expect(employee.locator('#admin-nav button')).toHaveCount(1);
    await expect(employee.locator('main')).toContainText(
      'Check sample parcels'
    );
    await click(employee, 'Mark complete');
    await expect(employee.locator('main')).toContainText('No open tasks.');
    await employee.reload();
    await expect(employee.locator('main')).toContainText('No open tasks.');
  });
});
test('Service desk keeps outstanding requests visible with hundreds of newer cases', async ({
  browser,
}) => {
  await privateFixture(browser, async (context) => {
    const admin = await context.newPage();
    await sampleLogin(
      admin,
      '/admin?section=care',
      'dispatch@foamfield.test',
      'demo-dispatch'
    );
    await expect(admin.locator('main h1')).toHaveText('Service desk');
    await expect(admin.locator('main summary').first()).toContainText(
      'REQ-EARLY'
    );
    await admin.getByRole('link', { name: 'Next', exact: true }).click();
    await expect(admin.locator('main')).toContainText('Page 2 of 8');
    await admin.getByRole('link', { name: 'Open cases', exact: true }).click();
    const cases = admin.locator('main .operations > details > summary');
    await expect(cases).toHaveCount(1);
    await expect(cases).toContainText('REQ-EARLY');
    await cases.click();
    await expect(admin.locator('main')).toContainText('Earlier task');
  });
});

test('US checkout with a simulated AcceptUI form uses a single-use token', async ({browser}) => {
  const child = spawn('python', ['-u','-m','checks.commerce_demo','--gateway','--clean'], {stdio:['pipe','pipe','inherit']});
  const lines = createInterface({input:child.stdout})[Symbol.asyncIterator]();
  const baseURL = (await lines.next()).value;
  const page = await browser.newPage({baseURL,viewport:{width:390,height:844}});
  let requests = 0;
  try {
    await page.route('https://jstest.authorize.net/v3/AcceptUI.js', route => route.fulfill({
      contentType:'application/javascript',
      body:`document.querySelector('.AcceptUI').addEventListener('click', () => {
        window.storeCardResponse({messages:{resultCode:'Ok'},opaqueData:{
          dataDescriptor:'COMMON.ACCEPT.INAPP.PAYMENT',dataValue:'fake_payment_token_used_only_in_automated_tests'}});
      });`
    }));
    page.on('request', req => {if (req.url().endsWith('/api/checkout')) requests++;});
    await page.goto('/products/book');
    await expect(page.locator('footer')).toContainText('555-0100');
    await expect(page.locator('footer')).not.toContainText('Hasbro');
    await expect(page.locator('[name=variant]')).toBeHidden();
    await page.locator('.compact-menu summary').first().click();
    await expect(page.locator('.compact-menu')).toHaveAttribute('open','');
    await page.keyboard.press('Escape');
    await page.getByLabel('Quantity').fill('3');
    await click(page,'Add to cart');
    await expect(page.locator('#count')).toHaveText('3');
    await page.goto('/cart');
    await expect(page.locator('.basket-line')).toContainText('$30.00');
    await expect(page.locator('.basket-line .line-photo')).toBeVisible();
    await expect(page.locator('.delivery-progress')).toContainText('threshold reached');
    await click(page,'Remove');
    await expect(page.locator('#count')).toHaveText('0');
    await page.goto('/products/book');
    await click(page,'Add to cart');
    await expect(page.locator('#count')).toHaveText('1');
    await page.goto('/checkout');
    await expect(page.locator('header,footer')).toHaveCount(0);
    const form = page.locator('[data-route-form=review]');
    await fill(form,{name:'Sample Customer',email:'buyer@example.test',street:'12 Fiction Road',suburb:'Boston',postcode:'02108'});
    await form.locator('[name=state]').selectOption('MA');
    await expect(form.locator('[name=street]')).toHaveCSS('font-size','16px');
    await form.locator('[name=termsAccepted]').check();
    await click(page,'Review order');
    await expect(page.locator('#quote')).toContainText('PAPER TEST');
    await expect(page.locator('#quote .line-photo')).toBeVisible();
    await click(page,'Enter card securely');
    await expect(page).toHaveURL(/track=/);
    expect(requests).toBe(1);
  } finally {
    child.stdin.end();
    await page.close();
  }
});
