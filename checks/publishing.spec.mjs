import { expect, test } from '@playwright/test';
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { once } from 'node:events';

// Original geometric puzzle artwork drawn in the test. No external images.
async function art(page, kind) {
  const data = await page.evaluate((kind) => {
    const canvas = document.createElement('canvas');
    canvas.width = kind === 'banner' ? 1600 : 720;
    canvas.height = kind === 'banner' ? 630 : 720;
    if (kind === 'mobile') {
      canvas.width = 780;
      canvas.height = 1000;
    }
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#163e39';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.translate(
      kind === 'banner' ? 1160 : 360,
      kind === 'banner' ? 312 : 360
    );
    const palette = [
      '#ffb694',
      '#f4ebc3',
      '#ff6949',
      '#fbd474',
      '#78b6aa',
      '#1a5553',
    ];
    const disc = (x, y, r, c) => {
      ctx.fillStyle = c;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, 2 * Math.PI);
      ctx.fill();
    };
    if (kind === 'banner') {
      disc(182, 32, 413, '#305e52');
      disc(168, 25, 354, '#47786a');
      ctx.rotate(-0.12);
    }
    if (kind === 'mobile') {
      ctx.translate(20, 390);
      disc(24, 40, 345, '#305e52');
      disc(42, 50, 296, '#47786a');
      ctx.rotate(-0.1);
      ctx.scale(0.78, 0.78);
    }
    if (kind.startsWith('product')) {
      const n = Number(kind.at(-1));
      palette.push(...palette.splice(0, n));
      ctx.rotate((n * Math.PI) / 2);
    }
    const w = kind === 'icon' ? 220 : 126;
    ctx.translate(-2 * w, -2 * w);
    for (let i = 0; i < 16; i++) {
      const x = (i % 4) * w,
        y = Math.floor(i / 4) * w;
      ctx.save();
      ctx.translate(x + w / 2, y + w / 2);
      ctx.rotate((i * Math.PI) / 2);
      ctx.beginPath();
      ctx.roundRect(-w / 2 + 2, -w / 2 + 2, w - 4, w - 4, 6);
      ctx.clip();
      ctx.fillStyle = palette[(i * 5 + 1) % 6];
      ctx.fillRect(-w / 2, -w / 2, w, w);
      disc(-w / 2, -w / 2, w, palette[(i * 5 + 4) % 6]);
      disc(-w / 2, -w / 2, w * 0.6, palette[(i * 5 + 3) % 6]);
      if (i % 3 === 0) disc(w / 4, w / 4, w * 0.19, palette[i % 6]);
      ctx.restore();
    }
    return canvas.toDataURL().split(',')[1];
  }, kind);
  return {
    name: kind + '.png',
    mimeType: 'image/png',
    buffer: Buffer.from(data, 'base64'),
  };
}

