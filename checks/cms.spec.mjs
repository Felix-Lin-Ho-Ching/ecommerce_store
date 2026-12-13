import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

// Original geometric landscape drawn for this isolated fixture. No downloaded artwork.
async function landscape(page, mobile = false) {
  const png = await page.evaluate((mobile) => {
    const canvas = document.createElement('canvas');
    canvas.width = mobile ? 600 : 1200;
    canvas.height = mobile ? 960 : 600;
    const ctx = canvas.getContext('2d');
    if (mobile) ctx.translate(-380, 0);
    const sky = ctx.createLinearGradient(0, 0, 0, 460);
    sky.addColorStop(0, '#648fe7');
    sky.addColorStop(0.68, '#ff9e7e');
    sky.addColorStop(1, '#ffdb89');
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, 1200, 960);
    ctx.fillStyle = '#ffe6aa';
    ctx.beginPath();
    ctx.arc(850, 225, 94, 0, 2 * Math.PI);
    ctx.fill();
    function shape(colour, points) {
      ctx.fillStyle = colour;
      ctx.beginPath();
      for (const [x, y] of points) ctx.lineTo(x, y);
      ctx.fill();
    }
    for (let i = 0; i < 4; i++) {
      const x = 885 + 46 * i,
        y = 115 - 6 * i - 12 * (i % 2);
      shape('#242e6a', [
        [x - 15, y - 3],
        [x, y + 2],
        [x + 14, y - 6],
        [x, y + 6],
      ]);
    }
    shape('#b86588', [
      [0, 345],
      [450, 224],
      [840, 363],
      [1100, 180],
      [1200, 270],
      [1200, 960],
      [0, 960],
    ]);
    shape('#705797', [
      [0, 130],
      [300, 175],
      [651, 306],
      [910, 393],
      [1200, 293],
      [1200, 960],
      [0, 960],
    ]);
    shape('#364987', [
      [0, 52],
      [350, 216],
      [540, 256],
      [850, 434],
      [1190, 355],
      [1200, 960],
      [0, 960],
    ]);
    shape('#162d62', [
      [0, 0],
      [150, 0],
      [562, 343],
      [780, 490],
      [1200, 370],
      [1200, 960],
      [0, 960],
    ]);
    for (let i = 0; i <= 105; i++) {
      const x = i * 12,
        y = 525 - Math.abs(x - 825) * 0.33;
      const h = 25 + Math.sin(i * 348) * 21 + Math.max(0, x - 980) * 0.64;
      for (let tier = 0; tier < 3; tier++) {
        const w = (tier + 2) * h * 0.06,
          base = y - tier * h * 0.26;
        shape('#101d45', [
          [x - w, base],
          [x, base - h * 0.57],
          [x + w, base],
        ]);
      }
    }
    shape('#101d45', [
      [0, 250],
      [825, 520],
      [1200, 394],
      [1200, 960],
      [0, 960],
    ]);
    if (mobile) {
      const shade = ctx.createLinearGradient(380, 0, 950, 0);
      shade.addColorStop(0, '#101d45ed');
      shade.addColorStop(0.78, '#101d451a');
      ctx.fillStyle = shade;
      ctx.fillRect(380, 0, 600, 960);
    }
    return canvas.toDataURL().split(',')[1];
  }, mobile);
  return {
    name: mobile ? 'Dusk vertical.png' : 'Valley at dusk.png',
    mimeType: 'image/png',
    buffer: Buffer.from(png, 'base64'),
  };
}

