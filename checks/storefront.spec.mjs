import { readFileSync } from 'node:fs';
import AxeBuilder from '@axe-core/playwright';
import { expect, test as base } from '@playwright/test';

const demoCatalog = JSON.parse(
  readFileSync(new URL('../catalog.json', import.meta.url), 'utf8')
);
const productName = 'Nerf Elite 2.0 Commander RD-6';
const productRoute = '/products/commander';
const dialog = (page) => page.getByRole('dialog');
const publicPages = [
  ['/', /gear up.*game on/i],
  ['/collections', 'Shop'],
  [productRoute, productName],
  ['/tracking', 'Track your order'],
  ['/admin', 'Store admin'],
];

const test = base.extend({
  page: async ({ page }, use) => {
    const failures = [];
    page.on('pageerror', (error) => failures.push(error.message));
    page.on('console', (message) => {
      if (message.type() === 'error') failures.push(message.text());
    });
    page.on('requestfailed', (request) => {
      failures.push(`${request.url()} ${request.failure()?.errorText}`);
    });
    page.on('response', (response) => {
      if (response.status() >= 400)
        failures.push(`${response.status()} ${response.url()}`);
    });
    await use(page);
    expect(failures, 'Browser and resource errors').toEqual([]);
  },
});

async function expectNoOverflow(page) {
  await expect
    .poll(() =>
      page.evaluate(() => document.documentElement.scrollWidth - innerWidth)
    )
    .toBeLessThanOrEqual(1);
}

async function waitForPageAssets(page) {
  await page.evaluate(async () => {
    await document.fonts.ready;
    await Promise.all(Array.from(document.images, (image) => image.decode()));
  });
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
  for (const [route, heading] of publicPages) {
    await page.goto(route);
    await expect(
      page.getByRole('main').getByRole('heading', { level: 1, name: heading })
    ).toBeVisible();
    await waitForPageAssets(page);
    await expectNoOverflow(page);
  }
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
  // Keep the write in flight through the tap on View cart.
  const { promise: pending, resolve: save } = Promise.withResolvers();
  await page.route('**/api/basket', async (route) => {
    if (route.request().method() === 'POST') await pending;
    await route.continue();
  });
  try {
    await page.getByRole('button', { name: 'Add to cart' }).click();
    await page.getByRole('link', { name: /View cart/ }).click();
    await expect(page).toHaveURL(new RegExp(productRoute + '$'));
  } finally {
    save();
  }
  const decrease = page.getByRole('button', { name: /Decrease quantity/ });
  await decrease.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('link', { name: 'Keep shopping' })).toBeFocused();
});

test('all demo catalog links reach their product pages', async ({ page }) => {
  for (const { id, name } of demoCatalog) {
    await test.step(name, async () => {
      await page.goto('/collections');
      const link = page.getByRole('link', { name, exact: true });
      await expect(link).toHaveAttribute(
        'href',
        '/products/' + encodeURIComponent(id)
      );
      await link.click();
      await expect(
        page.getByRole('heading', { name, level: 1, exact: true })
      ).toBeVisible();
      await expect(page.getByRole('img', { name, exact: true })).toBeVisible();
      await waitForPageAssets(page);
      await expectNoOverflow(page);
    });
  }
});

test('guide, company and support navigation opens the intended content', async ({
  page,
}) => {
  await page.goto('/');
  const footer = page.getByRole('navigation', { name: 'Footer' });
  const guides = page.getByRole('region', { name: 'Ready for game day?' });
  for (const [container, entry, title] of [
    [guides, /Set up a play zone/, 'Set up a play zone'],
    [guides, /Play workshops/, 'Play workshops'],
    [guides, /Gift guide/, 'Gift guide'],
    [footer, 'About', 'About Foam Field'],
    [footer, 'Privacy', 'Privacy in the preview'],
    [footer, 'Contact', 'Contact the shop'],
    [footer, 'Product registration', 'Register a product'],
    [footer, 'Warranty request', 'Request warranty help'],
    [footer, 'Partners', 'Retail and affiliate partners'],
    [footer, 'Returns', 'Request a return'],
  ]) {
    await test.step(title, async () => {
      await container.getByRole('button', { name: entry }).click();
      await expect(dialog(page)).toHaveAccessibleName(title);
      if (title === 'Privacy in the preview') {
        await expect(dialog(page)).toContainText(
          'We store your cart on our server'
        );
        await expect(dialog(page)).toContainText(
          'guest cart for up to 30 days'
        );
        await expect(dialog(page)).toContainText('Shippo');
        await expect(dialog(page)).not.toContainText(
          'browser keeps the cart locally'
        );
        await expect(dialog(page)).toContainText(/90 days from submission/);
        await expect(dialog(page)).toContainText(/30 days from signup/);
        await expect(dialog(page)).toContainText(
          /Backups are managed separately/
        );
      }
      await expect
        .poll(() =>
          dialog(page).evaluate(
            (panel) => panel.scrollWidth - panel.clientWidth
          )
        )
        .toBeLessThanOrEqual(1);
      await dialog(page).getByRole('button', { name: 'Close' }).click();
    });
  }
});

test('keyboard skip link, dialog focus and reduced-motion preference', async ({
  page,
  browserName,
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
  const heroLink = page.getByRole('link', { name: /Shop blasters/ });
  const tabsToLinks = await heroLink.evaluate(
    (link) => link === document.activeElement
  );
  if (tabsToLinks) await page.keyboard.press('Tab');
  else expect(browserName).toBe('webkit');

  const opener = page.getByRole('button', { name: 'Compare blasters' });
  await expect(opener).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(dialog(page)).toHaveAccessibleName('Compare blasters');
  await expect(
    dialog(page).getByRole('button', { name: 'Close' })
  ).toBeFocused();
  const productLink = dialog(page).getByRole('link', { name: productName });
  // Some WebKit hosts omit ordinary links from sequential keyboard navigation.
  if (tabsToLinks) await page.keyboard.press('Tab');
  else await productLink.focus();
  await expect(productLink).toBeFocused();
  await expect(productLink).toHaveCSS('outline-style', 'solid');
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
  await expectNoOverflow(page);
  await page.keyboard.press('Escape');
  await expect(opener).toBeFocused();
});

test('public pages and informational dialogs pass axe WCAG A and AA checks', async ({
  page,
}) => {
  for (const [route, heading] of publicPages) {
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
