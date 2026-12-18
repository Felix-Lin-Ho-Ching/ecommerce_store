const operations = (() => {
  const tabs = new Map([['mail', 'Email']]);
  tabs.set('team', 'Employees');
  tabs.set('parcels', 'Shipments');
  if (usStore) tabs.set('market', 'US market');
  tabs.set('tax', 'Tax & invoices');
  tabs.set('payments', 'Payments');
  tabs.set('finance', 'Financials');
  tabs.set('marketing', 'Marketing');
  for(const [k,label] of Object.entries(workbench.names)) tabs.set(k,label);
  const pages = {
    ...workbench.pages,
    market,
    marketing,
    finance,
    payments,
    tax,
    parcels,
    team,
    mail,
  };
  const value = (name, v) =>
    `<input type="hidden" name="${name}" value="${escape(v)}">`;
  const text = (label, name, v = '', type = 'text', extra = '') =>
    input(label, name, type, `value="${escape(v)}" ${extra}`);
  const area = (label, name, v = '') =>
    `<label>${label}<textarea required name="${name}" rows="4">${escape(v)}</textarea></label>`;
  const select = (label, name, items, v) =>
    `<label>${label}<select name="${name}" required>${items.map(([id, title]) => `<option value="${escape(id)}"${v === id ? ' selected' : ''}>${escape(title)}</option>`).join('')}</select></label>`;
  const editor = (action, fields, label, confirm = '') =>
    `<form class="panel-form" data-operation="${action}" method="post" data-confirm="${escape(confirm)}">${fields}<button class="button">${label}</button><output class="error" role="status"></output></form>`;
  const card = (title, html) =>
    `<section class="ops-card"><h2>${escape(title)}</h2>${html}</section>`;
  const fold = (title, html) =>
    `<details class="ops-fold"><summary>${escape(title)}</summary>${html}</details>`;
  function team({ staff, tasks, activity, self }) {
    const fields = (p = {}) =>
      (p.primary
        ? value('role', 'admin') + '<p>Primary administrator</p>'
        : select(
            'Role',
            'role',
            [
              ['driver', 'Driver'],
              ['staff', 'Limited staff'],
              ['admin', 'Administrator'],
            ],
            p.role
          )) +
      text('Department', 'department', p.department) +
      area('Responsibilities', 'responsibility', p.responsibility);
    return (
      heading(
        'Employees',
        'Drivers see their assigned work. Administrators have full store access.'
      ) +
      fold(
        'Invite employee',
        editor(
          'invite',
          text('Work email', 'email', '', 'email') + fields(),
          'Invite employee'
        )
      ) +
      fold(
        'Assign work',
        editor(
          'assign',
          select(
            'Employee',
            'id',
            staff.filter((p) => p.ready && p.active).map((p) => [p.id, p.email])
          ) + area('Task', 'description'),
          'Assign task'
        )
      ) +
      table(
        [
          'Employee',
          'Access',
          'Department',
          'Tasks done',
          'Deliveries',
          'Manage',
        ],
        staff.map((p) => {
          const id = value('id', p.id);
          return [
            escape(p.email),
            badge(!p.active ? 'Disabled' : p.ready ? p.role : 'Invited'),
            escape(p.department),
            p.completed + ' / ' + p.assigned,
            p.deliveries,
            fold(
              'Manage',
              editor(
                'edit',
                id + fields(p),
                'Update employee',
                'Save changes to this employee?'
              ) +
                (!p.ready && p.active
                  ? editor('resend', id, 'Resend invitation')
                  : '') +
                (p.id !== self && (!p.primary || !p.active)
                  ? editor(
                      p.active ? 'disable' : 'enable',
                      id,
                      p.active ? 'Deactivate' : 'Activate',
                      'Change employee access?'
                    )
                  : '')
            ),
          ];
        })
      ) +
      card(
        'Assignments',
        table(
          ['Owner', 'Work', 'Completed · UTC'],
          tasks.map((t) => [
            escape(t.email),
            escape(t.description),
            escape(t.completed || 'Open'),
          ])
        )
      ) +
      card(
        'Staff activity',
        table(
          ['Time · UTC', 'Staff', 'Activity', 'Reference'],
          activity.map((a) =>
            [a.created, a.actor, a.action, a.target].map(escape)
          )
        )
      )
    );
  }
  function parcels({ orders, events, actions }) {
    return (
      heading(
        'Manual shipments',
        'Paid parcels only. Cancel after carrier recall is confirmed. Refunds are handled in Orders.'
      ) +
      table(
        ['Order', 'Status', 'Carrier reference', 'Actions'],
        orders.map((o) => [
          escape(o.id),
          badge(o.state),
          escape(o.carrier),
          Object.entries(actions)
            .filter(([, states]) => states.includes(o.state))
            .map(([action]) => {
              const label = {
                dispatch: 'Dispatch',
                deliver: 'Confirm delivery',
                cancel: 'Cancel shipment',
                correct: 'Correct tracking',
                exception: 'Report exception',
                resume: 'Resume delivery',
              }[action];
              return fold(
                label,
                editor(
                  action,
                  value('id', o.id) +
                    (['dispatch', 'correct'].includes(action)
                      ? text('Carrier', 'carrier') +
                        text('Tracking number', 'tracking')
                      : '') +
                    (!['dispatch', 'deliver'].includes(action)
                      ? text('Reason or confirmation', 'note')
                      : ''),
                  label,
                  'Confirm ' + label.toLowerCase() + '?'
                )
              );
            })
            .join(''),
        ])
      ) +
      card(
        'Shipment history',
        table(
          ['UTC', 'Order', 'Update', 'Carrier', 'Tracking', 'Notes', 'Staff'],
          events.map((e) =>
            [
              e.created,
              e.order_id,
              e.event,
              e.carrier,
              e.tracking,
              e.note,
              e.actor,
            ].map(escape)
          )
        )
      )
    );
  }
  const optional = (label, name, current, attrs = '') =>
    `<label>${label}<input name="${name}" value="${escape(current)}" ${attrs}></label>`;
  const stateList = () => config.states.map((s) => [s, s]);
  const limits = (r) =>
    optional('First ZIP (optional)', 'low', r.low, 'pattern="[0-9]{5}"') +
    optional('Last ZIP (optional)', 'high', r.high, 'pattern="[0-9]{5}"');
  const remove = (r) =>
    editor('remove', value('id', r.id), 'Remove', 'Remove for future orders?');
  const toggle = (key, label, flag) =>
    '<label class="ops-check"><input type="checkbox" name="' + key + '"' +
    (flag ? ' checked' : '') + '> ' + label + '</label>';
  function saleReviews(reviews) {
    const entry = (r) => {
      const routes = [
        ['hold', 'Hold for review'],
        ['special', 'Blocked · special handling, permit, ID or adult signature required'],
        ['store', 'Standard goods · store stock only'],
        ['amazon', 'Standard goods · approved Amazon inventory only'],
        ['either', 'Standard goods · both approved sources'],
      ];
      const route = r.route === 'unreviewed' ? 'hold' : r.route;
      const label = r.sku + ' · ' + r.name + ' · ' + r.label + ' · ' +
        (r.route === 'unreviewed' ? 'Unreviewed' : routes.find(([v]) => v === route)[1]);
      return fold(label, editor(
        'review',
        value('variant', r.id) + value('identity', r.identity) + value('revision', r.revision) +
        select('Fulfillment decision', 'route', routes, route) +
        text('Default minimum age (0 for none)', 'age', r.age || 0, 'number', 'min="0" max="99"') +
        toggle('restricted', 'Restricted product', r.restricted) +
        toggle('hazmat', 'Hazardous materials · ground only', r.hazmat) +
        toggle('adult', 'Adult signature required · 21+', r.adult) +
        toggle('prop65', 'California Proposition 65 warning required', r.prop65) +
        '<label>Additional state age minimums (one per line, e.g. MA 21)<textarea rows="2" name="stateAges">' +
        escape(Object.entries(r.stateAges || {}).map(pair => pair.join(' ')).join('\n')) + '</textarea></label>' +
        optional('Blocked states (comma separated)', 'denyStates', (r.states || []).join(', ')) +
        optional('Blocked ZIP codes (comma separated)', 'denyZips', (r.zips || []).join(', ')) +
        '<label>Blocked cities (one per line, e.g. MA Boston)<textarea rows="3" name="denyCities">' +
        escape((r.cities || []).map(pair => pair.join(' ')).join('\n')) + '</textarea></label>' +
        '<label>Approved product warning, including applicable California warnings<textarea rows="4" maxlength="1500" name="warning">' +
        escape(r.warning || '') + '</textarea></label>',
        'Save product review', 'Saving puts existing unshipped orders for this item on hold. Continue?'
      ));
    };
    return card('Product restrictions',
      '<p>Only reviewed standard goods can be sold outside the demo. Restricted, hazardous and adult-signature products are blocked outside simulation. Service flags let you test shipping rules in the demo. Check processor approval separately.</p>' +
      '<p>City exclusions block associated postal names and ZIPs. Use a broader block if boundaries are uncertain. The age checkbox records a customer statement only. Warnings appear for all shoppers.</p>' +
      (reviews.map(entry).join('') || '<p>Add a listing to review its variants.</p>'));
  }
  function market({ profile: p, zones, timezones, demo, reviews = [] }) {
    const zone = (z = {}) =>
      editor(
        'zone',
        value('id', z.id || '') +
          text('Zone name', 'name', z.name) +
          select(
            'Delivery method',
            'method',
            [
              ['parcel', 'Parcel'],
              ['local', 'Local delivery'],
              ['mcf', 'Amazon Standard'],
            ],
            z.method
          ) +
          text('States (comma separated or ALL)', 'states', z.states) +
          limits(z) +
          toggle('ground', 'Ground parcel service', z.ground) +
          toggle('adult', 'Adult signature service', z.adult) +
          text(
            'Delivery fee (USD)',
            'fee',
            z.fee == null ? '0.00' : (z.fee / 100).toFixed(2),
            'number',
            'step="0.01" min="0"'
          ) +
          optional(
            'Free from (USD, optional)',
            'threshold',
            z.threshold == null ? '' : (z.threshold / 100).toFixed(2),
            'type="number" step="0.01" min="0"'
          ),
        z.id ? 'Update zone' : 'Create zone'
      );
    return (
      heading('US market', 'United States · USD · One currency per database') +
      (demo
        ? '<p>Demo data only. Replace sample settings before launch.</p>'
        : '') +
      card(
        'Business details',
        '<p>These details appear on invoices and credit notes. The time zone sets financial reporting dates.</p>' +
          editor(
            'business',
            text('Legal business name', 'company', p.company) +
              text('Business email', 'email', p.email, 'email') +
              optional('Business phone', 'phone', p.phone || '', 'type="tel"') +
              toggle('showContact', 'Publish company, address, email and phone in the footer', p.showContact) +
              text('Street address', 'street', p.street) +
              text('City', 'suburb', p.suburb) +
              select(
                'State',
                'state',
                [['', 'Select state'], ...stateList()],
                p.state
              ) +
              text('ZIP code', 'postcode', p.postcode) +
              select(
                'Store time zone',
                'timezone',
                timezones.map((t) => [t, t]),
                p.timezone
              ),
            'Save business details'
          )
      ) +
      saleReviews(reviews) +
      card(
        'Domestic shipping',
        '<p>Only covered destinations can check out. ZIP ranges override statewide rates. Free delivery uses the subtotal before discounts. Amazon quotes its own fee and ignores both price fields.</p>' +
          '<p>Set destination rates in <a href="/admin?section=tax">Tax &amp; invoices</a>. Manage approved items in <a href="/admin?section=mcf">Amazon MCF</a>.</p>' +
          fold('Add shipping zone', zone()) +
          zones
            .map((z) =>
              fold(
                z.name +
                  ' · ' +
                  z.method +
                  ' · ' +
                  (z.method === 'mcf' ? 'Amazon quote' : money(z.fee)),
                zone(z) + remove(z)
              )
            )
            .join('')
      )
    );
  }
  function salesTax(rules) {
    const rule = (r = {}) =>
      editor(
        'add',
        value('id', r.id || '') +
          text('Jurisdiction', 'name', r.name) +
          select(
            'State',
            'state',
            [['', 'Select state'], ...stateList()],
            r.state
          ) +
          limits(r) +
          text(
            'Combined sales tax (%)',
            'rate',
            r.ppm == null ? '' : r.ppm / 10000,
            'number',
            'min="0" max="100" step="0.0001"'
          ) +
          select(
            'Delivery',
            'delivery',
            [
              [0, 'Exempt'],
              [1, 'Taxable'],
            ],
            r.delivery
          ),
        r.id ? 'Update rule' : 'Save rule'
      );
    return (
      heading('Tax & invoices', 'US sales tax · USD · Added after discounts') +
      '<p>Set a reviewed rate for each destination, including zero where applicable. ZIP ranges override state defaults. ZIP codes can cross tax boundaries. This tool does not determine tax obligations or file returns.</p>' +
      '<p>Unmatched destinations ' +
      (config.demo
        ? 'use zero only in this demo.'
        : 'are blocked at checkout.') +
      '</p>' +
      fold('Add jurisdiction', rule()) +
      rules
        .map((r) =>
          fold(
            r.state +
              ' · ' +
              r.name +
              (r.low ? ' · ' + r.low + '–' + r.high : '') +
              ' · ' +
              r.ppm / 10000 +
              '%',
            rule(r) + remove(r)
          )
        )
        .join('')
    );
  }
  function tax({ rules, totals, documents, timezone, byState = [] }) {
    return (
      (usStore
        ? salesTax(rules)
        : heading(
            'Tax & invoices',
            'Rates apply to new Australian orders only. Unmatched postcodes have no configured tax.'
          ) +
          fold(
            'Add jurisdiction',
            editor(
              'add',
              text('Jurisdiction', 'name') +
                text('First postcode', 'low') +
                text('Last postcode', 'high') +
                text(
                  'Rate in basis points (100 = 1%)',
                  'bps',
                  '',
                  'number',
                  'min="0" max="10000"'
                ) +
                select('Prices', 'mode', [
                  ['inclusive', 'Inclusive'],
                  ['exclusive', 'Exclusive'],
                ]) +
                select('Delivery', 'delivery', [
                  [0, 'Exempt'],
                  [1, 'Taxable'],
                ]),
              'Save rule'
            )
          ) +
          table(
            [
              'Jurisdiction',
              'Postcodes',
              'Rate',
              'Prices',
              'Delivery',
              'Action',
            ],
            rules.map((r) => [
              escape(r.name),
              r.low + ' – ' + r.high,
              r.bps / 100 + '%',
              r.mode,
              r.delivery ? 'Taxable' : 'Exempt',
              editor(
                'remove',
                value('id', r.id),
                'Remove',
                'Remove for future orders?'
              ),
            ])
          )) +
      (usStore ? card(
        'Sales by destination state',
        '<p>Store invoices and credits by calendar year in ' + escape(timezone) +
        '. Figures include delivery. Review other sales channels and business locations separately when checking nexus.</p>' +
        table(['Year', 'State', 'Invoices', 'Sales before tax', 'Credits before tax', 'Net tax'],
          byState.map(r => [r.year, escape(r.state), r.invoices, money(r.sales), money(r.credits), money(r.tax)]))
      ) : '') +
      card(
        'Tax after credits',
        table(
          ['Month · ' + timezone, 'Jurisdiction', 'Rate', 'Total incl. tax', 'Tax'],
          totals.map((t) => [
            t.month,
            escape(t.name),
            Number(((t.bps || 0) / 100).toFixed(4)) + '%',
            money(t.gross),
            money(t.tax),
          ])
        )
      ) +
      card(
        'Documents',
        table(
          ['Issued · ' + timezone, 'Order', 'Amount', 'Tax', 'Download'],
          documents.map((d) => [
            d.created,
            escape(d.order_id),
            money(d.amount),
            money(d.tax),
            `<a download href="/api/invoices/${d.id}.pdf">${d.kind}-${d.id} PDF</a>`,
          ])
        )
      )
    );
  }
  function payments({ mode, orders, refunds, exceptions, disputes = [] }) {
    return (
      heading(
        'Payments',
        mode +
          ' · Check captured and refunded amounts against the provider. Net charge excludes subsequent refunds and does not confirm a payout.'
      ) +
      table(
        [
          'Order',
          'Payment',
          'Due',
          'Intent',
          'Check',
          'Captured',
          'Refunded',
          'Fee',
          'Net charge',
          'Action',
        ],
        orders.map((o) => [
          escape(o.id),
          badge(exceptions.some((e) => e.order_id === o.id) ? 'Refund failed' : o.held ? 'Payment hold' : o.payment),
          money(o.total),
          escape(o.intent),
          escape(
            o.status ||
              (!o.session && !o.intent && mode !== 'mock'
                ? 'Review session'
                : 'Unchecked')
          ),
          ...[o.captured, o.refunded, o.fee, o.net].map((n) =>
            n == null ? '—' : money(n)
          ),
          o.intent ? editor('check', value('id', o.id), 'Reconcile') +
            (mode.startsWith('authorize') ? fold('Recover request',editor('session',value('id',o.id) +
              text('Gateway transaction ID','session'), 'Check transaction')) : '') :
            o.payment === 'pending' && mode !== 'mock' ?
              editor('session', value('id', o.id) + text(mode.startsWith('authorize') ? 'Gateway transaction ID' : 'Stripe session ID', 'session', mode.startsWith('authorize') ? '' : o.session || ''), 'Check session') : '',
        ])
      ) +
      card('Chargebacks',
        '<p>Record the provider reference and deadline. An open or lost case holds fulfillment. Submit evidence through your provider. Keep card and customer details out of notes.</p>' +
        fold('Record a dispute or decision', editor('dispute',
          text('Order ID','id') + text('Case reference','reference') + text('Response deadline','due','','date') +
          select('Provider decision','status',[['dispute','Open'],['approved','Won'],['lost','Lost']]) +
          area('Evidence reference or decision notes','notes'), 'Record decision')) +
        table(['Order','Case','Due','Status','Notes'], disputes.map(d => [
          escape(d.oid),escape(d.reference.slice(5)),escape(d.due),badge(d.status),escape(d.notes)]))) +
      card(
        'Refund exceptions',
        exceptions.length ? table(
          ['Order', 'Reference', 'Still owed', 'Opened', 'External remedy'],
          exceptions.map((e) => [
            escape(e.order_id), escape(e.provider_id), money(e.amount), escape(e.opened),
            editor('resolve', value('id', e.order_id) + value('reference', e.provider_id) +
              area('Verified repayment reference and customer resolution', 'resolution'),
              'Record completed remedy'),
          ])
        ) : '<p>No outstanding refund failures.</p>'
      ) +
      card(
        'Refund attempts',
        table(
          ['Order', 'Reference', 'Amount', 'Status'],
          refunds.map((r) => [
            escape(r.order_id),
            escape(r.provider_id),
            money(r.amount),
            badge(r.status),
          ])
        )
      )
    );
  }
  function finance({
    start,
    end,
    period,
    totals,
    sales,
    inventory,
    reconciliation,
  }) {
    const amount = (n) => (n == null ? 'Unknown' : money(n));
    const search = new URLSearchParams({ start, end, period });
    return (
      heading(
        'Financials',
        start +
          ' to ' +
          end +
          ' · ' +
          (usStore ? config.timezone : 'UTC') +
          ' · ' +
          currencyCode +
          ' · Invoice and credit dates',
        `<a class="secondary" download="finance.csv" href="/api/finance.csv?${escape(search)}">Export CSV</a>`
      ) +
      '<form class="panel-form ops-filter" action="/admin">' +
      value('section', 'finance') +
      select(
        'Period',
        'period',
        [
          ['daily', 'Today'],
          ['weekly', 'Week to date'],
          ['monthly', 'Month to date'],
          ['custom', 'Custom dates'],
        ],
        period
      ) +
      text('Custom start', 'start', start, 'date') +
      text('Custom end', 'end', end, 'date') +
      '<button class="button">Run report</button></form>' +
      '<div class="kpis">' +
      Object.entries(totals)
        .map(
          ([k, v]) =>
            `<div class="kpi">${escape(k)}<strong>${amount(v)}</strong></div>`
        )
        .join('') +
      '</div><p>Profit excludes carrier, processing and overhead expenses. Missing cost snapshots make profit unknown. Pre-invoice sales remain in Reports.</p>' +
      card(
        'Units sold before returns',
        table(
          ['Product', 'SKU', 'Units', 'List value'],
          sales.map((i) => [
            escape(i.name),
            escape(i.sku),
            i.qty,
            money(i.gross),
          ])
        )
      ) +
      card(
        'Current inventory · costs apply to future sales',
        table(
          ['Product', 'SKU', 'In stock', 'Unit cost', 'Stock value', 'Action'],
          inventory.map((i) => [
            escape(i.name),
            escape(i.sku),
            i.stock,
            amount(i.cents),
            amount(i.valuation),
            fold(
              'Edit cost',
              editor(
                'cost',
                value('variant', i.id) +
                  text(
                    'Cost in cents',
                    'cents',
                    i.cents ?? '',
                    'number',
                    'min="0"'
                  ),
                'Save cost'
              )
            ),
          ])
        )
      ) +
      card(
        'Provider checks · charge balance before refunds, payout unverified',
        table(
          ['Order', 'Status', 'Check', 'Charged', 'Refunded', 'Fee', 'Balance'],
          reconciliation.map((r) => [
            escape(r.order_id),
            badge(r.payment),
            escape(r.status || 'Unchecked'),
            ...[r.captured, r.refunded, r.fee, r.net].map(amount),
          ])
        )
      )
    );
  }
  function marketing({ pages, seo, subscribers, campaigns }) {
    return (
      heading(
        'Marketing',
        'Only confirmed subscribers receive promotional emails. Delivery status appears in Email.'
      ) +
      fold(
        'Search and social metadata',
        Object.entries(pages)
          .map(([path, name]) => {
            const item = seo.find((s) => s.path === path) || {};
            return fold(
              name,
              editor(
                'seo',
                value('path', path) +
                  text('Page title', 'title', item.title) +
                  area('Meta description', 'description', item.description),
                'Save metadata'
              ) +
                (item.title
                  ? editor(
                      'reset-seo',
                      value('path', path),
                      'Use storefront title',
                      'Remove the custom title and description for this page?'
                    )
                  : '')
            );
          })
          .join('')
      ) +
      fold(
        'New campaign',
        editor(
          'campaign',
          text('Subject', 'subject') + area('Message', 'body'),
          'Queue campaign',
          'Send to all confirmed subscribers?'
        )
      ) +
      card(
        'Campaign history',
        table(
          ['Created · UTC', 'Subject', 'Recipients'],
          campaigns.map((c) => [c.created, escape(c.subject), c.recipients])
        )
      ) +
      card(
        'Newsletter',
        table(
          ['Subscriber', 'Confirmed · UTC', 'Action'],
          subscribers.map((s) => [
            escape(s.email),
            escape(s.confirmed || 'Unconfirmed'),
            editor(
              'unsubscribe',
              value('email', s.email),
              'Unsubscribe',
              'Remove subscriber?'
            ),
          ])
        )
      )
    );
  }
  function mail({ provider, templates, messages }) {
    return (
      heading(
        'Email',
        provider +
          ' · Latest 200 messages. Accepted means the provider received the message.'
      ) +
      fold(
        'Edit templates',
        '<p>Use {order}, {amount} and {detail} for order updates. Secure links are added automatically.</p>' +
          Object.entries(templates)
            .map(([kind, [subject, body]]) =>
              fold(
                kind,
                editor(
                  'template',
                  value('kind', kind) +
                    text('Subject', 'subject', subject) +
                    area('Message', 'body', body),
                  'Save template'
                )
              )
            )
            .join('')
      ) +
      table(
        ['ID', 'Message', 'Status', 'Attempts', 'Updated · UTC', 'Action'],
        messages.map((m) => [
          m.id,
          escape(m.kind),
          badge(m.status),
          m.attempts,
          escape(m.updated),
          m.status === 'failed'
            ? editor('retry', value('id', m.id), 'Retry')
            : '',
        ])
      )
    );
  }
  document.addEventListener('submit', async (e) => {
    const f = e.target;
    if (!f.matches('form[data-operation]')) return;
    e.preventDefault();
    if (f.dataset.confirm && !confirm(f.dataset.confirm)) return;
    const btn = f.querySelector('button');
    if (btn.disabled) return;
    btn.disabled = true;
    try {
      const fields = Object.fromEntries(new FormData(f));
      if (fields.csv instanceof File) {
        if (fields.csv.size>210000) throw new Error('Use a CSV file under 210 KB.');
        fields.csv=await fields.csv.text();
      }
      await api('operations/' + section, {
        ...fields,
        action: f.dataset.operation,
      });
      await refreshAdmin();
      toast('Changes saved');
    } catch (err) {
      f.querySelector('output').textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  });
  return {
    tabs,
    async page(name) {
      return (
        '<div class="operations">' +
        pages[name](await api('operations/' + name + location.search)) +
        '</div>'
      );
    },
  };
})();
