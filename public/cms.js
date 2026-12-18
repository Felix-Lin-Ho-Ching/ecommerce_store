// Storefront Editor runs inside the existing admin shell. Only the CMS API saves data.
const storefrontEditor = (() => {
  const nonce = document.currentScript.nonce;
  const tabs = {
    home: 'Homepage',
    banner: 'Banners',
    brand: 'Branding',
    layout: 'Layout',
    header: 'Header and Navigation',
    announcement: 'Announcement Bar',
    footer: 'Footer',
    pages: 'Pages',
    templates: 'Page Templates',
    media: 'Media Library',
    preview: 'Preview',
    history: 'Version History',
  };
  const kinds = {
    banner: 'Hero banner',
    perks: 'Benefits',
    catalog: 'Product collection',
    guides: 'Play guides',
    newsletter: 'Newsletter',
    info: 'Information',
  };
  const screens = { desktop: 1440, tablet: 768, mobile: 390 };
  const rights = {
    unverified: 'Unverified',
    demo: 'Demo only',
    owned: 'Original work',
    licensed: 'Licensed',
  };
  const paths = {
    home: 'M3 10 12 3l9 7v11h-6v-7H9v7H3z',
    banner: 'M3 4h18v16H3z M3 16l6-6 5 5 3-3 4 4 M16 8h1',
    brand:
      'M12 3a9 9 0 1 0 0 18c2 0 3-1 2-3s0-4 3-4h2c5 0 2-11-7-11 M7 11v.5 M10 7v.5 M15 7v.5 M18 10v.5',
    header: 'M3 6h18M3 12h18M3 18h18',
    announcement: 'M4 9h5l11-5v16L9 15H4z M8 15l2 6',
    footer: 'M3 4h18v16H3z M3 14h18',
    pages: 'M7 3h10l4 4v12H7z M3 7v15h13',
    templates: 'M3 3h8v8H3z M14 3h7v8h-7z M3 14h18v7H3z',
    layout: 'M3 3h18v18H3z M3 10h18 M10 10v11',
    media: 'M3 7h7l2-3h5l2 3h2v13H3z M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
    preview: 'M2 12Q12-3 22 12 12 27 2 12 M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
    off: 'M3 3l18 18 M9 5q7-2 13 7l-3 4 M6 7l-4 5q6 9 13 7',
    history: 'M3 12a9 9 0 1 0 2-6L3 8 M3 3v5h5 M12 7v6l3 2',
    desktop: 'M2 4h20v13H2z M12 17v4 M7 21h10',
    tablet: 'M5 2h14v20H5z M11 19h2',
    mobile: 'M6 2h12v20H6z M11 18h2',
    up: 'M6 14l6-6 6 6',
    down: 'M6 10l6 6 6-6',
    grip: 'M9 5v1m6-1v1M9 11v1m6-1v1M9 17v1m6-1v1',
    add: 'M12 4v16M4 12h16',
    expand: 'M14 4h6v6M4 14v6h6 M20 4l-6 6M4 20l6-6',
    save: 'M4 3h12l4 4v14H4z M8 3v6h8V3 M8 21v-7h8v7',
    check: 'M4 12l5 5L20 6',
    upload: 'M12 16V3 M7 8l5-5 5 5 M4 15v6h16v-6',
    close: 'M6 6l12 12M6 18 18 6',
  };
  const icon = (key) =>
    `<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[key]}"/></svg>`;
  const btn = (action, label, svg = '', cls = '', extra = '') =>
    `<button type="button" data-cms="${action}" class="${cls}" ${extra}>${svg ? icon(svg) : ''}${escape(label)}</button>`;
  const tool = (action, label, svg, extra = '') =>
    btn(
      action,
      '',
      svg,
      'tool',
      `title="${escape(label)}" aria-label="${escape(label)}" ${extra}`
    );
  const cap = (value) => value[0].toUpperCase() + value.slice(1);
  const pair = (...fields) => `<div class="cms-pair">${fields.join('')}</div>`;
  const panel = (title, content, actions = '') =>
    `<section class="cms-card"><div class="cms-row"><h2>${escape(title)}</h2>${actions}</div>${content}</section>`;
  const hint = (text) => `<p class="cms-hint">${escape(text)}</p>`;
  const options = (items, selected) =>
    Object.entries(items)
      .map(
        ([value, label]) =>
          `<option value="${escape(value)}" ${value === String(selected) ? 'selected' : ''}>${escape(label)}</option>`
      )
      .join('');
  const choices = (items) =>
    Object.fromEntries(items.map((value) => [value, cap(value)]));
  const thumb = (asset) =>
    `<img alt="" src="/cms-media/${asset.id}-thumb.webp">`;
  const fileInfo = (asset) =>
    `${asset.kind === 'video' ? 'MP4 · ' : ''}${asset.width} × ${asset.height} · ${(asset.bytes / 1024).toFixed(1)} KB`;
  let root,
    state,
    doc,
    tab,
    selected,
    device,
    inspecting,
    dragging,
    resize,
    timer,
    previewId = 0,
    busy = false;
  const $ = (selector) => root.querySelector(selector);
  let region = 'home',
    review = null,
    historicalView = 'home',
    listDrag;
  const lists = [];
  const owner = () =>
    region === 'home'
      ? doc
      : doc.templates[region] ||
        doc.pages.find((p) => 'page:' + p.id === region);
  const items = () => owner().sections;
  const current = () => items()[selected];
  const dirty = () =>
    root && JSON.stringify(doc) !== JSON.stringify(state.document);
  const assetById = (id) => state.media.find((item) => item.id === id);
  const bindings = [];
  function field(object, key, label, control = 'text', extra = '') {
    const id = bindings.push({ object, key }) - 1;
    const value = object[key],
      attr = `data-field="${id}" ${extra}`;
    let html;
    if (typeof control === 'object')
      html = `<select ${attr}>${options(control, value)}</select>`;
    else if (control === 'textarea')
      html = `<textarea ${attr} aria-label="${escape(label)}" maxlength="1500" rows="3">${escape(value)}</textarea>`;
    else if (control === 'checkbox')
      return `<label class="cms-toggle"><input ${attr} type="checkbox" ${value ? 'checked' : ''}>${escape(label)}</label>`;
    else if (control === 'color') {
      const valid = /^#[0-9a-f]{6}$/i.test(value);
      return `<div class="colour">${label}<div class="swatch">
        <input ${attr} type="color" aria-label="${label}" value="${valid ? value : '#ffffff'}">
        <input ${attr} type="text" aria-label="${label} hex" maxlength="7" pattern="#[a-fA-F0-9]{6}"
          placeholder="Default" value="${escape(value)}" ${object.kind ? '' : 'required'}>
      </div></div>`;
    } else html = `<input ${attr} type="${control}" value="${escape(value)}">`;
    return `<label>${escape(label)}${html}</label>`;
  }
  const num = (obj, key, label, min, max) =>
    field(obj, key, label, 'number', `min="${min}" max="${max}" step="1"`);
  function imageField(obj, key, label) {
    const asset = assetById(obj[key]?.id);
    const video = ['clip', 'mobileClip'].includes(key);
    const items = Object.fromEntries(
      state.media
        .filter((a) => (a.kind === 'video') === video)
        .map((a) => [a.id, a.name])
    );
    const id = bindings.push({ object: obj, key, image: true, video }) - 1;
    return `<div class="cms-image">${asset ? thumb(asset) : icon('banner')}
      <label>${label}<select data-field="${id}">${options({ '': key.startsWith('mobile') ? 'Use desktop' : video ? 'None' : 'Default', ...items }, asset?.id || '')}</select></label>
      ${tool('upload:' + id, 'Upload ' + label.toLowerCase(), 'upload')}</div>`;
  }
  const regions = () => [doc, ...doc.pages, ...Object.values(doc.templates)];
  // Snapshots contain the complete section at each placement. Rejoin the same
  // object after deserializing so nested block and layout edits update all uses.
  function linkedSections() {
    const shared = new Map();
    for (const owner of regions()) {
      owner.sections.forEach((s, i) => {
        if (!s.sync) return;
        if (!shared.has(s.sync)) shared.set(s.sync, s);
        owner.sections[i] = shared.get(s.sync);
      });
    }
    return shared;
  }
  function sharing(s) {
    if (s.kind === 'core') return '';
    if (s.sync) {
      const count = regions()
        .flatMap((p) => p.sections)
        .filter((other) => other === s).length;
      return (
        hint(
          'Linked to “' +
            s.sync +
            '” · ' +
            count +
            ' placements. Editing or hiding this section changes all placements.'
        ) + btn('unlink', 'Unlink this placement')
      );
    }
    return (
      `<label>Shared section name<input id="share-name" maxlength="80" placeholder="e.g. Seasonal offer"></label>` +
      btn('share', 'Make reusable')
    );
  }
  function layers() {
    const shared = linkedSections();
    const picker = shared.size
      ? `<label>Reusable section<select id="shared-section">${options(Object.fromEntries([...shared.keys()].map((k) => [k, k])), '')}</select></label>` +
        btn(
          'link',
          'Add linked section',
          'add',
          '',
          items().length >= 40 ? 'disabled' : ''
        )
      : '';
    const rows = items()
      .map((s, i) => {
        const name = s.kind === 'info' && s.heading ? s.heading : kinds[s.kind];
        return `<div draggable="true" data-layer="${i}" class="layer ${i === selected ? 'active' : ''} ${s.visible ? '' : 'dim'}">
        ${icon('grip')}${btn('select:' + i, s.sync ? name + ' · ' + s.sync : name, '', 'layer-name', `aria-pressed="${i === selected}"`)}
        ${tool('up:' + i, 'Move ' + name + ' up', 'up', i === 0 ? 'disabled' : '')}
        ${tool('down:' + i, 'Move ' + name + ' down', 'down', i === items().length - 1 ? 'disabled' : '')}
        ${s.kind === 'core' ? icon('check') : tool('toggle:' + i, (s.visible ? 'Hide ' : 'Show ') + name, s.visible ? 'preview' : 'off')}
      </div>`;
      })
      .join('');
    return panel(
      'Page sections',
      `<div class="layers">${rows}</div><label>Section type<select id="section-type">${options(Object.fromEntries(Object.entries(state.types).filter(([k]) => k !== 'core')), 'info')}</select></label>` +
        picker,
      btn(
        'add',
        'Add section',
        'add',
        'text-action',
        items().length >= 40 ? 'disabled' : ''
      )
    );
  }
  function align(s) {
    return field(
      s,
      'align',
      'Text alignment',
      choices(['left', 'center', 'right'])
    );
  }
  function background(s) {
    return `<div class="cms-row">${field(s, 'background', 'Background', 'color')}${btn('inherit', 'Use default', '', 'text-action')}</div>`;
  }
  function copyFields(s) {
    let fields = '';
    for (const [key, label] of Object.entries({
      label: 'Eyebrow',
      heading: 'Heading',
      accent: 'Accent heading',
      description: 'Description',
    })) {
      if (key in s)
        fields += field(
          s,
          key,
          label,
          key === 'description' ? 'textarea' : 'text',
          key === 'description' ? '' : 'maxlength="120"'
        );
    }
    if (s.kind === 'info')
      fields +=
        imageField(s, 'image', 'Section image') +
        field(
          s,
          'imageSide',
          'Image alignment',
          choices(['left', 'right', 'top', 'bottom'])
        );
    if (s.kind === 'info')
      fields += imageField(s, 'mobileImage', 'Mobile image') + crop(s);
    if (s.kind === 'video')
      fields +=
        imageField(s, 'clip', 'MP4 video') +
        field(
          s,
          'embed',
          'YouTube or Vimeo URL',
          'url',
          'placeholder="https://…" maxlength="500"'
        ) +
        imageField(s, 'image', 'Video poster') +
        hint(
          'Choose one source. Linked players connect to the provider only after a visitor clicks. Add a transcript in the description or a text section.'
        );
    if ('interval' in s)
      fields += num(s, 'interval', 'Rotation seconds (0 for manual)', 0, 60);
    if ('submit' in s) fields += field(s, 'submit', 'Submit label');
    return fields + align(s) + background(s);
  }
  const visibility = (s) => field(s, 'visible', 'Visible', 'checkbox');
  function crop(s) {
    return pair(
      field(s, 'fit', (s.kind ? '' : 'Block ') + 'Image fit', {
        cover: 'Crop to fill',
        contain: 'Fit inside',
      }),
      num(s, 'zoom', (s.kind ? '' : 'Block ') + 'Zoom (%)', 100, 250),
      num(s, 'x', (s.kind ? '' : 'Block ') + 'Horizontal (%)', 0, 100),
      num(s, 'y', (s.kind ? '' : 'Block ') + 'Vertical (%)', 0, 100)
    );
  }
  const check = (o, key, label) => field(o, key, label, 'checkbox');
  const colour = (o, key, label) => field(o, key, label, 'color');
  const formatting = () =>
    hint('Use **bold**, _italic_ and lines starting with “- ” for lists.');
  function destinations(item) {
    const choices = {
      '/': 'Home',
      '/collections': 'Collections',
      '/cart': 'Cart',
      '/tracking': 'Track order',
      '/checkout': 'Checkout',
      '/account': 'Account page',
      '/collections#collection-search': 'Search',
      '/admin': 'Store admin',
    };
    for (const p of doc.pages)
      if (p.status !== 'archived')
        choices['page:' + p.id] = 'Page · ' + p.title;
    for (const p of config.products) {
      choices['/products/' + p.id] = 'Product · ' + p.name;
      choices['/collections?category=' + encodeURIComponent(p.category)] =
        'Collection · ' + p.category;
    }
    for (const action of state.actions)
      choices['action:' + action] = 'Action · ' + cap(action);
    const input = field(
      item,
      'link',
      'Destination',
      'text',
      'placeholder="https://…" maxlength="750"'
    );
    return (
      `<label>Link to<select data-pick="${bindings.length - 1}">${options({ '': 'Choose or enter a URL', ...choices }, item.link)}</select></label>` +
      input
    );
  }
  function list(entries, label, defaultEntry, render) {
    const group = lists.push({ entries, defaultEntry }) - 1;
    return `<div class="cms-list">${entries
      .map((entry, i) => {
        const name = entry.title || entry.label || cap(label) + ' ' + (i + 1);
        const action = (key) => 'list:' + group + ':' + i + ':' + key;
        return `<div class="cms-entry" data-list="${group}" data-position="${i}">
        <div class="cms-row"><span draggable="true" class="cms-grip">${icon('grip')}${escape(cap(label))} ${i + 1}</span>
        <div class="cms-actions">${tool(action('up'), 'Move ' + name + ' up', 'up', !i ? 'disabled' : '') + tool(action('down'), 'Move ' + name + ' down', 'down', i === entries.length - 1 ? 'disabled' : '') + tool(action('copy'), 'Duplicate ' + name, 'pages') + tool(action('remove'), 'Remove ' + name, 'close')}</div></div>
        <details><summary>${escape(name)}</summary><div class="cms-list">${render(entry)}</div></details>
      </div>`;
      })
      .join(
        ''
      )}${btn('list:' + group + ':0:add', 'Add ' + label, 'add', 'text-action')}</div>`;
  }
  function blocks(s) {
    return panel(
      'Blocks',
      list(
        s.blocks,
        'block',
        state.block,
        (b) =>
          check(b, 'visible', 'Show block') +
          field(b, 'title', 'Block title') +
          field(b, 'description', 'Block description', 'textarea') +
          pair(
            field(b, 'icon', 'Icon or emoji'),
            field(b, 'label', 'Button label')
          ) +
          destinations(b) +
          pair(
            field(
              b,
              'style',
              'Style',
              choices(['plain', 'panel', 'solid', 'accent', 'outline'])
            ),
            field(
              b,
              'align',
              'Block alignment',
              choices(['left', 'center', 'right'])
            )
          ) +
          pair(
            colour(b, 'background', 'Block colour'),
            colour(b, 'text', 'Block text')
          ) +
          imageField(b, 'image', 'Block image') +
          imageField(b, 'mobileImage', 'Block mobile image') +
          crop(b)
      )
    );
  }
  function homepage() {
    const s = current();
    return (
      layers() +
      (s
        ? panel(
            kinds[s.kind],
            copyFields(s) +
              sharing(s) +
              (s.kind === 'banner'
                ? btn('tab:banner', 'Edit banner images', 'banner')
                : '') +
              (s.kind === 'core'
                ? hint(
                    'Store data and shopping controls stay connected to the catalog and checkout.'
                  )
                : `<div class="cms-row">${btn('duplicate', 'Duplicate section', 'pages') + btn('remove', 'Remove section', '', 'danger')}</div>`),
            s.kind === 'core' ? '' : visibility(s)
          ) + (s.kind === 'core' ? '' : blocks(s))
        : '') +
      (region === 'home'
        ? btn('defaults', 'Restore default homepage', 'history', 'text-action')
        : '')
    );
  }
  function links(entries, depth = 0, social = false) {
    return list(
      entries,
      social ? 'profile' : depth ? 'child link' : 'link',
      social ? { ...state.link, link: '' } : state.link,
      (item) =>
        field(item, 'label', 'Link label') +
        (social ? field(item, 'link', 'Profile URL') : destinations(item)) +
        field(item, 'device', 'Display on', {
          all: 'All screens',
          desktop: 'Desktop & tablet',
          mobile: 'Mobile',
        }) +
        (depth < 2 && !social ? links(item.children, depth + 1) : '')
    );
  }
  function header() {
    const h = doc.header;
    return (
      panel(
        'Header',
        check(h, 'sticky', 'Sticky header') +
          pair(
            field(
              h,
              'layout',
              'Arrangement',
              choices(['spread', 'center', 'stacked'])
            ),
            field(h, 'mobile', 'Mobile menu', choices(['inline', 'drawer']))
          )
      ) +
      panel(
        'Navigation',
        hint(
          'Add child links to make a dropdown. Leave its destination blank for a menu only.'
        ) + links(h.items)
      )
    );
  }
  function announcement() {
    const a = doc.announcement;
    return (
      panel(
        'Announcement Bar',
        check(a, 'visible', 'Show announcements') +
          check(a, 'rotate', 'Rotate automatically') +
          check(a, 'dismiss', 'Allow dismissal') +
          pair(
            num(a, 'seconds', 'Seconds per message', 3, 60),
            num(a, 'size', 'Text size (px)', 11, 28),
            colour(a, 'background', 'Background'),
            colour(a, 'text', 'Text')
          ) +
          align(a)
      ) +
      panel(
        'Messages',
        list(
          a.items,
          'announcement',
          { label: 'New announcement', link: '' },
          (item) =>
            field(item, 'label', 'Announcement text') + destinations(item)
        )
      )
    );
  }
  function footer() {
    const f = doc.footer;
    return (
      panel(
        'Footer',
        check(f, 'showLogo', 'Show brand') +
          imageField(f, 'logo', 'Footer logo') +
          ['description', 'contact', 'copyright']
            .map(
              (k) =>
                check(f, 'show' + cap(k), 'Show ' + k) +
                field(f, k, cap(k), 'textarea')
            )
            .join('') +
          pair(
            colour(doc.brand, 'footer', 'Footer colour'),
            colour(doc.brand, 'footerText', 'Footer text')
          ) +
          check(f, 'showPayments', 'Show supported payment method') +
          check(f, 'showNewsletter', 'Show signup form') +
          field(f, 'newsletter', 'Newsletter heading')
      ) +
      panel(
        'Footer menus',
        check(f, 'showMenus', 'Show menus') +
          num(f, 'columns', 'Menu columns', 1, 6) +
          list(
            f.groups,
            'group',
            { title: 'New group', visible: true, items: [] },
            (g) =>
              field(g, 'title', 'Group title') +
              check(g, 'visible', 'Show group') +
              links(g.items)
          ) +
          hint(
            'Published policies always appear in the footer, including during checkout.'
          )
      ) +
      panel(
        'Social media',
        check(f, 'showSocial', 'Show profiles') + links(f.social, 0, true)
      )
    );
  }
  const templateNames = {
    collection: 'Collection',
    product: 'Product',
    cart: 'Cart',
    checkout: 'Checkout',
    account: 'Account',
  };
  function templateOptions(keys) {
    const result = { ...templateNames };
    for (const key of keys.filter((k) => k.startsWith('product:'))) {
      const id = key.slice(8);
      result[key] =
        'Product · ' +
        (config.products.find((p) => p.id === id)?.name || id + ' (inactive)');
    }
    return result;
  }
  function templates() {
    const t = owner();
    const product = region === 'product' || region.startsWith('product:');
    const available = config.products.filter(
      (p) => !doc.templates['product:' + p.id]
    );
    const picker = available.length
      ? `<label>Choose product<select id="product-layout">${options(Object.fromEntries(available.map((p) => [p.id, p.name])), available[0].id)}</select></label>` +
        btn('customProduct', 'Create product layout', 'add') +
        hint(
          'Starts with a copy of the default product layout. Linked sections stay synchronized.'
        )
      : hint(
          'Every active product has a layout or there are no active products.'
        );
    return (
      panel(
        'Page Templates',
        `<label>Template<select id="template-picker">${options(templateOptions(Object.keys(doc.templates)), region)}</select></label>` +
          (region === 'product'
            ? picker
            : product
              ? btn('resetProduct', 'Use default product layout', '', 'danger')
              : '') +
          (product || region === 'checkout'
            ? field(t, 'arrangement', 'Content layout', {
                default: product ? 'Gallery left' : 'Order summary right',
                reverse: product ? 'Gallery right' : 'Order summary left',
                stacked: 'Stacked',
              })
            : '') +
          field(t, 'title', 'Template heading') +
          field(t, 'description', 'Introduction', 'textarea') +
          formatting()
      ) + homepage()
    );
  }
  function pages() {
    const p = owner();
    const rows = doc.pages
      .map((item, i) =>
        btn(
          'page:' + i,
          item.title + ' · ' + item.status,
          'pages',
          p === item ? 'selected-page' : ''
        )
      )
      .join('');
    const create = panel(
      'Pages',
      `<label>New page template<select id="new-page">${options(Object.fromEntries(Object.entries(state.pageTypes).map(([k, v]) => [k, v.title])), 'custom')}</select></label>` +
        btn('create', 'Create page', 'add') +
        rows
    );
    if (!p.id) return create;
    const history = state.history
      .filter((v) => v.pages[p.id])
      .map((v) =>
        btn(
          'inspect:' + v.id,
          'v' + v.id + ' · ' + v.action + ' · ' + v.created,
          'history'
        )
      )
      .join('');
    return (
      create +
      panel(
        state.pageTypes[p.type].title,
        field(p, 'title', 'Page title') +
          field(p, 'slug', 'URL slug') +
          hint(
            'Address begins with /pages/. Previous published addresses redirect automatically.'
          ) +
          field(p, 'status', 'Page status', {
            draft: 'Draft',
            published: 'Publish with website',
            archived: 'Archived',
          }) +
          (state.policies.includes(p.type)
            ? check(p, 'approved', 'Merchant has approved this policy') +
              hint(
                'Replace all bracketed instructions, review the policy and confirm approval after editing.'
              )
            : '') +
          field(p, 'seoTitle', 'SEO title') +
          field(p, 'seoDescription', 'SEO description', 'textarea') +
          formatting() +
          btn('copyPage', 'Duplicate page', 'pages') +
          btn(
            'schedulePage',
            'Schedule this page',
            'history',
            '',
            dirty() || p.status === 'archived' ? 'disabled' : ''
          ) +
          hint(
            'Save a draft first. Scheduling publishes only this page, even if its status is Draft. Use History to schedule the whole site.'
          ) +
          btn('archive', 'Archive page', '', 'danger') +
          (history
            ? `<details><summary>Page history</summary><div class="cms-list">${history}</div></details>`
            : '')
      ) +
      homepage()
    );
  }
  function banner() {
    const s = current();
    const banners = items()
      .map((item, i) =>
        item.kind === 'banner'
          ? btn('select:' + i, item.heading || 'Banner ' + (i + 1), 'banner')
          : ''
      )
      .join('');
    if (!s || s.kind !== 'banner')
      return panel('Banners', btn('addBanner', 'Add banner', 'add'));
    return (
      panel('Banners', banners + btn('addBanner', 'Add banner', 'add')) +
      panel(
        'Banner images',
        imageField(s, 'image', 'Desktop image') +
          imageField(s, 'mobileImage', 'Mobile image') +
          pair(
            field(s, 'fit', (s.kind ? '' : 'Block ') + 'Image fit', {
              cover: 'Crop to fill',
              contain: 'Fit inside',
            }),
            num(s, 'zoom', (s.kind ? '' : 'Block ') + 'Zoom (%)', 100, 250)
          ) +
          pair(
            num(s, 'x', (s.kind ? '' : 'Block ') + 'Horizontal (%)', 0, 100),
            num(s, 'y', (s.kind ? '' : 'Block ') + 'Vertical (%)', 0, 100)
          ) +
          pair(
            field(s, 'overlay', 'Overlay colour', 'color'),
            num(s, 'opacity', 'Opacity (%)', 0, 100)
          ) +
          num(
            s.layout[device],
            'height',
            cap(device) + ' minimum height (px)',
            0,
            1000
          ) +
          hint(
            '0 uses the content height. Switch devices to set other heights.'
          ),
        visibility(s)
      ) +
      panel(
        'Background video',
        imageField(s, 'clip', 'Desktop MP4') +
          imageField(s, 'mobileClip', 'Mobile MP4') +
          hint(
            'Plays muted on a loop with a pause button. Images above are used as posters, including for reduced motion. Without an image the first video frame is used.'
          )
      ) +
      panel('Banner copy', copyFields(s)) +
      blocks(s)
    );
  }
  function brand() {
    const b = doc.brand,
      fonts = choices(state.fonts);
    const colour = (key, label) => field(b, key, label, 'color');
    return (
      panel(
        'Site identity',
        field(b, 'name', 'Website name', 'text', 'maxlength="60"') +
          field(b, 'tagline', 'Title suffix', 'text', 'maxlength="120"') +
          hint('Leave the suffix blank to use only the website name. A custom search title in Marketing takes priority.') +
          imageField(b, 'logo', 'Website logo') +
          imageField(b, 'mobileLogo', 'Mobile logo') +
          imageField(b, 'favicon', 'Favicon')
      ) +
      panel(
        'Shopping labels',
        Object.entries({
          add: 'Add to cart button', options: 'Choose options button', sold: 'Sold out message',
          viewCart: 'View cart link', checkout: 'Checkout link', empty: 'Empty cart message',
          continue: 'Continue shopping link', review: 'Order review button', emptyCatalog: 'Empty category message',
        }).map(([key, label]) => field(b.labels, key, label, 'text', 'maxlength="80"')).join('')
      ) +
      panel(
        'Colours & navigation',
        pair(
          colour('primary', 'Primary'),
          colour('secondary', 'Secondary'),
          colour('background', 'Background'),
          colour('text', 'Text'),
          colour('header', 'Header'),
          colour('footer', 'Footer'),
          colour('headerText', 'Header text'),
          colour('footerText', 'Footer text'),
          num(b, 'headerHeight', 'Header (px)', 52, 128),
          field(
            b,
            'footerAlign',
            'Footer alignment',
            choices(['left', 'center', 'right'])
          )
        )
      ) +
      panel(
        'Type & spacing',
        pair(
          field(b, 'headingFont', 'Heading font', fonts),
          field(b, 'bodyFont', 'Body font', fonts),
          num(b, 'size', 'Body size (px)', 12, 22),
          num(b, 'radius', 'Radius (px)', 0, 32),
          num(b, 'spacing', 'Spacing (px)', 8, 32),
          num(b, 'width', 'Max width (px)', 720, 1920),
          num(b, 'headingSize', 'Heading size (px)', 24, 80),
          field(b, 'button', 'Buttons', choices(['solid', 'outline', 'pill'])),
          field(
            b,
            'border',
            'Borders',
            choices(['none', 'solid', 'dashed', 'double'])
          ),
          num(b, 'borderWidth', 'Border (px)', 0, 6)
        )
      ) +
      panel(
        'Theme foundation',
        (b.sample
          ? btn('custom', 'Remove sample styling', 'brand') +
            hint(
              'Keep your edits. Replace sample copy, destinations and artwork before publication.'
            )
          : '') +
          hint(
            'Replace the working design, menus and pages with a neutral starting point. Your saved versions stay available.'
          ) +
          btn('starter', 'Start clean', 'layout')
      )
    );
  }
  function layout() {
    if (!current()) return layers();
    const s = current(),
      l = s.layout[device],
      count = state.columns[s.kind];
    const columns = { 0: 'Automatic' };
    for (let n = 1; n <= count; n++) columns[n] = n;
    return (
      layers() +
      panel(
        kinds[s.kind],
        `<div class="cms-device-label">${icon(device)}${cap(device)} layout</div>` +
          pair(
            field(l, 'width', 'Width', {
              auto: 'Default',
              full: 'Full width',
              contained: 'Contained',
              narrow: 'Narrow',
            }),
            count > 1
              ? field(l, 'columns', 'Columns', columns)
              : 'height' in l
                ? num(l, 'height', 'Min. height (px)', 0, 1000)
                : '',
            num(l, 'padding', 'Padding (px)', -1, 160),
            num(l, 'margin', 'Margin (px)', 0, 160)
          ) +
          hint(
            'Vertical spacing applies to this device. Use −1 for default padding.'
          ) +
          background(s),
        s.kind === 'core' ? '' : visibility(s)
      )
    );
  }
  function preview() {
    const exit = inspecting
      ? tool('tab:history', 'Back to version history', 'close')
      : tab === 'preview'
        ? tool('tab:home', 'Back to homepage', 'close')
        : tool('tab:preview', 'Expand preview', 'expand');
    return `<section class="cms-preview">
      <div class="cms-row"><div class="cms-devices">${Object.entries(screens)
        .map(([key]) =>
          tool(
            'device:' + key,
            cap(key),
            key,
            `aria-pressed="${key === device}"`
          )
        )
        .join('')}</div>
        <span class="cms-viewport">${cap(device)} · ${screens[device]} px</span>
        ${inspecting && !review?.page ? `<select id="historical-view" aria-label="Version page">${options({ home: 'Homepage', ...templateOptions(inspecting.templates), ...Object.fromEntries(Object.entries(inspecting.pages).map(([id, title]) => ['page:' + id, title])) }, historicalView)}</select>` : ''}
        ${exit}</div>
      <div class="cms-stage">
        <iframe sandbox="allow-same-origin" title="Storefront preview" width="${screens[device]}"></iframe>
      </div>
      <div class="cms-preview-note"><span></span>Private preview${inspecting ? ' · Saved version ' + inspecting.id : ''} <span class="cms-preview-error" role="status"></span></div>
    </section>`;
  }
  function sizeFrame() {
    const stage = $('.cms-stage'),
      frame = $('iframe');
    const scale = Math.min(1, stage.clientWidth / screens[device]);
    frame.style.transform = `scale(${scale})`;
    frame.height = String(Math.floor(stage.clientHeight / scale));
  }
  function queuePreview(delay = 0) {
    clearTimeout(timer);
    const id = ++previewId,
      frame = $('iframe');
    if (!frame) return;
    timer = setTimeout(async () => {
      try {
        const source = inspecting
          ? { version: inspecting.id }
          : { document: doc };
        const { html } =
          review && (historicalView === 'home' || review.page)
            ? review
            : await api('cms', {
                action: 'preview',
                view: inspecting ? historicalView : region,
                ...source,
              });
        if (id !== previewId) return;
        $('.cms-preview-error').textContent = '';
        const scroll = frame.contentWindow.scrollY;
        frame.onload = () => {
          if (id !== previewId) return;
          const content = frame.contentDocument;
          syncBannerAlt(content);
          renderProducts(content, config.products);
          setupRotations(content);
          setupVideos(content, true);
          if (review) $('#rights-checked').disabled = false;
          if (tab === 'footer')
            frame.contentWindow.scrollTo(0, content.body.scrollHeight);
          const block = content.querySelector(`[data-block="${selected}"]`);
          if (scroll) frame.contentWindow.scrollTo(0, scroll);
          else if (
            block &&
            ['home', 'layout', 'banner', 'pages', 'templates'].includes(tab)
          ) {
            const rect = block.getBoundingClientRect();
            if (rect.bottom > frame.contentWindow.innerHeight)
              frame.contentWindow.scrollTo(0, Math.max(0, rect.top - 24));
          }
        };
        frame.srcdoc = html.replace('nonce="preview"', `nonce="${nonce}"`);
      } catch (error) {
        if (id === previewId)
          $('.cms-preview-error').textContent = error.message;
      }
    }, delay);
  }

  function placements(id) {
    const found = [];
    const sections = [
      doc,
      ...doc.pages,
      ...Object.values(doc.templates),
    ].flatMap((t) => t.sections);
    for (const obj of [
      doc.brand,
      doc.footer,
      ...sections,
      ...sections.flatMap((s) => s.blocks),
    ]) {
      for (const key of [
        'logo',
        'mobileLogo',
        'favicon',
        'image',
        'mobileImage',
        'clip',
        'mobileClip',
      ]) {
        if (obj[key]?.id === id) found.push({ object: obj, key });
      }
    }
    return found;
  }
  function setImage(binding, asset) {
    const { object, key } = binding;
    if (
      object.kind === 'banner' &&
      !object.image &&
      !object.mobileImage &&
      asset &&
      !object.opacity
    )
      object.opacity = 40;
    if (object.kind === 'banner' && asset) object.bundled = false;
    if (key === 'clip' && asset && object.kind === 'video') object.embed = '';
    object[key] = asset ? { id: asset.id, alt: asset.alt } : null;
  }
  function library() {
    const cards = state.media
      .map((asset) => {
        const search = [
          asset.name,
          asset.alt,
          asset.licence,
          asset.provenance,
          rights[asset.rights],
        ]
          .join(' ')
          .toLowerCase();
        return `<article class="cms-asset" data-search="${escape(search)}">
          ${thumb(asset)}
          <div><strong>${escape(asset.name)}</strong>${hint(fileInfo(asset))}
            <div class="cms-row"><span class="cms-pill">${rights[asset.rights]}</span>
              <small>${asset.usage.length} saved uses</small></div>
            <div class="cms-actions">${btn('edit:' + asset.id, 'Details') + btn('replace:' + asset.id, 'Replace')}
              ${btn('delete:' + asset.id, 'Delete', '', 'danger', asset.usage.length || placements(asset.id).length ? 'disabled' : '')}</div>
          </div>
        </article>`;
      })
      .join('');
    return panel(
      'Media Library',
      hint(
        'Production requires ownership or a licence. Check the actual permission before publishing.'
      ) +
        `<input type="search" aria-label="Search images" placeholder="Search name, alt text or source">
      <div class="asset-grid">${cards}</div><p class="cms-hint" id="no-assets" ${cards ? 'hidden' : ''}>${cards ? 'No matching media.' : 'Upload an image or MP4 to use in your store.'}</p>`,
      `<div class="cms-actions">${btn('upload', 'Upload image', 'upload', 'solid') + btn('uploadVideo', 'Upload MP4', 'upload')}</div>`
    );
  }
  function mediaDialog(action, index) {
    const standaloneVideo = action === 'uploadVideo';
    if (standaloneVideo) action = 'upload';
    const asset = action === 'upload' ? null : assetById(index);
    const editing = action === 'edit';
    const details = editing ? asset : {};
    const placement = action === 'upload' ? bindings[index] : null;
    const video =
      standaloneVideo || placement?.video || asset?.kind === 'video';
    const modal = $('dialog');
    modal.setAttribute(
      'aria-label',
      video ? 'Video settings' : 'Image settings'
    );
    const replacement = asset?.usage.length
      ? 'Saved versions keep the original file. The new file replaces matching placements in the working draft.'
      : 'The original file has no saved uses and will be removed from the library.';
    const uses = asset?.usage
      .map((u) => {
        const status =
          u.version === state.applied
            ? 'Applied'
            : u.version === state.draft
              ? 'Draft'
              : 'History';
        return `<li>v${u.version} · ${status} · ${escape(u.slot)}${u.visible ? '' : ' (hidden)'}</li>`;
      })
      .join('');
    modal.innerHTML = `<form method="post">
      <div class="cms-row"><h2>${video ? (editing ? 'Video details' : asset ? 'Replace video' : 'Upload MP4') : editing ? 'Image details' : asset ? 'Replace image' : 'Upload image'}</h2>${tool('cancel', 'Close', 'close')}</div>
      ${asset ? `<div class="cms-image">${thumb(asset)}<div>${escape(asset.name)}${hint(fileInfo(asset))}</div></div>` : ''}
      ${
        editing
          ? `<details><summary>Usage references (${asset.usage.length})</summary><ul>${uses || '<li>No saved uses</li>'}</ul></details>`
          : video
            ? `<label>MP4 file<input type="file" required accept="video/mp4,.mp4" name="photo"></label>${hint('H.264 MP4 with optional AAC audio · up to 32 MB, 4K and 5 minutes')}`
            : `<label>Image file<input type="file" required accept="image/jpeg,image/png,image/webp" name="photo"></label>${hint('JPG, PNG or WebP · 5 MB maximum · 24 megapixels or less')}`
      }
      ${asset && !editing ? hint(replacement) : ''}
      <label>File name<input required maxlength="160" name="name" value="${escape(details.name)}"></label>
      <label>Alternative text<input maxlength="240" name="alt" value="${escape(details.alt)}"></label>
      <label>Rights status<select name="rights">${options(rights, details.rights || 'unverified')}</select></label>
      <label>Source or creator<input name="provenance" maxlength="500" value="${escape(details.provenance)}"></label>
      <label>Licence or permission record<textarea rows="2" name="licence" maxlength="500">${escape(details.licence)}</textarea></label>
      ${hint('Include the source and permission record for cleared assets. Unverified media can only be previewed.')}
      <output class="error" role="alert"></output>
      <button class="solid">${editing ? 'Save details' : asset ? 'Upload replacement' : 'Add to library'}</button></form>`;
    const form = modal.querySelector('form');
    const file = form.elements.namedItem('photo');
    if (file)
      file.onchange = () => {
        form.elements.namedItem('name').value = file.files[0]?.name || '';
      };
    form.onsubmit = async (event) => {
      event.preventDefault();
      if (busy) return;
      const data = Object.fromEntries(new FormData(form));
      if (action === 'replace') {
        if (!confirm('Replace this file? ' + replacement)) return;
        data.id = asset.id;
        data.confirm = true;
      }
      const button = form.querySelector('button.solid');
      button.disabled = true;
      try {
        if (editing) data.id = asset.id;
        else {
          data.photo = await encodePhoto(data.photo, video);
          if (video) data.video = true;
        }
        await change(editing ? 'metadata' : action, data);
        const updated = assetById(state.target);
        if (placement) {
          resetApproval();
          setImage(placement, updated);
        }
        if (asset)
          for (const binding of placements(asset.id))
            setImage(binding, updated);
        modal.close();
        draw();
        toast(
          editing
            ? 'Media details saved.'
            : video
              ? 'Video saved to the library.'
              : action === 'replace'
                ? 'Image replaced.'
                : 'Image added to the library.'
        );
      } catch (error) {
        form.querySelector('output').textContent = error.message;
      } finally {
        button.disabled = false;
      }
    };
    modal.showModal();
  }
  function changes(diff) {
    return `<div class="cms-changes">${diff.map(([path, from, to]) => `<details><summary>${escape(path)}</summary><del>${escape(JSON.stringify(from))}</del><ins>${escape(JSON.stringify(to))}</ins></details>`).join('') || hint('No changes.')}</div>`;
  }
  async function compare(version) {
    const base = Number($('#compare-base').value);
    const data = await api('cms', { action: 'compare', base, version });
    const dialog = $('dialog');
    dialog.setAttribute('aria-label', 'Compare versions');
    dialog.innerHTML = panel(
      'v' + base + ' → v' + version,
      changes(data.changes),
      tool('cancel', 'Close', 'close')
    );
    dialog.showModal();
  }
  const localTime = (due) =>
    new Date(due * 1000).toLocaleString(undefined, {
      dateStyle: 'medium',
      timeStyle: 'long',
    });
  function schedulePanel() {
    const jobs = state.schedules.map((job) => {
      const source = state.history.find((item) => item.id === job.source);
      const name = job.page ? source.pages[job.page] : 'Whole website';
      return `<li><strong>${escape(name)} · v${job.source} · ${job.status}</strong>
        ${hint(localTime(job.due) + ' · ' + job.actor + (job.detail ? ' · ' + job.detail : ''))}
        ${job.status === 'Pending' ? btn('cancelSchedule:' + job.id, 'Cancel schedule', '', 'danger') : ''}</li>`;
    });
    return panel(
      'Scheduled publications',
      hint(
        'Schedule a saved release here, or schedule an individual page from Pages. Times use this device’s time zone. Refresh to check results.'
      ) +
        (jobs.length ? `<ol class="cms-history">${jobs.join('')}</ol>` : '') +
        btn(
          'scheduleSite',
          'Schedule website',
          'history',
          '',
          dirty() || live(state.draft) ? 'disabled' : ''
        ) +
        btn(
          'refreshSchedules',
          'Refresh schedule',
          '',
          '',
          dirty() ? 'disabled' : ''
        )
    );
  }
  function versions() {
    if (review?.label === 'Schedule') {
      const scope = review.page
        ? 'Only “' +
          inspecting.pages[review.page] +
          '” will be published. Other content and navigation stay live as they are.'
        : 'The entire saved design and all pages marked for publication will replace the live site.';
      return panel(
        'Schedule publication',
        hint(
          (state.demo ? 'Local demo only. ' : '') +
            scope +
            ' Later draft edits are excluded. If the live target changes or fails review, this release will be blocked.'
        ) +
          `<label>Publish at (${escape(Intl.DateTimeFormat().resolvedOptions().timeZone)})<input type="datetime-local" id="publish-time" required></label>
        <output id="release-time"></output>
        <label class="cms-toggle"><input id="rights-checked" type="checkbox" disabled>I confirm asset rights and merchant approval for this release.</label>` +
          btn('schedule', 'Confirm schedule', 'check', 'solid', 'disabled') +
          btn('tab:history', 'Cancel review') +
          changes(review.changes)
      );
    }
    if (review)
      return panel(
        review.label === 'Published' ? 'Review publication' : 'Review rollback',
        hint(
          'Review v' +
            inspecting.id +
            ' against the live website. The preview includes private draft pages for inspection. Only pages marked for publication go live.'
        ) +
          `<label class="cms-toggle"><input id="rights-checked" type="checkbox" disabled>I confirm commercial asset rights and merchant approval.</label>` +
          btn('publish', 'Confirm publication', 'check', 'solid', 'disabled') +
          btn('tab:history', 'Cancel review') +
          changes(review.changes)
      );
    if (inspecting) {
      return panel(
        'Previewing version ' + inspecting.id,
        hint(
          inspecting.created +
            ' UTC · ' +
            inspecting.editor +
            ' · Your working copy is unchanged.'
        ),
        `<div class="cms-actions">${btn('tab:history', 'Back to history')}${restoreButton(inspecting)}</div>`
      );
    }
    const rows = state.history
      .map(
        (v) =>
          `<li><div><strong>v${v.id} · ${escape(v.action)}</strong>
        ${v.source ? `<small>from v${v.source}</small>` : ''}
        ${live(v.id) ? `<span class="cms-pill applied">${state.demo ? 'On demo' : 'Live'}</span>` : ''}
        ${v.id === state.draft ? '<span class="cms-pill">Current</span>' : ''}
        ${hint(v.created + ' UTC · ' + v.editor)}</div>
        <div class="cms-actions">${btn('inspect:' + v.id, 'Preview', 'preview', '', `aria-label="Preview version ${v.id}"`)}${btn('compare:' + v.id, 'Compare')}${restoreButton(v)}${!state.demo && ['Published', 'Rolled back'].includes(v.action) && v.id !== state.applied ? btn('prepare:' + v.id, 'Roll back', '', '', dirty() ? 'disabled' : '') : ''}</div></li>`
      )
      .join('');
    return (
      schedulePanel() +
      panel(
        tabs.history,
        hint(
          'Restore or reset to a private draft. Review changes before making them public.'
        ) +
          `<label>Compare against<select id="compare-base">${options(Object.fromEntries(state.history.map((v) => [v.id, 'v' + v.id + ' · ' + v.action])), state.applied)}</select></label>` +
          `<ol class="cms-history">${rows}</ol>`,
        btn('reset', 'Reset original design', '', 'danger')
      )
    );
  }
  function restoreButton(version) {
    return btn(
      'restore:' + version.id,
      'Restore',
      'history',
      '',
      version.id === state.draft ? 'disabled' : ''
    );
  }
  const live = (id) =>
    id === state.applied &&
    (state.demo ||
      ['Published', 'Rolled back'].includes(
        state.history.find((v) => v.id === id)?.action
      ));
  let past = [],
    future = [],
    snapshot,
    lastInput,
    lastTime,
    cacheError = false;
  const cacheKey = () => 'storefront-draft-' + state.workspace;
  let backupTimer,
    lastCached,
    backedUp,
    backupRequest = Promise.resolve();
  function backUp(draft, data) {
    const view = root;
    // Serialize requests so an older edit cannot finish after a newer one.
    backupRequest = backupRequest
      .then(async () => {
        await api('cms', {
          action: 'autosave',
          draft,
          document: data ? JSON.parse(data) : null,
        });
        if (root === view && data && data === snapshot.data) {
          backedUp = data;
          $('.cms-recovery').textContent = 'Backed up for this session';
        }
      })
      .catch(() => {
        /* The tab copy remains available and the UI reports its scope. */
      });
  }
  function cacheDraft() {
    const data = dirty() ? snapshot.data : null;
    if (data !== lastCached) {
      clearTimeout(backupTimer);
      backedUp = null;
      if (data)
        backupTimer = setTimeout(() => {
          if (!$('.cms-preview-error')?.textContent) backUp(state.draft, data);
        }, 1100);
      else if (lastCached) backUp(state.draft, null);
      lastCached = data;
    }
    try {
      if (dirty())
        sessionStorage.setItem(
          cacheKey(),
          JSON.stringify({ draft: state.draft, ...snapshot })
        );
      else sessionStorage.removeItem(cacheKey());
      cacheError = false;
    } catch {
      cacheError = true;
    }
  }
  function resetTimeline() {
    past = [];
    future = [];
    lastInput = null;
    snapshot = { data: JSON.stringify(doc), region, selected, tab };
  }
  function recover() {
    let saved;
    try {
      try {
        saved = JSON.parse(sessionStorage.getItem(cacheKey()));
      } catch {
        cacheError = true;
      }
      if (!saved && state.recovery)
        saved = { ...state.recovery, region: 'home', selected: 0, tab: 'home' };
      if (!saved || saved.data === snapshot.data) return;
      if (
        saved.draft !== state.draft &&
        !confirm(
          'The saved draft changed. Recover your older unsaved copy for review? Cancel discards that copy.'
        )
      ) {
        backUp(saved.draft, null);
        sessionStorage.removeItem(cacheKey());
        return;
      }
      const recovered = parseWorkingCopy(saved.data);
      // The recovery copy never advances the shared draft or public pointer.
      past.push(snapshot);
      restoreSnapshot(saved, recovered);
      toast('Recovered unsaved edits. Undo to return to the saved draft.');
    } catch {
      cacheError = true;
    }
  }
  function parseWorkingCopy(data) {
    // Media deletion is permanent. A recovered placement may reference an
    // unsaved asset removed since the snapshot was captured.
    return JSON.parse(data, (key, value) =>
      value &&
      typeof value.id === 'number' &&
      Object.hasOwn(value, 'alt') &&
      !assetById(value.id)
        ? null
        : value
    );
  }
  function restoreSnapshot(entry, copy) {
    doc = copy || parseWorkingCopy(entry.data);
    region = entry.region;
    selected = entry.selected;
    tab = entry.tab;
    snapshot = { ...entry, data: JSON.stringify(doc) };
    lastInput = null;
    cacheDraft();
  }
  function historyStep(undo) {
    const [source, target] = undo ? [past, future] : [future, past];
    if (inspecting || !source.length) return;
    target.push(snapshot);
    restoreSnapshot(source.pop());
    draw();
  }
  function remember(input) {
    let data = JSON.stringify(doc);
    if (data !== snapshot.data) {
      // An edit through any linked placement invalidates policy approval.
      const previous = JSON.parse(snapshot.data);
      for (const p of doc.pages.filter((p) => p.approved)) {
        const old = previous.pages.find((item) => item.id === p.id);
        if (
          old?.approved &&
          JSON.stringify(old.sections) !== JSON.stringify(p.sections)
        ) {
          p.approved = false;
          data = JSON.stringify(doc);
        }
      }
      const now = Date.now();
      if (!input || input !== lastInput || now - lastTime > 900) {
        past.push(snapshot);
        if (past.length > 30) past.shift();
      }
      lastInput = input;
      lastTime = now;
      future = [];
    }
    snapshot = { data, region, selected, tab };
    cacheDraft();
  }
  function status(input) {
    remember(input);
    const changed = dirty();
    $('[data-cms="undo"]').disabled = !!inspecting || !past.length;
    $('[data-cms="redo"]').disabled = !!inspecting || !future.length;
    $('.cms-recovery').textContent = changed
      ? backedUp === snapshot.data
        ? 'Backed up for this session'
        : cacheError
          ? 'Recovery unavailable. Save now.'
          : 'Backed up in this tab'
      : '';
    $('.cms-state').textContent = changed
      ? 'Unsaved changes'
      : live(state.draft)
        ? (state.demo ? 'Applied' : 'Published') + ' · v' + state.applied
        : 'Draft · v' + state.draft;
    $('.cms-state').classList.toggle('changed', changed);
    $('[data-cms="save"]').disabled = !!inspecting || !changed;
    const schedulePage = $('[data-cms="schedulePage"]');
    if (schedulePage)
      schedulePage.disabled = changed || owner().status === 'archived';
    $('[data-cms="apply"]').disabled =
      !!inspecting || changed || live(state.draft);
  }
  function draw() {
    linkedSections();
    const opened = new Set(
      Array.from(
        root.querySelectorAll('[data-list] > details[open]'),
        (item) => {
          const { list, position } = item.parentElement.dataset;
          return lists[list]?.entries[position];
        }
      )
    );
    resize?.disconnect();
    lists.length = 0;
    bindings.length = 0;
    const content = {
      home: homepage,
      header,
      announcement,
      footer,
      pages,
      templates,
      banner,
      brand,
      layout,
      media: library,
      history: versions,
    };
    const tools = tab === 'preview' ? '' : content[tab]();
    const split =
      !['media', 'history', 'preview'].includes(tab) || !!inspecting;
    root.innerHTML = `<div class="cms-title"><div><h1>Storefront Editor</h1><span class="cms-state" role="status"></span></div>
      <div class="cms-actions"><small class="cms-recovery"></small>${btn('undo', 'Undo') + btn('redo', 'Redo') + btn('save', 'Save draft', 'save') + btn('apply', state.demo ? 'Apply to demo' : 'Review & publish', 'check', 'solid')}</div></div>
      <nav class="cms-tabs" aria-label="Storefront editor">${Object.entries(
        tabs
      )
        .map(([key, label]) =>
          btn(
            'tab:' + key,
            label,
            key,
            '',
            key === tab ? 'aria-current="page"' : ''
          )
        )
        .join('')}</nav>
      <div class="cms-body ${split ? 'split' : ''}">${tools ? `<div class="cms-controls">${tools}</div>` : ''}
        ${split || tab === 'preview' || inspecting ? preview() : ''}</div>
      <dialog aria-label="Image settings"></dialog>`;
    for (const item of root.querySelectorAll('[data-list]')) {
      const { list, position } = item.dataset;
      if (opened.has(lists[list].entries[position]))
        item.querySelector('details').open = true;
    }
    status();
    if ($('iframe')) {
      resize = new ResizeObserver(sizeFrame);
      resize.observe($('.cms-stage'));
      sizeFrame();
    }
    queuePreview();
  }
  function move(from, to) {
    if (to < 0 || to >= items().length || from === to) return;
    resetApproval();
    items().splice(to, 0, ...items().splice(from, 1));
    selected = to;
    draw();
    const next = $(`[data-cms="${from < to ? 'down' : 'up'}:${to}"]`);
    (next.disabled ? $(`[data-cms="select:${to}"]`) : next).focus();
    toast(`Moved to position ${to + 1} of ${items().length}.`);
  }
  async function change(action, extra = {}) {
    const view = root;
    busy = true;
    view.inert = true;
    // Finish any in-flight recovery write before advancing the shared draft.
    clearTimeout(backupTimer);
    const draft = state.draft;
    try {
      await backupRequest;
      state = await api('cms', { action, revision: state.revision, ...extra });
    } finally {
      if (root === view && state.draft === draft && dirty() && backedUp !== snapshot.data) {
        lastCached = null;
        cacheDraft();
      }
      view.inert = false;
      busy = false;
    }
  }
  function resetApproval() {
    if (owner()?.approved) {
      owner().approved = false;
      const control = bindings.findIndex(
        (b) => b.object === owner() && b.key === 'approved'
      );
      if (control >= 0) $(`[data-field="${control}"]`).checked = false;
    }
  }
  function editList(group, i, operation) {
    const { entries, defaultEntry } = lists[group];
    let next = i;
    if (operation === 'remove') {
      if (!confirm('Remove this entry?')) return;
      entries.splice(i, 1);
    } else if (operation === 'add' || operation === 'copy') {
      next = operation === 'add' ? entries.length : i + 1;
      entries.splice(
        next,
        0,
        structuredClone(operation === 'add' ? defaultEntry : entries[i])
      );
    } else {
      next =
        operation === 'up' ? i - 1 : operation === 'down' ? i + 1 : operation;
      entries.splice(next, 0, ...entries.splice(i, 1));
    }
    resetApproval();
    draw();
    const id = lists.findIndex((l) => l.entries === entries);
    const target =
      $(`[data-list="${id}"][data-position="${next}"]`) ||
      $(`[data-cms="list:${id}:0:add"]`);
    for (
      let parent = target?.parentElement;
      parent;
      parent = parent.parentElement
    )
      if (parent.tagName === 'DETAILS') parent.open = true;
    if (target?.matches('.cms-entry')) {
      const details = target.querySelector('details');
      details.open = true;
      details.querySelector('summary').focus();
    } else target?.focus();
  }
  const regionTab = () =>
    region === 'home'
      ? 'home'
      : region.startsWith('page:')
        ? 'pages'
        : 'templates';
  async function clicked(event) {
    const button = event.target.closest('[data-cms]');
    if (!button || busy) return;
    const [action, value, position, operation] = button.dataset.cms.split(':'),
      index = Number(value);
    const sections = items();
    try {
      if (
        [
          'toggle',
          'inherit',
          'add',
          'addBanner',
          'duplicate',
          'defaults',
        ].includes(action)
      )
        resetApproval();
      switch (action) {
        case 'undo':
        case 'redo':
          return historyStep(action === 'undo');
        case 'list':
          return editList(index, Number(position), operation);
        case 'custom':
          if (
            !confirm(
              'Remove sample styling and bundled artwork from the working copy?'
            )
          )
            return;
          doc.brand.sample = false;
          for (const s of doc.sections)
            if (s.kind === 'banner') s.bundled = false;
          break;
        case 'starter':
          if (
            !confirm(
              'Replace the entire working design with a clean store? Unsaved changes will be lost.'
            )
          )
            return;
          doc = structuredClone(state.starter);
          region = 'home';
          selected = 0;
          break;
        case 'customProduct':
          region = 'product:' + $('#product-layout').value;
          doc.templates[region] = structuredClone(doc.templates.product);
          selected = 0;
          break;
        case 'resetProduct':
          if (
            !confirm(
              'Remove this custom layout and follow the default product template?'
            )
          )
            return;
          delete doc.templates[region];
          region = 'product';
          selected = 0;
          break;
        case 'page':
          region = 'page:' + doc.pages[index].id;
          selected = 0;
          break;
        case 'create':
        case 'copyPage': {
          const page = structuredClone(
            action === 'create'
              ? state.pageTypes[$('#new-page').value]
              : owner()
          );
          if (action === 'copyPage')
            page.title = page.title.slice(0, 114) + ' copy';
          const slug = page.slug.slice(0, 73).replace(/-+$/, '');
          let counter = 1;
          while (doc.pages.some((p) => p.slug === page.slug))
            page.slug = slug + '-' + ++counter;
          page.id = crypto.randomUUID();
          page.status = 'draft';
          page.approved = false;
          doc.pages.push(page);
          region = 'page:' + page.id;
          selected = 0;
          break;
        }
        case 'archive':
          if (
            !confirm(
              'Archive this page on the next publication? Remove its navigation links as well.'
            )
          )
            return;
          owner().status = 'archived';
          break;
        case 'share': {
          const name = $('#share-name').value.trim();
          if (!name || linkedSections().has(name) || /[<>]/.test(name))
            return toast('Enter a unique name without markup.');
          current().sync = name;
          break;
        }
        case 'link':
          resetApproval();
          selected = sections.length;
          sections.push(linkedSections().get($('#shared-section').value));
          tab = regionTab();
          break;
        case 'unlink':
          resetApproval();
          sections[selected] = structuredClone(current());
          delete current().sync;
          break;
        case 'duplicate':
          sections.splice(selected + 1, 0, structuredClone(current()));
          selected++;
          delete current().sync;
          break;
        case 'compare':
          return await compare(index);
        case 'prepare':
          return await prepare(index);
        case 'schedulePage':
        case 'scheduleSite':
          return await prepare(
            state.draft,
            action === 'schedulePage' ? owner().id : ''
          );
        case 'schedule': {
          if (!review || !$('#rights-checked').checked) return;
          const input = $('#publish-time');
          const date = new Date(input.value);
          const due = date.getTime() / 1000;
          if (
            !Number.isFinite(due) ||
            due <= Date.now() / 1000 ||
            due > Date.now() / 1000 + 366 * 86400
          )
            return toast('Choose a future date within the next year.');
          if (
            !confirm(
              'Schedule v' + inspecting.id + ' for ' + localTime(due) + '?'
            )
          )
            return;
          await change('schedule', {
            version: inspecting.id,
            page: review.page,
            token: review.token,
            due,
            confirm: true,
            clearance: true,
          });
          review = inspecting = null;
          toast('Publication scheduled.');
          break;
        }
        case 'cancelSchedule':
          if (!confirm('Cancel this scheduled release?')) return;
          await change('cancelSchedule', { id: index, confirm: true });
          toast('Schedule cancelled.');
          break;
        case 'refreshSchedules':
          if (dirty()) return;
          state = await api('cms');
          doc = structuredClone(state.document);
          region = 'home';
          selected = 0;
          resetTimeline();
          break;
        case 'publish':
          if (!review || !$('#rights-checked').checked) return;
          if (
            !confirm(
              'Publish version ' +
                inspecting.id +
                ' now? This replaces the live site and working draft.'
            )
          )
            return;
          await change('publish', {
            version: inspecting.id,
            confirm: true,
            clearance: true,
            token: review.token,
          });
          review = inspecting = null;
          doc = structuredClone(state.document);
          region = 'home';
          selected = 0;
          resetTimeline();
          toast('Website published.');
          break;
        case 'tab':
          inspecting = review = null;
          tab = value;
          if (tab === 'home' && region !== 'home') {
            region = 'home';
            selected = 0;
          }
          if (tab === 'pages' && !owner()?.id) {
            region = doc.pages.length ? 'page:' + doc.pages[0].id : 'home';
            selected = 0;
          }
          if (tab === 'templates' && !Object.hasOwn(doc.templates, region)) {
            region = 'collection';
            selected = 0;
          }
          if (tab === 'banner' && current()?.kind !== 'banner')
            selected = Math.max(
              0,
              sections.findIndex((s) => s.kind === 'banner')
            );
          break;
        case 'inspect':
          historicalView = tab === 'pages' ? region : 'home';
          tab = 'history';
          inspecting = state.history.find((v) => v.id === index);
          break;
        case 'device':
          device = value;
          break;
        case 'select':
          selected = index;
          break;
        case 'up':
          return move(index, index - 1);
        case 'down':
          return move(index, index + 1);
        case 'toggle':
          sections[index].visible = !sections[index].visible;
          break;
        case 'inherit':
          current().background = '';
          break;
        case 'addBanner':
        case 'add':
          selected = sections.length;
          sections.push(
            structuredClone(
              state.components[
                action === 'addBanner' ? 'banner' : $('#section-type').value
              ]
            )
          );
          tab = action === 'addBanner' ? 'banner' : regionTab();
          break;
        case 'remove':
          if (!confirm('Remove this section and all its blocks?')) return;
          resetApproval();
          sections.splice(selected, 1);
          selected = Math.max(0, selected - 1);
          break;
        case 'defaults':
          if (
            !confirm(
              'Replace all homepage sections and banner settings with their defaults? Branding will stay unchanged.'
            )
          )
            return;
          doc.sections = structuredClone(state.defaults.sections);
          selected = 0;
          break;
        case 'uploadVideo':
        case 'upload':
        case 'edit':
        case 'replace':
          return mediaDialog(action, index);
        case 'cancel':
          return $('dialog').close();
        case 'delete':
          if (!confirm('Permanently delete this unused file?')) return;
          await change('delete', { id: index, confirm: true });
          toast('File deleted.');
          break;
        case 'save':
        case 'apply':
        case 'restore':
        case 'reset': {
          if (action === 'apply' && !state.demo)
            return await prepare(state.draft);
          const messages = {
            apply: `Approve and apply v${state.draft} to the local demo? This replaces the current demo design.`,
            restore: `Restore v${index} as a new draft? Unsaved edits will be lost.`,
            reset:
              'Reset content and branding to the original design in a new draft? Unsaved edits will be lost.',
          };
          if (action !== 'save' && !confirm(messages[action])) return;
          const payload =
            action === 'save' ? { document: doc } : { confirm: true };
          if (action === 'restore') payload.version = index;
          await change(action, payload);
          inspecting = null;
          doc = structuredClone(state.document);
          if (['restore', 'reset'].includes(action)) {
            selected = 0;
            region = 'home';
          }
          resetTimeline();
          toast(
            action === 'apply' ? 'Design applied to the demo.' : 'Draft saved.'
          );
          break;
        }
        default:
          return;
      }
      draw();
      if (action === 'add')
        $('.cms-controls section:nth-child(2) input[type="text"]')?.focus();
      else if (action === 'inspect')
        $('.cms-actions [data-cms="tab:history"]')?.focus();
      else
        $(`[data-cms="${button.dataset.cms}"]`)?.focus({ preventScroll: true });
    } catch (error) {
      toast(error.message);
    }
  }
  async function prepare(version, scope) {
    if (dirty()) return;
    busy = true;
    root.inert = true;
    try {
      review = await api('cms', {
        action: scope === undefined ? 'prepare' : 'prepareSchedule',
        ...(scope === undefined ? {} : { page: scope }),
        revision: state.revision,
        version,
      });
      inspecting = state.history.find((v) => v.id === version);
      historicalView = 'home';
      tab = 'history';
      draw();
    } finally {
      busy = false;
      root.inert = false;
    }
  }
  function edited(event) {
    const el = event.target;
    if (el.id === 'publish-time') {
      const date = new Date(el.value);
      $('#release-time').textContent = Number.isFinite(date.getTime())
        ? date.toUTCString()
        : '';
      return;
    }
    if (el.id === 'rights-checked') {
      $('[data-cms="publish"],[data-cms="schedule"]').disabled = !el.checked;
      return;
    }
    if (el.id === 'template-picker') {
      region = el.value;
      selected = 0;
      return draw();
    }
    if (el.id === 'historical-view') {
      historicalView = el.value;
      return queuePreview();
    }
    if (el.hasAttribute('data-pick')) {
      const field = $(`[data-field="${el.dataset.pick}"]`);
      field.value = el.value;
      field.dispatchEvent(new Event('input', { bubbles: true }));
      return;
    }
    if (el.type === 'search') {
      let count = 0;
      for (const asset of root.querySelectorAll('[data-search]')) {
        asset.hidden = !asset.dataset.search.includes(
          el.value.trim().toLowerCase()
        );
        if (!asset.hidden) count++;
      }
      $('#no-assets').hidden = !!count;
      return;
    }
    if (!el.hasAttribute('data-field')) return;
    const binding = bindings[el.dataset.field];
    const { object, key } = binding;
    if (key !== 'approved' && ['pages', 'layout', 'banner'].includes(tab))
      resetApproval();
    if (binding.image) {
      setImage(binding, assetById(Number(el.value)));
      return draw();
    }
    if (el.type === 'checkbox') object[key] = el.checked;
    else if (el.type === 'number' || key === 'columns')
      object[key] = el.value === '' ? null : Number(el.value);
    else object[key] = el.value;
    if (el.type === 'color') el.nextElementSibling.value = el.value;
    if (el.type === 'text' && el.closest('.swatch') && el.validity.valid)
      el.previousElementSibling.value = el.value || '#ffffff';
    const entry = el.closest('.cms-entry');
    if (entry && ['label', 'title'].includes(key)) {
      const name = object.title || object.label || 'Untitled';
      entry.querySelector('summary').textContent = name;
      for (const control of entry.querySelectorAll(
        ':scope > .cms-row button'
      )) {
        const direction = control.dataset.cms.split(':').at(-1);
        control.title =
          (direction === 'remove'
            ? 'Remove '
            : direction === 'copy'
              ? 'Duplicate '
              : 'Move ') +
          name +
          (['up', 'down'].includes(direction) ? ' ' + direction : '');
        control.setAttribute('aria-label', control.title);
      }
    }
    if (key === 'heading' && object.kind === 'info')
      $(`[data-cms="select:${selected}"]`).textContent =
        (el.value || kinds.info) + (object.sync ? ' · ' + object.sync : '');
    if (
      key === 'link' &&
      el.previousElementSibling?.querySelector('[data-pick]')
    ) {
      const chooser = el.previousElementSibling.querySelector('[data-pick]');
      chooser.value = el.value;
      if (chooser.selectedIndex < 0) chooser.selectedIndex = 0;
    }
    if (key === 'visible' && object.kind && $('.layers')) return draw();
    status(
      ['text', 'textarea', 'url', 'number', 'color'].includes(el.type)
        ? el
        : null
    );
    queuePreview(220);
  }
  function open(container, data, initial = 'home') {
    Object.assign(
      kinds,
      data.types,
      data.demo
        ? {
            guides: 'Play guides',
            catalog: 'Product collection',
            info: 'Information',
          }
        : {}
    );
    tabs.brand = data.demo ? 'Branding' : 'Global Branding';
    tabs.history = data.demo ? 'Version History' : 'Publication History';
    region =
      initial === 'pages' && data.document.pages.length
        ? 'page:' + data.document.pages[0].id
        : 'home';
    review = null;
    root = document.createElement('div');
    root.className = 'cms';
    container.replaceChildren(root);
    state = data;
    lastCached = backedUp = null;
    doc = structuredClone(data.document);
    selected = 0;
    device = 'desktop';
    inspecting = null;
    tab = initial;
    resetTimeline();
    recover();
    root.onkeydown = (event) => {
      if (
        busy ||
        inspecting ||
        $('dialog').open ||
        !(event.ctrlKey || event.metaKey) ||
        event.altKey
      )
        return;
      if (event.key.toLowerCase() === 'z' || event.key.toLowerCase() === 'y') {
        event.preventDefault();
        historyStep(event.key.toLowerCase() === 'z' && !event.shiftKey);
      }
    };
    root.onclick = clicked;
    root.oninput = edited;
    root.ondragstart = (event) => {
      if (event.target.closest('.cms-grip')) {
        listDrag = event.target.closest('[data-list]').dataset;
        event.dataTransfer.setData('text/plain', listDrag.position);
        return;
      }
      const layer = event.target.closest('[data-layer]');
      if (!layer) return;
      dragging = Number(layer.dataset.layer);
      event.dataTransfer.setData('text/plain', String(dragging));
      event.dataTransfer.effectAllowed = 'move';
    };
    root.ondragover = (event) => {
      if (
        listDrag &&
        event.target.closest('[data-list]')?.dataset.list === listDrag.list
      ) {
        event.preventDefault();
        return;
      }
      const layer = event.target.closest('[data-layer]');
      if (!layer || dragging == null) return;
      event.preventDefault();
      $('.drop')?.classList.remove('drop');
      layer.classList.add('drop');
    };
    root.ondragend = () => {
      dragging = listDrag = null;
      $('.drop')?.classList.remove('drop');
    };
    root.ondrop = (event) => {
      const item = event.target.closest('[data-list]');
      if (listDrag && item?.dataset.list === listDrag.list) {
        event.preventDefault();
        editList(
          Number(listDrag.list),
          Number(listDrag.position),
          Number(item.dataset.position)
        );
        return root.ondragend();
      }
      const layer = event.target.closest('[data-layer]');
      if (!layer || dragging == null) return;
      event.preventDefault();
      move(dragging, Number(layer.dataset.layer));
      root.ondragend();
    };
    draw();
  }
  function close() {
    clearTimeout(backupTimer);
    lastCached = backedUp = null;
    clearTimeout(timer);
    previewId++;
    resize?.disconnect();
    root?.remove();
    root = state = doc = inspecting = snapshot = review = lastInput = null;
    past = [];
    future = [];
  }
  window.addEventListener('beforeunload', (event) => {
    if (dirty() || busy) {
      event.preventDefault();
      event.returnValue = true;
    }
  });
  return {
    open,
    close,
    canLeave: () => {
      if (busy) return false;
      if (!dirty()) return true;
      if (!confirm('Discard unsaved editor changes?')) return false;
      clearTimeout(backupTimer);
      backUp(state.draft, null);
      try {
        sessionStorage.removeItem(cacheKey());
      } catch {
        /* Storage unavailable. */
      }
      return true;
    },
  };
})();