test('admin composes, previews, saves, applies and restores a local design', async ({
  page,
  request,
}) => {
  test.setTimeout(90000);
  page.setDefaultTimeout(5000);
  const combo = (name) => page.getByRole('combobox', { name, exact: true });
  const problems = [];
  page.on('pageerror', (error) => problems.push(error.message));
  page.on('console', (msg) => {
    if (msg.type() === 'error') problems.push(msg.text());
  });
  const button = (name) => page.getByRole('button', { name, exact: true });
  const click = (name) => button(name).click();
  const field = (name) => page.getByLabel(name, { exact: true });
  const frame = page.frameLocator('iframe');
  const snap = async (name) => {
    if (!process.env.CMS_SCREENSHOTS) return;
    await page.evaluate(() => {
      window.scrollTo(0, 0);
      return document.fonts.ready;
    });
    await page.locator('iframe').evaluateAll(async (frames) => {
      for (const f of frames) {
        const doc = f.contentDocument;
        await doc.fonts.ready;
        await Promise.all([...doc.images].map((img) => img.decode()));
      }
    });
    await expect(page.locator('#toast')).toBeEmpty();
    await page.screenshot({ path: 'docs/cms-' + name + '.png' });
  };
  const upload = async (label, mobile = false) => {
    const image = await landscape(page, mobile);
    await click(label);
    const modal = page.getByRole('dialog');
    await modal.locator('input[type=file]').setInputFiles(image);
    await field('Alternative text').fill(
      mobile ? 'Vertical view of the valley' : 'Sunset over a pine forest'
    );
    await combo('Rights status').selectOption('demo');
    await field('Source or creator').fill('FOAMFIELD synthetic QA fixture');
    await field('Licence or permission record').fill(
      'Created for local demonstration and QA.'
    );
    await click(label === 'Replace' ? 'Upload replacement' : 'Add to library');
    await expect(modal).toHaveCount(0);
  };
  page.on('dialog', (d) => d.accept());
  await page.goto('/admin');
  await field('Email').fill('dispatch@foamfield.test');
  await field('Password').fill('demo-dispatch');
  await click('Sign in');
  await click('Storefront Editor');
  await expect(frame.locator('h1')).toContainText('GEAR UP.');
  await click('Hide Product collection');
  await click('Benefits');
  await combo('Text alignment').selectOption('right');
  await expect(frame.locator('.perk-row')).toHaveCSS('text-align', 'right');
  await combo('Text alignment').selectOption('center');
  await expect(frame.locator('.perk-row')).toHaveCSS('text-align', 'center');
  await click('Banners');
  await upload('Upload desktop image');
  await upload('Upload mobile image', true);
  await field('Heading').fill('GET OUT.');
  await field('Accent heading').fill('PLAY ON.');
  await field('Eyebrow').fill('THE WEEKEND COLLECTION');
  await page
    .getByRole('textbox', { name: 'Description', exact: true })
    .fill('A little fresh air, a few friends and a whole afternoon to play.');
  await field('Horizontal (%)').fill('58');
  await field('Opacity (%)').fill('12');
  await field('Desktop minimum height (px)').fill('580');
  await expect(frame.locator('.hero')).toHaveCSS('min-height', '580px');
  await expect(frame.locator('.hero-photo img')).toHaveCSS(
    'object-position',
    '58% 53%'
  );
  await snap('banner');
  await click('Homepage');
  await click('Add section');
  await field('Heading').fill('Plan a day outside');
  await page
    .getByRole('textbox', { name: 'Description', exact: true })
    .fill('Pick a park, pack a picnic and invite your favourite people.');
  await combo('Section image').selectOption({ label: 'Valley at dusk.png' });
  await combo('Image alignment').selectOption('left');
  await button('Move Plan a day outside up').press('Enter');
  await expect(page.locator('.layer-name').nth(4)).toHaveText(
    'Plan a day outside'
  );
  await page
    .locator('[data-layer="4"]')
    .dragTo(page.locator('[data-layer="2"]'));
  await expect(page.locator('.layer-name').nth(2)).toHaveText(
    'Plan a day outside'
  );
  await click('Layout');
  await combo('Width').selectOption('contained');
  await field('Padding (px)').fill('36');
  await click('Tablet');
  await combo('Columns').selectOption('1');
  await field('Margin (px)').fill('18');
  await expect(frame.locator('.info-block')).toHaveCSS('margin-top', '18px');
  await expect(frame.locator('.info-grid')).toHaveCSS(
    'grid-template-columns',
    /^[0-9.]+px$/
  );
  await snap('layout');
  await click('Branding');
  await field('Website name').fill('Field Days');
  await field('Radius (px)').fill('14');
  await field('Primary hex').fill('#234898');
  await field('Header hex').fill('#eff5ff');
  await field('Header (px)').fill('80');
  await combo('Footer alignment').selectOption('center');
  await combo('Favicon').selectOption({ label: 'Dusk vertical.png' });
  await expect(frame.locator('header')).toHaveCSS(
    'background-color',
    'rgb(239, 245, 255)'
  );
  await snap('branding');
  await click('Preview');
  await click('Mobile');
  await expect(frame.locator('.hero .button')).toHaveCSS(
    'border-radius',
    '14px'
  );
  await expect
    .poll(() =>
      frame.locator('.hero-photo img').evaluate((img) => img.currentSrc)
    )
    .toContain('/cms-media/2.webp');
  await expect(frame.locator('body')).toHaveAttribute(
    'data-site',
    'Field Days'
  );
  await expect(frame.locator('.hero-photo img')).toHaveAttribute(
    'alt',
    'Vertical view of the valley'
  );
  await snap('mobile');
  await click('Desktop');
  await expect
    .poll(() =>
      frame.locator('.hero-photo img').evaluate((img) => img.currentSrc)
    )
    .toContain('/cms-media/1.webp');
  await click('Save draft');
  await expect(page.locator('.cms-state')).toHaveText('Draft · v2');
  await page.reload();
  await expect(frame.locator('h1')).toContainText('GET OUT.');
  await snap('editor');
  const axe = await new AxeBuilder({ page })
    .exclude('iframe')
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze();
  expect(
    axe.violations.map((v) => [v.id, v.nodes.map((n) => n.target)])
  ).toEqual([]);
  expect(await (await request.get('/')).text()).not.toContain('Field Days');
  expect((await request.get('/cms-media/1.webp')).status()).toBe(404);
  await click('Apply to demo');
  await expect(page.locator('.cms-state')).toHaveText('Applied · v3');
  expect(await (await request.get('/')).text()).toContain('Field Days');
  const visitor = await page
    .context()
    .browser()
    .newPage({ viewport: { width: 1440, height: 1000 } });
  await visitor.goto(new URL('/', page.url()).href);
  await expect(visitor.locator('h1')).toHaveText('GET OUT.PLAY ON.');
  await expect(visitor.locator('#products')).toHaveCount(0);
  await expect(visitor.locator('header .nav')).toHaveCSS('min-height', '80px');
  await expect(visitor.locator('footer')).toHaveCSS('text-align', 'center');
  await expect(visitor.locator('link[rel=icon]')).toHaveAttribute(
    'href',
    '/cms-media/2.webp'
  );
  await expect(visitor.locator('.info-block img')).toHaveAttribute(
    'alt',
    'Sunset over a pine forest'
  );
  if (process.env.CMS_SCREENSHOTS) {
    await visitor.evaluate(async () => {
      await document.fonts.ready;
      await Promise.all([...document.images].map((img) => img.decode()));
    });
    await visitor.screenshot({ path: 'docs/cms-storefront.png' });
  }
  await visitor.setViewportSize({ width: 390, height: 800 });
  await expect(visitor.locator('.hero-photo img')).toHaveAttribute(
    'alt',
    'Vertical view of the valley'
  );
  await visitor.setViewportSize({ width: 1440, height: 1000 });
  await expect(visitor.locator('.hero-photo img')).toHaveAttribute(
    'alt',
    'Sunset over a pine forest'
  );
  await visitor.getByRole('link', { name: 'Shop', exact: true }).click();
  await expect(visitor).toHaveTitle(/Field Days$/);
  await expect(visitor.locator('header')).toHaveCSS(
    'background-color',
    'rgb(239, 245, 255)'
  );
  await visitor.close();
  await click('Media Library');
  await snap('library');
  await field('Search images').fill('vertical');
  await expect(page.locator('.cms-asset:visible')).toHaveCount(1);
  await click('Details');
  await field('Alternative text').fill('Forest at dusk');
  await click('Save details');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await field('Search images').fill('vertical');
  await upload('Replace');
  await click('Save draft');
  await expect(page.locator('.cms-state')).toHaveText('Draft · v4');
  await click('Banners');
  await field('Heading').fill('Unsaved working title');
  await click('Version History');
  await click('Preview version 2');
  await expect(frame.locator('h1')).toContainText('GET OUT.');
  await expect(button('Apply to demo')).toBeDisabled();
  await expect(button('Save draft')).toBeDisabled();
  await click('Mobile');
  await expect(frame.locator('.hero-photo img')).toHaveAttribute(
    'alt',
    'Vertical view of the valley'
  );
  await click('Desktop');
  await expect(frame.locator('.hero-photo img')).toHaveAttribute(
    'alt',
    'Sunset over a pine forest'
  );
  await snap('version-preview');
  await click('Back to history');
  await click('Banners');
  await expect(field('Heading')).toHaveValue('Unsaved working title');
  await click('Version History');
  await click('Preview version 2');
  await click('Restore');
  await expect(page.locator('.cms-state')).toHaveText('Draft · v5');
  await click('Reset original design');
  await expect(page.locator('.cms-state')).toHaveText('Draft · v6');
  await click('Apply to demo');
  await expect(page.locator('.cms-state')).toHaveText('Applied · v7');
  expect(await (await request.get('/')).text()).not.toContain('Field Days');
  await snap('history');
  await click('Homepage');
  await click('Add section');
  await click('Remove section');
  await expect(page.locator('.layer-name')).toHaveCount(5);
  await click('Hide Hero banner');
  await expect(frame.locator('.hero')).toHaveCount(0);
  await click('Restore default homepage');
  await expect(frame.locator('.hero')).toHaveCount(1);
  await expect(button('Save draft')).toBeDisabled();
  for (const width of [768, 320]) {
    await page.setViewportSize({ width, height: 820 });
    for (const tab of [
      'Homepage',
      'Banners',
      'Branding',
      'Layout',
      'Media Library',
      'Preview',
      'Version History',
    ]) {
      await click(tab);
      expect(
        await page.evaluate(
          () => document.documentElement.scrollWidth - innerWidth
        ),
        tab
      ).toBeLessThanOrEqual(1);
    }
  }
  expect(problems).toEqual([]);
});
