import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

const productName = 'Nerf Elite 2.0 Commander RD-6';
const productRoute = '/products/commander';
const dialog = (page) => page.getByRole('dialog');

async function expectNoOverflow(page) {
  await expect
    .poll(() =>
      page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
    )
    .toBeLessThanOrEqual(1);
}

async function expectAccessible(page) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze();
  expect(
    results.violations.map(({ id, nodes }) => ({
      id,
      elements: nodes.map(({ target }) => target),
    }))
  ).toEqual([]);
}

test('storefront and public admin entry render without failed resources or horizontal overflow', async ({
  page,
}) => {
  const failures = [];
  page.on('pageerror', (error) => failures.push(error.message));
  page.on('requestfailed', (request) => failures.push(request.url()));
  page.on('response', (response) => {
    if (!response.ok() && response.status() >= 400)
      failures.push(response.url());
  });

  for (const [route, heading] of [
    ['/', /gear up.*game on/i],
    ['/collections', 'Shop Nerf toys'],
    [productRoute, productName],
    ['/tracking', 'Track your order'],
    ['/admin', 'Store admin'],
  ]) {
    await page.goto(route);
    await expect(
      page.getByRole('main').getByRole('heading', { level: 1, name: heading })
    ).toBeVisible();
    await page.evaluate(async () => {
      await document.fonts.ready;
      await Promise.all(Array.from(document.images, (image) => image.decode()));
    });
    await expectNoOverflow(page);
  }
  expect(failures).toEqual([]);
});

test('resource, store locator and delivery information can be opened and used', async ({
  page,
}) => {
  await page.goto('/collections');
  await page
    .getByRole('navigation', { name: 'Main' })
    .getByRole('link', { name: 'Resources' })
    .click();
  await expect(page).toHaveURL(/\/#guides$/);
  await expect(
    page.getByRole('heading', { name: 'Ready for game day?' })
  ).toBeVisible();

  await page.getByRole('button', { name: /Product resources/ }).click();
  await expect(dialog(page)).toHaveAccessibleName('Product resources');
  await expect(
    dialog(page).getByRole('link', { name: /Hasbro product manuals/ })
  ).toHaveAttribute('href', 'https://instructions.hasbro.com/');
  await dialog(page).getByText('Which darts fit my blaster?').click();
  await expect(dialog(page).getByText(/compatible dart type/)).toBeVisible();
  await dialog(page).getByRole('button', { name: 'Close' }).click();

  await page
    .getByRole('navigation', { name: 'Main' })
    .getByRole('button', { name: 'Find a store' })
    .click();
  await expect(dialog(page)).toHaveAccessibleName('Find a store');
  await dialog(page)
    .getByRole('searchbox', { name: 'Search by postcode or suburb' })
    .fill('2000');
  await expect(dialog(page).getByText(/No stores found/)).toBeVisible();
  await dialog(page).getByRole('button', { name: 'Close' }).click();

  await page.getByRole('button', { name: 'Delivery areas' }).click();
  await expect(dialog(page)).toHaveAccessibleName('Shipping & local delivery');
  await dialog(page).getByLabel('Check your postcode').fill('2000');
  await dialog(page)
    .getByRole('button', { name: 'Check local delivery' })
    .click();
  await expect(dialog(page).getByRole('status')).toHaveText(
    'Local employee delivery is available.'
  );
  await dialog(page).getByRole('link', { name: 'Track an order' }).click();
  await expect(page).toHaveURL(/\/tracking$/);
  await expect(
    page.getByRole('heading', { name: 'Track your order' })
  ).toBeVisible();
});

test('catalog controls and gallery work at this viewport', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Darts & gear' }).click();
  await expect(
    page.getByRole('button', { name: 'Darts & gear' })
  ).toHaveAttribute('aria-pressed', 'true');
  await expect(page.locator('#products article')).toHaveCount(1);

  await page.getByRole('link', { name: 'Search', exact: true }).click();
  const search = page.getByRole('searchbox', { name: 'Search', exact: true });
  await expect(search).toBeFocused();
  await search.fill('commander');
  await expect(page.locator('#collection-count')).toHaveText('1 product');
  await page.getByRole('link', { name: productName, exact: true }).click();

  await expect(page).toHaveURL(new RegExp(productRoute + '$'));
  await expect(page.getByRole('heading', { name: productName })).toBeVisible();
  await page.getByRole('button', { name: 'Retail packaging' }).click();
  const photo = page.getByRole('img', {
    name: productName + ' — Retail packaging',
  });
  await expect(photo).toBeVisible();
  await photo.evaluate((image) => image.decode());
  await expectNoOverflow(page);
});

test('keyboard skip link, dialog focus and reduced-motion preference', async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');
  await page.keyboard.press('Tab');
  const skip = page.getByRole('link', { name: 'Skip to content' });
  await expect(skip).toBeFocused();
  await expect(skip).toHaveCSS('clip-path', 'none');
  await expect(skip).toHaveCSS('outline-style', 'solid');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('main')).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: /Shop blasters/ })).toBeFocused();

  await page.keyboard.press('Tab');
  const opener = page.getByRole('button', { name: 'Compare blasters' });
  await expect(opener).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(dialog(page)).toHaveAccessibleName('Compare blasters');
  await expect(
    dialog(page).getByRole('button', { name: 'Close' })
  ).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(
    dialog(page).getByRole('link', { name: productName })
  ).toBeFocused();
  await expect(dialog(page).getByRole('link', { name: productName })).toHaveCSS(
    'outline-style',
    'solid'
  );
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
  await expectNoOverflow(page);
  await page.keyboard.press('Escape');
  await expect(opener).toBeFocused();
});

test('public pages and informational dialogs pass axe WCAG A and AA checks', async ({
  page,
}) => {
  for (const [route, heading] of [
    ['/', /gear up.*game on/i],
    ['/collections', 'Shop Nerf toys'],
    [productRoute, productName],
    ['/tracking', 'Track your order'],
    ['/admin', 'Store admin'],
  ]) {
    await page.goto(route);
    await expect(
      page.getByRole('heading', { level: 1, name: heading })
    ).toBeVisible();
    await expectAccessible(page);
  }

  await page.goto('/');
  for (const [button, heading] of [
    [/Product resources/, 'Product resources'],
    ['Compare blasters', 'Compare blasters'],
    ['Delivery areas', 'Shipping & local delivery'],
  ]) {
    await page
      .getByRole('button', { name: button, exact: typeof button === 'string' })
      .click();
    await expect(dialog(page)).toHaveAccessibleName(heading);
    await expectAccessible(page);
    await dialog(page).getByRole('button', { name: 'Close' }).click();
  }
});
