// Storefront Editor runs inside the existing admin shell. Only the CMS API saves data.
const storefrontEditor = (() => {
  const nonce = document.currentScript.nonce;
  const tabs = {
    home: 'Homepage',
    banner: 'Banners',
    brand: 'Branding',
    layout: 'Layout',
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
    `${asset.width} × ${asset.height} · ${(asset.bytes / 1024).toFixed(1)} KB`;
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
  const current = () => doc.sections[selected];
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
      html = `<textarea ${attr} maxlength="1500" rows="3">${escape(value)}</textarea>`;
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
    const items = Object.fromEntries(state.media.map((a) => [a.id, a.name]));
    const id = bindings.push({ object: obj, key, image: true }) - 1;
    return `<div class="cms-image">${asset ? thumb(asset) : icon('banner')}
      <label>${label}<select data-field="${id}">${options({ '': key === 'mobileImage' ? 'Use desktop' : 'Default', ...items }, asset?.id || '')}</select></label>
      ${tool('upload:' + id, 'Upload ' + label.toLowerCase(), 'upload')}</div>`;
  }
  function layers() {
    const rows = doc.sections
      .map((s, i) => {
        const name = s.kind === 'info' ? s.heading : kinds[s.kind];
        return `<div draggable="true" data-layer="${i}" class="layer ${i === selected ? 'active' : ''} ${s.visible ? '' : 'dim'}">
        ${icon('grip')}${btn('select:' + i, name, '', 'layer-name', `aria-pressed="${i === selected}"`)}
        ${tool('up:' + i, 'Move ' + name + ' up', 'up', i === 0 ? 'disabled' : '')}
        ${tool('down:' + i, 'Move ' + name + ' down', 'down', i === doc.sections.length - 1 ? 'disabled' : '')}
        ${tool('toggle:' + i, (s.visible ? 'Hide ' : 'Show ') + name, s.visible ? 'preview' : 'off')}
      </div>`;
      })
      .join('');
    return panel(
      'Page sections',
      `<div class="layers">${rows}</div>`,
      btn(
        'add',
        'Add section',
        'add',
        'text-action',
        doc.sections.length >= 25 ? 'disabled' : ''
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
    if (s.items)
      fields += s.items
        .map((_, i) =>
          field(
            s.items,
            i,
            s.kind === 'perks'
              ? 'Benefit ' + (i + 1)
              : `Guide ${Math.floor(i / 2) + 1} ${i % 2 ? 'description' : 'title'}`,
            'text',
            'maxlength="100"'
          )
        )
        .join('');
    if (s.kind === 'info')
      fields +=
        imageField(s, 'image', 'Section image') +
        field(
          s,
          'imageSide',
          'Image alignment',
          choices(['left', 'right', 'top', 'bottom'])
        );
    return fields + align(s) + background(s);
  }
  const visibility = (s) => field(s, 'visible', 'Visible', 'checkbox');
  function homepage() {
    const s = current();
    return (
      layers() +
      panel(
        kinds[s.kind],
        copyFields(s) +
          (s.kind === 'banner'
            ? btn('tab:banner', 'Edit banner images', 'banner')
            : '') +
          (s.kind === 'info'
            ? btn('remove', 'Remove section', '', 'danger')
            : ''),
        visibility(s)
      ) +
      btn('defaults', 'Restore default homepage', 'history', 'text-action')
    );
  }
  function banner() {
    const s = current();
    return (
      panel(
        'Banner images',
        imageField(s, 'image', 'Desktop image') +
          imageField(s, 'mobileImage', 'Mobile image') +
          pair(
            field(s, 'fit', 'Image fit', {
              cover: 'Crop to fill',
              contain: 'Fit inside',
            }),
            num(s, 'zoom', 'Zoom (%)', 100, 250)
          ) +
          pair(
            num(s, 'x', 'Horizontal (%)', 0, 100),
            num(s, 'y', 'Vertical (%)', 0, 100)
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
      ) + panel('Banner copy', copyFields(s))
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
          imageField(b, 'logo', 'Website logo') +
          imageField(b, 'favicon', 'Favicon')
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
          num(b, 'spacing', 'Spacing (px)', 8, 32)
        )
      )
    );
  }
  function layout() {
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
              : num(l, 'height', 'Min. height (px)', 0, 1000),
            num(l, 'padding', 'Padding (px)', -1, 160),
            num(l, 'margin', 'Margin (px)', 0, 160)
          ) +
          hint(
            'Vertical spacing applies to this device. Use −1 for default padding.'
          ) +
          background(s),
        visibility(s)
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
        const { html } = await api('cms', { action: 'preview', ...source });
        if (id !== previewId) return;
        $('.cms-preview-error').textContent = '';
        const scroll = frame.contentWindow.scrollY;
        frame.onload = () => {
          if (id !== previewId) return;
          const content = frame.contentDocument;
          syncBannerAlt(content);
          const grid = content.querySelector('#products');
          if (grid) grid.innerHTML = config.products.map(card).join('');
          const block = content.querySelector(`[data-block="${selected}"]`);
          if (scroll) frame.contentWindow.scrollTo(0, scroll);
          else if (block && ['home', 'layout', 'banner'].includes(tab)) {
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
    for (const obj of [doc.brand, ...doc.sections]) {
      for (const key of ['logo', 'favicon', 'image', 'mobileImage']) {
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
        'Use cleared images for the local demo. A rights record does not grant commercial permission.'
      ) +
        `<input type="search" aria-label="Search images" placeholder="Search name, alt text or source">
      <div class="asset-grid">${cards}</div><p class="cms-hint" id="no-assets" ${cards ? 'hidden' : ''}>${cards ? 'No matching images.' : 'Upload an image to use it in a banner, section or brand.'}</p>`,
      btn('upload', 'Upload image', 'upload', 'solid')
    );
  }
  function mediaDialog(action, index) {
    const asset = action === 'upload' ? null : assetById(index);
    const editing = action === 'edit';
    const details = editing ? asset : {};
    const placement = action === 'upload' ? bindings[index] : null;
    const modal = $('dialog');
    const replacement = asset?.usage.length
      ? 'Saved versions keep the original file. The new image replaces matching placements in the working draft.'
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
      <div class="cms-row"><h2>${editing ? 'Image details' : asset ? 'Replace image' : 'Upload image'}</h2>${tool('cancel', 'Close', 'close')}</div>
      ${asset ? `<div class="cms-image">${thumb(asset)}<div>${escape(asset.name)}${hint(fileInfo(asset))}</div></div>` : ''}
      ${
        editing
          ? `<details><summary>Usage references (${asset.usage.length})</summary><ul>${uses || '<li>No saved uses</li>'}</ul></details>`
          : `<label>Image file<input type="file" required accept="image/jpeg,image/png,image/webp" name="photo"></label>${hint('JPG, PNG or WebP · 5 MB maximum · 24 megapixels or less')}`
      }
      ${asset && !editing ? hint(replacement) : ''}
      <label>File name<input required maxlength="160" name="name" value="${escape(details.name)}"></label>
      <label>Alternative text<input maxlength="240" name="alt" value="${escape(details.alt)}"></label>
      <label>Rights status<select name="rights">${options(rights, details.rights || 'unverified')}</select></label>
      <label>Source or creator<input name="provenance" maxlength="500" value="${escape(details.provenance)}"></label>
      <label>Licence or permission record<textarea rows="2" name="licence" maxlength="500">${escape(details.licence)}</textarea></label>
      ${hint('Include the source and permission record for cleared assets. Unverified images can only be previewed.')}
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
        if (!confirm('Replace this image? ' + replacement)) return;
        data.id = asset.id;
        data.confirm = true;
      }
      const button = form.querySelector('button.solid');
      button.disabled = true;
      try {
        if (editing) data.id = asset.id;
        else data.photo = await encodePhoto(data.photo);
        await change(editing ? 'metadata' : action, data);
        const updated = assetById(state.target);
        if (placement) setImage(placement, updated);
        if (asset)
          for (const binding of placements(asset.id))
            setImage(binding, updated);
        modal.close();
        draw();
        toast(
          editing
            ? 'Media details saved.'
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
  function versions() {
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
        ${v.id === state.applied ? '<span class="cms-pill applied">On demo</span>' : ''}
        ${v.id === state.draft ? '<span class="cms-pill">Current</span>' : ''}
        ${hint(v.created + ' UTC · ' + v.editor)}</div>
        <div class="cms-actions">${btn('inspect:' + v.id, 'Preview', 'preview', '', `aria-label="Preview version ${v.id}"`)}${restoreButton(v)}</div></li>`
      )
      .join('');
    return panel(
      'Version History',
      hint(
        'Restoring or resetting creates a draft. Apply it separately to change the demo.'
      ) + `<ol class="cms-history">${rows}</ol>`,
      btn('reset', 'Reset original design', '', 'danger')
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
  function status() {
    const changed = dirty();
    $('.cms-state').textContent = changed
      ? 'Unsaved changes'
      : state.draft === state.applied
        ? 'Applied · v' + state.applied
        : 'Draft · v' + state.draft;
    $('.cms-state').classList.toggle('changed', changed);
    $('[data-cms="save"]').disabled = !!inspecting || !changed;
    $('[data-cms="apply"]').disabled =
      !!inspecting || !state.demo || changed || state.draft === state.applied;
  }
  function draw() {
    resize?.disconnect();
    bindings.length = 0;
    const content = {
      home: homepage,
      banner,
      brand,
      layout,
      media: library,
      history: versions,
    };
    const tools = tab === 'preview' ? '' : content[tab]();
    const split = ['home', 'banner', 'brand', 'layout'].includes(tab);
    root.innerHTML = `<div class="cms-title"><div><h1>Storefront Editor</h1><span class="cms-state" role="status"></span></div>
      <div class="cms-actions">${btn('save', 'Save draft', 'save') + btn('apply', 'Apply to demo', 'check', 'solid')}</div></div>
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
    status();
    if ($('iframe')) {
      resize = new ResizeObserver(sizeFrame);
      resize.observe($('.cms-stage'));
      sizeFrame();
    }
    queuePreview();
  }
  function move(from, to) {
    if (to < 0 || to >= doc.sections.length || from === to) return;
    doc.sections.splice(to, 0, ...doc.sections.splice(from, 1));
    selected = to;
    draw();
    const next = $(`[data-cms="${from < to ? 'down' : 'up'}:${to}"]`);
    (next.disabled ? $(`[data-cms="select:${to}"]`) : next).focus();
    toast(`Moved to position ${to + 1} of ${doc.sections.length}.`);
  }
  async function change(action, extra = {}) {
    const view = root;
    busy = true;
    view.inert = true;
    try {
      state = await api('cms', { action, revision: state.revision, ...extra });
    } finally {
      view.inert = false;
      busy = false;
    }
  }
  async function clicked(event) {
    const button = event.target.closest('[data-cms]');
    if (!button || busy) return;
    const [action, value] = button.dataset.cms.split(':'),
      index = Number(value);
    const sections = doc.sections;
    try {
      switch (action) {
        case 'tab':
          inspecting = null;
          tab = value;
          if (tab === 'banner')
            selected = sections.findIndex((s) => s.kind === 'banner');
          break;
        case 'inspect':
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
        case 'add':
          selected = sections.length;
          sections.push(structuredClone(state.info));
          tab = 'home';
          break;
        case 'remove':
          if (!confirm('Remove this information section?')) return;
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
        case 'upload':
        case 'edit':
        case 'replace':
          return mediaDialog(action, index);
        case 'cancel':
          return $('dialog').close();
        case 'delete':
          if (!confirm('Permanently delete this unused image?')) return;
          await change('delete', { id: index, confirm: true });
          toast('Image deleted.');
          break;
        case 'save':
        case 'apply':
        case 'restore':
        case 'reset': {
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
          if (['restore', 'reset'].includes(action)) selected = 0;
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
        $('.cms-actions [data-cms="tab:history"]').focus();
      else
        $(`[data-cms="${button.dataset.cms}"]`)?.focus({ preventScroll: true });
    } catch (error) {
      toast(error.message);
    }
  }
  function edited(event) {
    const el = event.target;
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
    if (key === 'heading' && object.kind === 'info')
      $(`[data-cms="select:${selected}"]`).textContent = el.value;
    if (key === 'visible' && $('.layers')) return draw();
    status();
    queuePreview(220);
  }
  function open(container, data) {
    root = document.createElement('div');
    root.className = 'cms';
    container.replaceChildren(root);
    state = data;
    doc = structuredClone(data.document);
    selected = 0;
    device = 'desktop';
    inspecting = null;
    tab = 'home';
    root.onclick = clicked;
    root.oninput = edited;
    root.ondragstart = (event) => {
      const layer = event.target.closest('[data-layer]');
      if (!layer) return;
      dragging = Number(layer.dataset.layer);
      event.dataTransfer.setData('text/plain', String(dragging));
      event.dataTransfer.effectAllowed = 'move';
    };
    root.ondragover = (event) => {
      const layer = event.target.closest('[data-layer]');
      if (!layer || dragging == null) return;
      event.preventDefault();
      $('.drop')?.classList.remove('drop');
      layer.classList.add('drop');
    };
    root.ondragend = () => {
      dragging = null;
      $('.drop')?.classList.remove('drop');
    };
    root.ondrop = (event) => {
      const layer = event.target.closest('[data-layer]');
      if (!layer || dragging == null) return;
      event.preventDefault();
      move(dragging, Number(layer.dataset.layer));
      root.ondragend();
    };
    draw();
  }
  function close() {
    clearTimeout(timer);
    previewId++;
    resize?.disconnect();
    root?.remove();
    root = state = doc = inspecting = null;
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
    canLeave: () =>
      !busy && (!dirty() || confirm('Discard unsaved editor changes?')),
  };
})();
