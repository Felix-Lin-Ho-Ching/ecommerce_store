// Extra administrator sections. Server permissions are checked independently on every request.
const workbench = (() => {
  const names = {
    readiness: 'Launch & tasks',
    studio: 'Catalog tools',
    supply: 'Purchasing',
    dispatch: 'Packing & labels',
    care: 'Service desk',
    growth: 'Promotions & insights',
    books: 'Bookkeeping',
  };
  const e = escape;
  const hidden = (k, v) =>
    '<input type="hidden" name="' + k + '" value="' + e(v) + '">';
  const option = (k, l, items, v = '') =>
    '<label>' +
    e(l) +
    '<select required name="' +
    k +
    '">' +
    items
      .map(
        ([id, label]) =>
          '<option value="' +
          e(id) +
          '"' +
          (String(id) === String(v) ? ' selected' : '') +
          '>' +
          e(label) +
          '</option>'
      )
      .join('') +
    '</select></label>';
  const select = (k, l, items) =>
    option(
      k,
      l,
      items.map((a) => [a, a])
    );
  const txt = (k, l, v = '', required = true, type = 'text', props = '') =>
    '<label>' +
    e(l) +
    '<input type="' +
    type +
    '" name="' +
    k +
    '" ' +
    (required ? 'required ' : '') +
    'value="' +
    e(v) +
    '" ' +
    props +
    '></label>';
  const num = (k, l, v = 0, min = 0, max = 10000000) =>
    txt(k, l, v, true, 'number', 'min="' + min + '" max="' + max + '"');
  const check = (k, l, on) =>
    '<label class="ops-check"><input type="checkbox" name="' +
    e(k) +
    '" ' +
    (on ? 'checked' : '') +
    '>' +
    e(l) +
    '</label>';
  const memo = (k, l) =>
    '<label>' +
    l +
    '<textarea name="' +
    k +
    '" required rows="3"></textarea></label>';
  const form = (action, fields, label, question = '') =>
    '<form class="wb-form panel-form" method="post" data-operation="' +
    action +
    '" data-confirm="' +
    e(question) +
    '">' +
    fields +
    '<button class="button">' +
    label +
    '</button><output role="status" class="error"></output></form>';
  const fold = (label, html) =>
    '<details class="ops-fold"><summary>' +
    e(label) +
    '</summary>' +
    html +
    '</details>';
  const section = (label, html) =>
    '<section class="ops-card"><h2>' + e(label) + '</h2>' + html + '</section>';
  const hero = (tab, description) => heading(names[tab], description);
  const metric = (items) =>
    '<div class="kpis">' +
    items
      .map(
        ([l, v]) =>
          '<div class="kpi">' + e(l) + '<strong>' + e(v) + '</strong></div>'
      )
      .join('') +
    '</div>';
  const list = (v, key = 'variant', label = 'Option') =>
    option(
      key,
      label,
      v.map((r) => [r.id, r.sku + ' · ' + (r.name || '')])
    );
  const csv = (label, entries) =>
    '<button type="button" class="secondary" data-download="' +
    e(JSON.stringify(entries)) +
    '">' +
    e(label) +
    '</button>';
  const matrix = (labels, items) =>
    table(
      labels,
      items.map((row) => row.map(e))
    );
  const asDate = (t) =>
    t ? new Date(t * 1000).toISOString().slice(0, 16).replace('T', ' ') : '';
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' || !event.target.matches('[data-scan]')) return;
    event.preventDefault();
    const input = event.target,
      area = input.closest('.pick-check'),
      code = input.value.trim();
    input.value = '';
    const found = Array.from(area.querySelectorAll('[data-sku]')).filter(
      (x) => code && (x.dataset.barcode === code || x.dataset.sku === code)
    );
    const line = found[0],
      msg = area.querySelector('output');
    if (found.length !== 1) {
      msg.textContent = 'Check this code against the order.';
      return;
    }
    const tally = line.querySelector('progress');
    if (tally.value === tally.max) {
      msg.textContent = 'All units already scanned for this SKU.';
      return;
    }
    tally.value++;
    line.querySelector('strong').textContent = tally.value + ' / ' + tally.max;
    msg.textContent = Array.from(area.querySelectorAll('progress')).every(
      (p) => p.value === p.max
    )
      ? 'All remaining units checked.'
      : line.dataset.sku + ' checked.';
  });
  document.addEventListener('click', (event) => {
    const button = event.target.closest('[data-download],[data-print]');
    if (!button) return;
    if (button.hasAttribute('data-print')) {
      const slip = button.closest('.wb-slip');
      slip.classList.add('printing');
      try {
        window.print();
      } finally {
        slip.classList.remove('printing');
      }
      return;
    }
    const data = JSON.parse(button.dataset.download);
    if (!data.length) return toast('No entries for this period');
    const cols = Object.keys(data[0]);
    const cell = (value) => {
      let t = String(value ?? '');
      if (typeof value === 'string' && /^\s*[=+@-]/.test(t)) t = "'" + t;
      return '"' + t.replaceAll('"', '""') + '"';
    };
    const content = [cols, ...data.map((row) => cols.map((k) => row[k]))]
      .map((row) => row.map(cell).join(','))
      .join('\r\n');
    const link = document.createElement('a');
    link.download =
      button.textContent.toLowerCase().replace(/\W+/g, '-') + '.csv';
    link.href = URL.createObjectURL(new Blob([content], { type: 'text/csv' }));
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 2000);
  });
  function readiness(d) {
    const link = (key, label) =>
      '<a class="mcf-link" href="/admin?section=' +
      (key === 'market' && !usStore ? 'overview' : key) +
      '">' +
      e(label) +
      '</a>';
    return (
      hero(
        'readiness',
        d.demo
          ? 'Demo store · Live delivery, tax and account checks still need verification.'
          : 'Review outstanding tasks and the configuration for this store.'
      ) +
      metric([
        [
          'Configuration checks',
          d.checks.filter((r) => r[2]).length + ' / ' + d.checks.length,
        ],
        ['Active options', d.options.length],
        ['Needs a review', d.options.filter((v) => v.issues.length).length],
      ]) +
      '<div class="wb-grid">' +
      section(
        'Store setup',
        (d.missingPolicies?.length ? '<p>Missing policy pages — ' + e(d.missingPolicies.join(', ')) + '</p>' : '') +
        (d.missingTax?.length ? '<p>Check sales tax coverage for ' + e(d.missingTax.join(', ')) + '.</p>' : '') +
        d.checks
          .map(
            ([l, k, ok]) =>
              '<p class="row spread">' +
              link(k, l) +
              badge(ok ? 'Configured' : 'Check', ok ? 'good' : 'low') +
              '</p>'
          )
          .join('')
      ) +
      section(
        'Work queue',
        d.tasks
          .map(
            ([l, k, n]) =>
              '<p class="row spread">' +
              link(k, l) +
              badge(String(n), n ? 'low' : 'good') +
              '</p>'
          )
          .join('')
      ) +
      '</div>' +
      section(
        'Listing readiness',
        '<p>Live approval is managed separately. Demo checkout skips it.</p>' +
          matrix(
            ['SKU', 'Listing', 'Review'],
            d.options.map((r) => [
              r.sku,
              r.name,
              r.issues.join(', ') || 'Complete',
            ])
          )
      ) +
      fold(
        'Service settings',
        form(
          'setup',
          num('days', 'Target days to dispatch', d.days, 1, 90) +
            num(
              'earliest',
              'Minimum transit days after dispatch',
              d.earliest,
              0,
              90
            ) +
            num(
              'latest',
              'Maximum transit days · use two zeros to hide the arrival estimate',
              d.latest,
              0,
              90
            ) +
            check(
              'policies',
              'I have reviewed the published policies',
              d.policies === 'yes'
            ) +
            (usStore ?
              '<p>Complete these confirmations only after external review. They control live checkout.</p>' +
              txt('Product liability coverage confirmed through', 'insurance', d.insurance, false, 'date') +
              check('taxReview', 'I verified the required tax registrations and destination rates', d.taxReview) +
              check('providers', 'I verified payment approval, stock sources, shipping services and delivery requirements', d.providers)
              : ''),
          'Save settings'
        )
      ) +
      fold(
        'Staff permissions',
        '<p>Invite a limited staff member in Employees, then assign their tools here. Saving ends active sessions.</p>' +
          d.staff
            .map((p) =>
              form(
                'permissions',
                hidden('staff', p.id) +
                  '<strong>' +
                  e(p.email) +
                  '</strong>' +
                  d.modules
                    .map((k) =>
                      check(
                        k,
                        names[k],
                        JSON.parse(p.permissions || '[]').includes(k)
                      )
                    )
                    .join(''),
                'Save permissions',
                'Apply this access and sign out this staff member?'
              )
            )
            .join('')
      ) +
      fold(
        'Background activity',
        matrix(
          ['Service', 'Last check · UTC', 'Result'],
          d.actions.map((a) => [a.id, asDate(a.last), a.detail])
        )
      )
    );
  }
  function studio(d) {
    const records = d.products.map((p) => {
      const v = d.variants.find((x) => x.id === p.id);
      return {
        sku: v?.sku,
        name: p.name,
        category: p.category,
        series: p.series,
        description: p.description,
        feature: p.feature,
        price_cents: v?.price,
      };
    });
    return (
      hero(
        'studio',
        'Manage launches, source records, options and CSV updates. Use Products to add photos or edit listings.'
      ) +
      fold(
        'Import and export',
        csv('Export catalog', records) +
          '<p>Columns in order</p><code>sku,name,category,series,description,feature,price_cents</code><p>Use up to 500 rows. New items are private drafts. Existing main SKUs update in place. Stock is separate.</p>' +
          form(
            'import',
            '<label>Catalog CSV<input type="file" accept=".csv,text/csv" required name="csv"></label>',
            'Import catalog',
            'Update matching listings now and create new drafts?'
          )
      ) +
      d.products
        .map((p) => {
          const id = hidden('product', p.id);
          return fold(
            p.name +
              ' · ' +
              (p.active
                ? 'Listed'
                : p.due
                  ? 'Scheduled ' + asDate(p.due) + ' UTC'
                  : 'Private'),
            '<div class="wb-grid">' +
              form(
                'duplicate',
                id +
                  '<p>Copy as a private draft with new SKUs and no stock.</p>',
                'Duplicate product'
              ) +
              form(
                p.active || p.due ? 'draft' : 'list',
                id + '<p>Manage storefront visibility.</p>',
                p.active || p.due ? 'Keep private' : 'List product',
                'Change visibility now?'
              ) +
              '</div>' +
              form(
                'schedule',
                id + txt('due', 'Publish at · UTC', '', true, 'datetime-local'),
                'Schedule release',
                'Hide until the selected time?'
              ) +
              form(
                'evidence',
                id +
                  txt('source', 'Supplier or photo source', p.source) +
                  txt('rights', 'Image rights record', p.rights) +
                  txt(
                    'safety',
                    'Product evidence or document reference',
                    p.safety,
                    false
                  ),
                'Save product records'
              ) +
              d.variants
                .filter((v) => v.product_id === p.id)
                .map((v) =>
                  fold(
                    v.sku + ' · ' + money(v.price),
                    form(
                      'style',
                      hidden('variant', v.id) +
                        num(
                          'was',
                          'Regular price in cents · 0 removes markdown',
                          v.was || 0
                        ) +
                        txt('colour', 'Colour', v.colour, false) +
                        txt('size', 'Size', v.size, false) +
                        option(
                          'photo',
                          'Photo',
                          [
                            ['', 'Use main photo'],
                            ...d.gallery
                              .filter((r) => r.product_id === p.id)
                              .map((r) => [r.id, r.label]),
                          ],
                          v.photo?.split('/').pop().split('.')[0]
                        ) +
                        txt('barcode', 'Barcode', v.barcode, false) +
                        num('threshold', 'Low stock at', v.threshold ?? 5),
                      'Save option details'
                    )
                  )
                )
                .join('')
          );
        })
        .join('') +
      (!records.length
        ? '<p><a href="/admin?section=products">Create your first listing</a></p>'
        : '')
    );
  }
  function supply(d) {
    const v = list(d.variants),
      qty = num('qty', 'Units', 1, 1);
    const wh = option(
      'warehouse',
      'Destination',
      d.warehouses.map((r) => [r.id, r.name])
    );
    const sku = (k) => d.variants.find((r) => r.id === k)?.sku || k;
    const warehouse = (id) => d.warehouses.find((r) => r.id === id)?.name || id;
    const supplier = (id) => d.suppliers.find((r) => r.id === id)?.name || id;
    return (
      hero(
        'supply',
        'Receive purchase orders, assign lots to warehouses and assemble kits from physical stock.'
      ) +
      metric([
        [
          'Low stock',
          d.variants.filter((r) => r.stock <= (r.threshold ?? 5)).length,
        ],
        [
          'Open purchases',
          d.purchases.filter((r) => r.state === 'Open').length,
        ],
        ['Waiting for stock', d.owed.length],
      ]) +
      fold(
        'Suppliers and warehouses',
        matrix(
          ['Supplier', 'Contact'],
          d.suppliers.map((s) => [s.name, s.contact])
        ) +
          form(
            'supplier',
            txt('name', 'Supplier') + txt('contact', 'Contact'),
            'Add supplier'
          ) +
          form('warehouse', txt('name', 'Warehouse name'), 'Add warehouse')
      ) +
      fold(
        'Create purchase order',
        form(
          'purchase',
          option(
            'supplier',
            'Supplier',
            d.suppliers.map((r) => [r.id, r.name])
          ) +
            wh +
            v +
            qty +
            num('cost', 'Unit cost in cents'),
          'Create purchase'
        )
      ) +
      section(
        'Purchase orders',
        csv('Purchases CSV', d.purchases) +
          table(
            [
              'ID',
              'Supplier',
              'Warehouse',
              'SKU',
              'Units',
              'Cost',
              'Receiving',
            ],
            d.purchases.map((r) => [
              r.id,
              e(supplier(r.supplier)),
              e(warehouse(r.warehouse)),
              e(sku(r.variant)),
              r.qty,
              money(r.cost * r.qty),
              r.state === 'Open'
                ? form(
                    'receive',
                    hidden('id', r.id) + txt('lot', 'Lot or serial'),
                    'Receive',
                    'Confirm the full physical receipt?'
                  )
                : e(r.state),
            ])
          )
      ) +
      fold(
        'Stock by location',
        matrix(
          ['SKU', 'Location', 'Lot or serial', 'Units'],
          d.bins.map((b) => [
            sku(b.variant),
            warehouse(b.warehouse),
            b.lot,
            b.qty,
          ])
        ) +
          matrix(
            ['SKU', 'Unassigned at Main'],
            d.variants.map((x) => [
              x.sku,
              x.stock -
                d.bins
                  .filter((b) => b.variant === x.id)
                  .reduce((n, b) => n + b.qty, 0),
            ])
          ) +
          form(
            'transfer',
            v +
              option('source', 'Source', [
                [0, 'Unassigned at Main'],
                ...d.warehouses.map((r) => [r.id, r.name]),
              ]) +
              wh +
              txt('lot', 'Lot or serial') +
              qty,
            'Transfer stock'
          )
      ) +
      fold(
        'Preorders and backorders',
        '<p>Set the number of additional units you can offer for this SKU. Each receipt fills waiting orders first. Any remaining units move from the incoming offer to available stock.</p>' +
        matrix(
          ['Order', 'SKU', 'Awaiting'],
          d.owed.map((r) => [r.oid, sku(r.variant), r.qty])
        ) +
          matrix(
            ['SKU', 'Kind', 'Due', 'Available ahead'],
            d.variants
              .filter((r) => r.kind)
              .map((r) => [r.sku, r.kind, r.due, r.units])
          ) +
          form(
            'incoming',
            v +
              select('kind', 'Type', ['Preorder', 'Backorder']) +
              txt('due', 'Expected date', '', true, 'date') +
              num('units', 'Additional units to offer · 0 closes'),
            'Set incoming stock'
          )
      ) +
      fold(
        'Kits and bundles',
        matrix(
          ['Kit', 'Component', 'Units per kit'],
          d.kits.map((r) => [sku(r.parent), sku(r.part), r.qty])
        ) +
          form(
            'component',
            list(d.variants, 'variant', 'Kit SKU') +
              list(d.variants, 'part', 'Component') +
              qty,
            'Set component'
          ) +
          form(
            'assemble',
            list(d.variants, 'variant', 'Kit SKU') + qty,
            'Build kits',
            'Deduct component stock and increase kit stock?'
          )
      ) +
      fold(
        'Lot history',
        csv('Lot allocation CSV', d.picks) +
          matrix(
            ['Order', 'SKU', 'Warehouse', 'Lot', 'Qty'],
            d.picks.map((r) => [
              r.oid,
              sku(r.variant),
              warehouse(r.warehouse),
              r.lot,
              r.qty,
            ])
          )
      )
    );
  }

  function pager(section, d) {
    const link = (label, page) =>
      '<a class="secondary" href="/admin?section=' +
      section +
      '&amp;page=' +
      page +
      (d.queue ? '&amp;queue=' + e(d.queue) : '') +
      '">' +
      label +
      '</a>';
    return d.pages > 1
      ? '<nav class="row" aria-label="Result pages">' +
          (d.page > 1 ? link('Previous', d.page - 1) : '') +
          '<span>Page ' +
          d.page +
          ' of ' +
          d.pages +
          '</span>' +
          (d.page < d.pages ? link('Next', d.page + 1) : '') +
          '</nav>'
      : '';
  }
  function dispatch(d) {
    return (
      hero(
        'dispatch',
        'Check quantities, print a packing slip and record each parcel. Use Shipments for single parcel updates.'
      ) +
      d.pending
        .map((attempt) =>
          fold(
            'Unconfirmed ' + attempt.kind + ' label · ' + attempt.oid,
            '<p>Administrator review required. Check the carrier dashboard for rate ' +
              e(attempt.rate) +
              '. If a label exists, use that label and record the tracking number when dispatching.</p>' +
              form(
                'reconcile_label',
                hidden('id', attempt.oid) +
                  hidden('rate', attempt.rate) +
                  select('outcome', 'Verified carrier outcome', [
                    'Not purchased',
                    'Purchased externally',
                  ]) +
                  txt('reference', 'Provider evidence reference'),
                'Record carrier review',
                'Confirm you have checked the carrier dashboard and resolved this attempt?'
              )
          )
        )
        .join('') +
      fold(
        'Prepare multiple orders',
        form(
          'bulk',
          memo('orders', 'Order numbers separated by spaces'),
          'Prepare selected orders',
          'Mark all eligible orders prepared?'
        )
      ) +
      pager('dispatch', d) +
      d.orders
        .map((o) => {
          const id = hidden('id', o.id);
          const packs = d.packages.filter((p) => p.oid === o.id);
          const outgoing =
            ['processing', 'prepared', 'packing'].includes(o.state) &&
            o.method === 'parcel';
          const returning = o.state === 'delivered';
          const remaining = (l) =>
            l.qty -
            packs.reduce(
              (n, p) => n + (JSON.parse(p.lines)[l.variant] || 0),
              0
            );
          return fold(
            o.id + ' · ' + o.state + ' · ' + (o.due || ''),
            '<div class="wb-slip"><h2>Packing slip · ' +
              e(o.id) +
              '</h2><p>' +
              e(o.name) +
              '<br>' +
              e(o.address) +
              ' ' +
              e(o.postcode) +
              '</p>' +
              matrix(
                ['SKU', 'Item', 'Qty', 'Pick from', 'Barcode'],
                o.items.map((l) => [
                  l.sku,
                  l.name,
                  l.qty,
                  d.picks
                    .filter((p) => p.oid === o.id && p.variant === l.variant)
                    .map(
                      (p) =>
                        'Site ' +
                        p.warehouse +
                        ' / ' +
                        (p.lot || 'Main') +
                        ' × ' +
                        p.qty
                    )
                    .join(', '),
                  d.codes.find((c) => c.variant === l.variant)?.barcode,
                ])
              ) +
              '<button class="secondary" type="button" data-print>Print packing slip</button></div>' +
              (outgoing
                ? '<div class="pick-check"><h3>Check remaining items</h3><p>Scan a barcode or type the SKU and press Enter for each unit. Counts reset on reload.</p>' +
                  o.items
                    .filter((l) => remaining(l))
                    .map(
                      (l) =>
                        '<p data-sku="' +
                        e(l.sku) +
                        '" data-barcode="' +
                        e(
                          d.codes.find((c) => c.variant === l.variant)
                            ?.barcode || ''
                        ) +
                        '">' +
                        e(l.sku) +
                        ' <progress value="0" max="' +
                        remaining(l) +
                        '"></progress> <strong>0 / ' +
                        remaining(l) +
                        '</strong></p>'
                    )
                    .join('') +
                  '<label>Scan SKU or barcode<input autocomplete="off" data-scan></label><output role="status"></output></div>'
                : '') +
              (outgoing || o.state === 'assigned'
                ? form(
                    'delay',
                    id +
                      txt('due', 'Revised dispatch date', o.due, true, 'date') +
                      txt('reason', 'Reason for delay'),
                    'Notify customer',
                    'Queue the revised date for this customer?'
                  )
                : '') +
              (outgoing || returning
                ? fold(
                    'Carrier rates and labels',
                    '<p>' +
                      e(
                        d.carrier ||
                          'Connect a shipping provider to quote packages.'
                      ) +
                      '</p>' +
                      form(
                        'rates',
                        id +
                          hidden('kind', returning ? 'return' : 'outbound') +
                          num('weight', 'Weight in oz', 8, 1) +
                          num('length', 'Length in inches', 10, 1) +
                          num('width', 'Width in inches', 6, 1) +
                          num('height', 'Height in inches', 4, 1),
                        'Request rates',
                        'Request rates with the order address?'
                      ) +
                      d.quotes
                        .filter((q) => q.oid === o.id)
                        .map((q) =>
                          form(
                            'label',
                            id +
                              hidden('rate', q.id) +
                              '<span>' +
                              e(q.rate) +
                              ' · ' +
                              money(q.price) +
                              '</span>',
                            returning
                              ? 'Create return label'
                              : 'Create shipping label',
                            'Confirm label creation at the displayed price?'
                          )
                        )
                        .join('')
                  )
                : '') +
              d.labels
                .filter((l) => l.oid === o.id)
                .map(
                  (l) =>
                    '<p>' +
                    e(l.carrier) +
                    ' · ' +
                    e(l.tracking) +
                    ' ' +
                    (l.url
                      ? '<a rel="noopener noreferrer" target="_blank" href="' +
                        e(l.url) +
                        '">Open ' +
                        e(l.kind) +
                        ' label</a>'
                      : 'Test label') +
                    '</p>' +
                    form(
                      'track',
                      id + hidden('label', l.id),
                      'Refresh carrier status'
                    )
                )
                .join('') +
              (outgoing
                ? form(
                    'package',
                    id +
                      o.items
                        .map((l, i) =>
                          num(
                            'qty' + i,
                            l.name + ' · ' + remaining(l) + ' remaining',
                            remaining(l),
                            0,
                            remaining(l)
                          )
                        )
                        .join('') +
                      txt('carrier', 'Carrier') +
                      txt('tracking', 'Tracking number'),
                    'Dispatch this parcel',
                    'Confirm contents and notify the customer?'
                  )
                : '') +
              packs
                .map(
                  (p) =>
                    '<p>' +
                    e(p.carrier) +
                    ' · ' +
                    e(p.tracking) +
                    ' · ' +
                    e(p.state) +
                    '</p>' +
                    (p.state === 'Delivered'
                      ? ''
                      : form(
                          'received',
                          id + hidden('package', p.id),
                          'Mark parcel delivered'
                        ))
                )
                .join('')
          );
        })
        .join('') +
      (!d.orders.length ? '<p>No paid store shipments yet.</p>' : '')
    );
  }
  function care(d) {
    return (
      hero(
        'care',
        'Assign cases, record approvals and send replies. Internal notes stay private.'
      ) +
      metric([
        ['Cases', d.total],
        ['Urgent', d.urgent],
        ['Unassigned', d.unassigned],
      ]) +
      '<nav class="row" aria-label="Filter cases">' +
      ['all', 'open', 'closed']
        .map(
          (q) =>
            '<a class="secondary" ' +
            (q === d.queue ? 'aria-current="page" ' : '') +
            'href="/admin?section=care&amp;queue=' +
            q +
            '">' +
            q[0].toUpperCase() +
            q.slice(1) +
            ' cases</a>'
        )
        .join('') +
      '</nav>' +
      pager('care', d) +
      (d.tickets.length ? '' : '<p>No cases in this view.</p>') +
      d.tickets
        .map((c) => {
          const ref = hidden('ticket', c.id);
          return fold(
            c.reference + ' · ' + c.kind + ' · ' + c.priority + ' · ' + c.state,
            '<p><strong>' +
              e(c.email) +
              '</strong> ' +
              e(c.oid) +
              '</p><p>' +
              e(c.summary) +
              '</p>' +
              d.messages
                .filter((m) => m.ticket === c.id)
                .reverse()
                .map(
                  (m) =>
                    '<p><strong>' +
                    e(m.internal ? 'Staff note' : m.author) +
                    '</strong> · ' +
                    e(m.created) +
                    '<br>' +
                    e(m.body) +
                    '</p>'
                )
                .join('') +
              form(
                'assign',
                ref +
                  option(
                    'assignee',
                    'Assigned to',
                    d.agents.map((r) => [r.id, r.email]),
                    c.assignee
                  ) +
                  option(
                    'priority',
                    'Priority',
                    [
                      ['Normal', 'Normal'],
                      ['Urgent', 'Urgent'],
                    ],
                    c.priority
                  ),
                'Assign case'
              ) +
              form(
                'reply',
                ref + memo('body', 'Message to customer'),
                'Send reply',
                'Queue this reply for the customer?'
              ) +
              fold(
                'Private note',
                form('note', ref + memo('body', 'Note'), 'Add note')
              ) +
              fold(
                'Decision',
                form(
                  'decide',
                  ref +
                    select('state', 'Status', [
                      'In review',
                      'Approved',
                      'Declined',
                      'Received',
                      'Closed',
                    ]) +
                    memo('body', 'Explanation for the customer'),
                  'Save and notify',
                  'Queue the decision for the customer?'
                )
              ) +
              (c.oid && c.state === 'Approved'
                ? form(
                    'replacement',
                    ref +
                      list(d.variants) +
                      num('qty', 'Quantity', 1, 1, 20) +
                      txt('carrier', 'Carrier') +
                      txt('tracking', 'Tracking number'),
                    'Send replacement',
                    'Deduct stock and record the replacement as dispatched?'
                  )
                : '')
          );
        })
        .join('')
    );
  }
  function growth(d) {
    return (
      hero(
        'growth',
        'Sales offers, verified buyer reviews and anonymous event totals for the last 30 days.'
      ) +
      metric(
        ['product', 'add', 'review', 'checkout', 'paid'].map((key, i) => [
          [
            'Product views',
            'Cart additions',
            'Order reviews',
            'Orders',
            'Paid',
          ][i],
          d.funnel.find((r) => r.event === key)?.total || 0,
        ])
      ) +
      fold(
        'Shipping and multi-buy offers',
        form(
          'deal',
          txt('code', 'Discount code') +
            option('kind', 'Offer', [
              ['Shipping', 'Free store shipping'],
              ['Pairs', 'Buy one, get one free'],
            ]) +
            list(d.variants, 'variant', 'Eligible option for pairs') +
            num('minimum', 'Minimum goods total in cents') +
            num('days', 'Days active', 7, 1, 365),
          'Save promotion'
        ) +
          table(
            ['Code', 'Type', 'Ends · UTC', ''],
            d.deals.map((r) => [
              e(r.code),
              e(r.kind),
              asDate(r.ends),
              form('end', hidden('code', r.code), 'End offer'),
            ])
          )
      ) +
      fold(
        'Send a targeted campaign',
        form(
          'campaign',
          option('segment', 'Confirmed subscribers', [
            ['all', 'Everyone'],
            ['new', 'No paid orders'],
            ['buyers', 'At least one order'],
            ['returning', 'Repeat customers'],
          ]) +
            txt('subject', 'Subject') +
            memo('body', 'Message'),
          'Queue campaign',
          'Queue this campaign for every confirmed subscriber in the selected group?'
        )
      ) +
      fold(
        'Customer retention and credits',
        matrix(
          ['Account', 'Paid orders', 'Paid total', 'Available credits'],
          d.customers.map((r) => [
            r.id,
            r.orders,
            money(r.value),
            money(d.credit.find((c) => c.customer === r.id)?.balance || 0),
          ])
        ) +
          (merchant.role === 'admin'
            ? form(
                'gift',
                txt('email', 'Gift recipient email', '', true, 'email') +
                  num('amount', 'Gift in cents', 100, 1),
                'Email promotional voucher',
                'Issue and queue this one-time promotional voucher?'
              ) +
              form(
                'credit',
                option(
                  'customer',
                  'Customer account',
                  d.customers.map((r) => [r.id, 'Account ' + r.id])
                ) +
                  num('amount', 'Credit in cents', 100, 1) +
                  txt('reason', 'Reason'),
                'Issue promotional credit',
                'Issue this account credit?'
              )
            : '')
      ) +
      fold(
        'Email suppression',
        form(
          'suppress',
          txt('email', 'Email address', '', true, 'email') +
            txt('reason', 'Reason'),
          'Suppress address',
          'Stop mail to this address?'
        ) +
          matrix(
            ['Address', 'Reason'],
            d.suppressed.map((r) => [r.email, r.reason])
          )
      ) +
      section(
        'Buyer reviews',
        d.reviews
          .map((r) =>
            form(
              'moderate',
              hidden('customer', r.customer) +
                hidden('product', r.product) +
                '<p><strong>' +
                e(r.name) +
                ' · ' +
                r.score +
                ' / 5 · ' +
                e(r.status) +
                '</strong><br>' +
                e(r.body) +
                '</p>' +
                select('status', 'Visibility', ['Hidden', 'Published']),
              'Save review decision'
            )
          )
          .join('') || '<p>No reviews submitted yet.</p>'
      )
    );
  }
  function books(d) {
    const cash = (x) => (x == null ? 'Cost missing' : money(x));
    return (
      hero(
        'books',
        d.start +
          ' – ' +
          d.end +
          ' · Enter actual costs and deposits from your records. These entries never move money.'
      ) +
      '<form class="row" action="/admin" method="get">' +
      hidden('section', 'books') +
      hidden('period', 'custom') +
      txt('start', 'Start', d.start, true, 'date') +
      txt('end', 'End', d.end, true, 'date') +
      '<button class="secondary">Apply dates</button></form>' +
      metric([
        ['Net revenue', cash(d.revenue)],
        ['Est. gross profit', cash(d.gross)],
        ['Expenses', cash(d.total)],
        ['Settlement fees', cash(d.fees)],
        ['Est. operating profit', cash(d.result)],
      ]) +
      '<p class="row">' +
      csv('Journal CSV', d.journal) +
      csv('Sales and credit documents', d.documents) +
      csv('Expenses', d.expenses) +
      csv('Settlement records', d.payouts) +
      '</p>' +
      fold(
        'Record an expense',
        form(
          'expense',
          txt('category', 'Expense category') +
            num('amount', 'Amount in cents', 1, 1) +
            txt('note', 'Receipt reference'),
          'Record expense'
        )
      ) +
      fold(
        'Record a settlement',
        form(
          'settle',
          txt('reference', 'Unique deposit reference') +
            txt('date', 'Deposit date', '', true, 'date') +
            num('paid', 'Net deposit in cents') +
            num('fees', 'Fees in cents'),
          'Record deposit'
        )
      ) +
      section(
        'Expenses',
        matrix(
          ['Category', 'Reference', 'Amount', 'Recorded · UTC'],
          d.expenses.map((r) => [r.category, r.note, cash(r.amount), r.created])
        )
      ) +
      section(
        'Deposits',
        matrix(
          ['Date', 'Reference', 'Net deposit', 'Fees'],
          d.payouts.map((r) => [
            r.date,
            r.reference,
            cash(r.paid),
            cash(r.fees),
          ])
        )
      )
    );
  }
  return {
    names,
    pages: { readiness, studio, supply, dispatch, care, growth, books },
  };
})();