test('an owner transforms the legacy draft into a fictional puzzle shop and publishes it on loopback', async ({
  browser,
}) => {
  test.setTimeout(120000);
  const child = spawn('python', ['-u', '-m', 'checks.publishing_demo'], {
    stdio: ['pipe', 'pipe', 'inherit'],
  });
  const done = once(child, 'exit');
  const lines = createInterface({ input: child.stdout })[
    Symbol.asyncIterator
  ]();
  const [baseURL, user, password] = JSON.parse((await lines.next()).value);
  expect(baseURL).toMatch(/^http:\/\/127\.0\.0\.1:/);
  const admin = await browser.newPage({
    baseURL,
    viewport: { width: 1550, height: 1020 },
  });
  const visitor = await browser.newPage({
    baseURL,
    viewport: { width: 1440, height: 960 },
  });
  admin.setDefaultTimeout(5500);
  visitor.setDefaultTimeout(5500);
  const errors = [];
  for (const p of [admin, visitor])
    p.on('pageerror', (e) => errors.push(e.message));
  admin.on('dialog', (d) => d.accept());
  const cms = admin.locator('.cms');
  const preview = admin.frameLocator('iframe');
  const button = (name, root = cms) =>
    root.getByRole('button', { name, exact: true });
  const click = (name, root) => button(name, root).click();
  const field = (label, root = cms) => root.getByLabel(label, { exact: true });
  const fill = (label, value, root) => field(label, root).fill(value);
  const select = (label, value, root) =>
    (root || cms)
      .getByRole('combobox', { name: label, exact: true })
      .selectOption(value);
  const tab = (name) => click(name, cms.locator('.cms-tabs'));
  const snapshot = async (page, name) => {
    if (!process.env.THEME_SCREENSHOTS) return;
    await page.evaluate(async () => {
      window.scrollTo(0, 0);
      for (const doc of [
        document,
        ...[...document.querySelectorAll('iframe')].map(
          (f) => f.contentDocument
        ),
      ]) {
        await doc.fonts.ready;
        await Promise.all([...doc.images].map((img) => img.decode()));
      }
    });
    await expect(page.locator('#toast')).toBeEmpty();
    await page.screenshot({ path: 'docs/theme-' + name + '.png' });
  };
  async function upload(label, kind) {
    const photo = await art(admin, kind);
    await click(label);
    const dialog = admin.getByRole('dialog');
    await dialog.locator('input[type=file]').setInputFiles(photo);
    await fill('Alternative text', 'Geometric paper tiles', dialog);
    await select('Rights status', 'owned', dialog);
    await fill('Source or creator', 'Synthetic browser fixture', dialog);
    await fill(
      'Licence or permission record',
      'Original QA drawing for isolated test',
      dialog
    );
    await click('Add to library', dialog);
    await expect(dialog).toHaveCount(0);
  }
  async function create(type, title, slug, body) {
    await select('New page template', type);
    await click('Create page');
    await fill('Page title', title);
    await fill('URL slug', slug);
    if (body) await fill('Description', body);
    await select('Page status', 'published');
  }
  async function publish() {
    await click('Save draft');
    await expect(cms.locator('.cms-state')).toContainText('Draft');
    await click('Review & publish');
    await expect(button('Confirm publication')).toBeDisabled();
    await expect(preview.locator('.hero')).toContainText('Time to play');
    await cms.locator('#rights-checked').check();
    await click('Confirm publication');
    await expect(cms.locator('.cms-state')).toContainText('Published');
  }
  try {
    await admin.goto('/admin');
    await fill('Email', user, admin);
    await fill('Password', password, admin);
    await click('Sign in', admin);
    await click('Products', admin);
    const titles = ['Colour Study', 'Garden Tiles', 'Moonrise', 'Daybreak'];
    for (const [index, title] of titles.entries()) {
      await click('Add product', admin);
      const modal = admin.getByRole('dialog');
      for (const [label, value] of Object.entries({
        'Product name': title,
        Series: 'Studio editions',
        'Price (USD)': '25',
        'Key feature': '16 pieces',
        Description: 'A geometric paper puzzle.',
      }))
        await fill(label, value, modal);
      await fill('Category', 'Puzzles', modal);
      await modal
        .locator('input[type=file]')
        .setInputFiles(await art(admin, 'product' + index));
      await click('Save product', modal);
      await expect(modal).not.toBeVisible();
    }
    await click('Storefront Editor', admin);
    await expect(preview.locator('h1')).toContainText('GEAR UP.');
    await tab('Global Branding');
    await click('Start clean');
    await fill('Website name', 'Paper Arc');
    await fill('Title suffix', 'Puzzles in colour');
    await select('Heading font', 'Georgia');
    await select('Buttons', 'pill');
    await fill('Primary hex', '#163e39');
    await fill('Secondary hex', '#ffb694');
    await fill('Background hex', '#fcfaf2');
    await fill('Header hex', '#fcfaf2');
    await upload('Upload favicon', 'icon');
    await tab('Homepage');
    await fill('Heading', 'The puzzle shelf');
    await tab('Banners');
    await click('Add banner');
    await upload('Upload desktop image', 'banner');
    await upload('Upload mobile image', 'mobile');
    await fill('Eyebrow', 'PAPER ARC   /   STUDIO EDITIONS');
    await fill('Heading', 'Time to play');
    await fill(
      'Description',
      'Explore colour and shape, one paper puzzle at a time.'
    );
    await fill('Opacity (%)', '0');
    await fill('Desktop minimum height (px)', '536');
    await click('Mobile');
    await fill('Mobile minimum height (px)', '500');
    await expect(preview.locator('.hero')).toHaveCSS('min-height', '500px');
    await click('Desktop');
    await tab('Homepage');
    await click('Move Hero banner up');
    await select('Section type', 'cards');
    await click('Add section');
    await fill('Heading', 'From the studio');
    const entries = cms.locator('.cms-entry');
    await entries.first().locator('summary').click();
    await fill('Block title', 'Meet the makers');
    await fill('Button label', 'Read our story');
    await click('Add block');
    await fill('Block title', 'Browse the collection', entries.last());
    await fill('Button label', 'All puzzles', entries.last());
    await select('Link to', { label: 'Collection · Puzzles' }, entries.last());
    await tab('Homepage');
    await click('Duplicate Browse the collection');
    await click('Remove Browse the collection', entries.last());
    await button('Move Browse the collection up').press('Enter');
    await expect(entries.first().locator('summary')).toHaveText(
      'Browse the collection'
    );
    await tab('Pages');
    await create('about', 'Our studio', 'studio', 'A **paper** puzzle studio.');
    await fill('SEO title', 'About Paper Arc');
    await select('Section type', 'slideshow');
    await click('Add section');
    await fill('Heading', 'Behind the scenes');
    await fill('Rotation seconds (0 for manual)', '0');
    await entries.first().locator('summary').click();
    await fill('Block title', 'Colour palettes', entries.first());
    await select('Block image', { label: 'banner.png' }, entries.first());
    await click('Add block');
    await fill('Block title', 'Tile details', entries.last());
    await select('Block image', { label: 'icon.png' }, entries.last());
    await select('Section type', 'faq');
    await click('Add section');
    await entries.first().locator('summary').click();
    await fill('Block title', 'How many pieces?', entries.first());
    await fill('Block description', 'Sixteen tiles.', entries.first());
    await create(
      'contact',
      'Get in touch',
      'contact-us',
      'Ask us about a puzzle.'
    );
    await create(
      'privacy',
      'Privacy',
      'privacy',
      'Synthetic policy text approved for this test.'
    );
    await field('Merchant has approved this policy').check();
    await click('Duplicate page');
    await click('Archive page');
    await tab('Homepage');
    await click('Cards');
    await entries.last().locator('summary').click();
    await select('Link to', { label: 'Page · Our studio' }, entries.last());
    await tab('Header and Navigation');
    await field('Sticky header').check();
    await select('Mobile menu', 'drawer');
    await click('Add link');
    await fill('Link label', 'Discover', entries.last());
    await click('Add child link', entries.last());
    await fill('Link label', 'Studio journal', entries.last());
    await select('Link to', { label: 'Page · Our studio' }, entries.last());
    await tab('Header and Navigation');
    await click('Move Discover up');
    await tab('Announcement Bar');
    await field('Show announcements').check();
    await field('Allow dismissal').check();
    await field('Rotate automatically').check();
    await fill('Seconds per message', '60');
    await fill('Background hex', '#163e39');
    await fill('Text hex', '#fcfaf2');
    await click('Add announcement');
    await fill(
      'Announcement text',
      'Discover the Studio Editions',
      entries.last()
    );
    await select('Link to', { label: 'Collections' }, entries.last());
    await click('Add announcement');
    await fill(
      'Announcement text',
      'Made for puzzle afternoons',
      entries.last()
    );
    await tab('Footer');
    await fill('Description', 'Paper puzzles and studio notes.');
    await fill('Copyright', '© Paper Arc');
    await field('Show supported payment method').check();
    await click('Add profile');
    await fill('Link label', 'Studio social', entries.last());
    await fill('Profile URL', 'https://social.example/studio', entries.last());
    await tab('Page Templates');
    await select('Template', 'cart');
    await fill('Template heading', 'Puzzle basket');
    await select('Template', 'collection');
    await fill('Template heading', 'Studio shop');
    await select('Template', 'product');
    await fill('Introduction', 'Paper Arc editions');
    await expect(preview.locator('.product-columns h1')).toHaveText(
      'Colour Study'
    );
    await tab('Homepage');
    await expect(preview.locator('.hero')).toContainText('Time to play');
    await snapshot(admin, 'editor');
    await visitor.goto('/');
    await expect(visitor.locator('body')).not.toContainText('Paper Arc');
    await publish();
    await visitor.reload();
    await expect(visitor).toHaveTitle(/Paper Arc/);
    await expect(visitor.locator('body')).not.toContainText(
      /Foam Field|Nerf|Storefront demo|Privacy copy/i
    );
    await expect(visitor.locator('.hero')).toContainText('Time to play');
    await expect(visitor.locator('footer')).toContainText('© Paper Arc');
    await expect(visitor.locator('footer')).toContainText('Secure hosted card checkout');
    await expect(
      visitor.getByRole('link', { name: 'Studio social' })
    ).toHaveAttribute('href', 'https://social.example/studio');
    await expect(visitor.locator('.card-name')).toHaveText(titles);
    await expect(visitor.locator('nav[aria-label=Main]').first()).toHaveText(
      /ShopDiscover.*Track order/
    );
    await snapshot(visitor, 'desktop');
    await click('Next', visitor);
    await expect(visitor.getByText('Made for puzzle afternoons')).toBeVisible();
    await click('Dismiss announcement', visitor);
    await visitor.getByRole('link', { name: 'Read our story' }).click();
    await expect(visitor).toHaveTitle('About Paper Arc');
    await expect(visitor.locator('main strong')).toHaveText('paper');
    await click('Next', visitor.locator('.theme-slideshow'));
    await expect(visitor.getByText('Tile details')).toBeVisible();
    await visitor.getByText('How many pieces?').click();
    await expect(visitor.getByText('Sixteen tiles.')).toBeVisible();
    const product = await visitor.goto('/collections');
    expect(product.ok()).toBeTruthy();
    await expect(visitor.locator('h1')).toHaveText('Studio shop');
    await visitor.locator('.card-link').first().click();
    await expect(visitor.locator('main')).toContainText('Paper Arc editions');
    await visitor.goto('/cart');
    await expect(visitor.locator('h1')).toHaveText('Puzzle basket');
    await visitor.goto('/checkout');
    await expect(
      visitor.getByRole('link', { name: 'Privacy' })
    ).toHaveAttribute('href', '/pages/privacy');
    await visitor.goto('/pages/contact-us');
    await fill('Email', 'sample@paper.test', visitor);
    await fill('Message', 'Question about a puzzle.', visitor);
    await click('Send message →', visitor);
    await expect(visitor.getByRole('dialog')).toContainText('Request received');
    await visitor.setViewportSize({ width: 390, height: 844 });
    await visitor.goto('/');
    await snapshot(visitor, 'mobile');
    await visitor
      .locator('summary:visible')
      .getByText('Menu', { exact: true })
      .or(visitor.locator('summary:visible').filter({ hasText: 'Menu' }))
      .first()
      .click();
    await visitor
      .locator('summary:visible')
      .filter({ hasText: 'Discover' })
      .click();
    await visitor.getByRole('link', { name: 'Studio journal' }).click();
    await expect(visitor).toHaveURL(/\/pages\/studio$/);
    await admin.reload();
    await expect(admin).toHaveTitle(/Paper Arc Admin/);
    await click('Pages', admin.locator('#admin-nav'));
    await fill('URL slug', 'journal');
    await publish();
    await visitor.goto('/pages/studio');
    await expect(visitor).toHaveURL(/\/pages\/journal$/);
    await cms
      .locator('.cms-history li')
      .first()
      .getByText('Compare', { exact: true })
      .click();
    await click('Close', admin.getByRole('dialog'));
    await click('Roll back');
    await cms.locator('#rights-checked').check();
    await click('Confirm publication');
    await expect(cms.locator('.cms-history li').first()).toContainText(
      'Rolled back'
    );
    await visitor.goto('/pages/journal');
    await expect(visitor).toHaveURL(/\/pages\/studio$/);
    expect(errors).toEqual([]);
  } finally {
    child.stdin.end();
    await Promise.all([visitor.close(), admin.close(), done]);
  }
});
