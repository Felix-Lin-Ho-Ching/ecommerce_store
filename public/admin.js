const adminContent = document.querySelector('#admin-content');
const adminNav = document.querySelector('#admin-nav');
const signout = document.querySelector('#admin-signout');
const tabs = new Map([['overview','Overview'],['tasks','My tasks'],['editor','Storefront Editor'],['pages','Pages'],['products','Products'],['inventory','Inventory'],['orders','Orders'],
  ['delivery','Local delivery'],['mcf','Amazon MCF'],['customers','Customers'],['discounts','Discounts'],['reports','Reports'],['support','Support'],...operations.tabs]);
let section = tabs.has(query.get('section')) ? query.get('section') : 'overview';
let detailId = query.get('order') || '', directory = {accounts:[],audit:[]};
let merchant, storeProducts = [], stockHistory = [], shopOrders = [], shopDrivers = [];
const heading = (title, detail, action = '') => '<div class="admin-heading row spread"><div><h1>' +
  escape(title) + '</h1><p>' + escape(detail) + '</p></div>' + action + '</div>';
const badge = (label, tone = '') => '<span class="status ' + tone + '">' + escape(label) + '</span>';
const table = (headers, rows) => '<div class="table-card">' + (rows.length ?
  '<table class="admin-table"><thead><tr>' + headers.map(label => '<th scope="col">' + escape(label) + '</th>').join('') +
  '</tr></thead><tbody>' + rows.map(row => '<tr>' + row.map(cell => '<td>' + cell + '</td>').join('') +
  '</tr>').join('') + '</tbody></table>' : '<p class="admin-empty">No matching records.</p>') + '</div>';
const actionButton = (label, key, value = '', primary = false) => '<button class="' + (primary ? 'button' : 'secondary') +
  '" data-admin-action="' + key + '" data-id="' + escape(value) + '">' + label + '</button>';
const productName = id => storeProducts.find(product => product.id === id)?.name || id;
const allVariants = () => storeProducts.flatMap(product => product.variants);
const orderSearch = (order, term) => [order.id, order.name, order.email].some(value =>
  String(value || '').toLowerCase().includes(term));
const orderTable = orders => table(['Order','Customer','Payment','Fulfillment','Total',''], orders.map(order => [
  escape(order.id), escape(order.name || order.email), badge(order.payment, order.payment === 'paid' ? 'good' : ''),
  badge(order.state), money(order.total), actionButton('View order','order',order.id)
]));

function listControls(markup, render) {
  adminContent.innerHTML += '<div class="admin-toolbar">' + markup + '</div><div id="admin-list"></div>';
  const toolbar = adminContent.querySelector('.admin-toolbar');
  const draw = () => {
    const query = toolbar.querySelector('input')?.value.trim().toLowerCase() || '';
    const status = toolbar.querySelector('select')?.value || '';
    document.querySelector('#admin-list').innerHTML = render(query, status);
  };
  toolbar.addEventListener('input', draw);
  draw();
}
function renderMCF(data) {
  const date = t => t ? escape(dates.format(new Date(t * 1000))) : '—';
  const disabled = data.mode === 'disabled';
  const ready = data.mappings.filter(item => item.verified);
  const active = order => order.payment === 'paid' && !['closed','awaiting'].includes(order.phase);
  const event = data.connection?.event.split(':')[1];
  const connected = event === 'verified' && ready.length > 0;
  const status = disabled ? 'Disabled' : data.mode === 'mock' ? 'Offline simulation' :
    connected ? 'Inventory connected' : event === 'no_mappings' ? 'No mappings enabled' :
    !event ? 'Awaiting sync' : 'Check connection';
  const summary = (label,value) => '<div><span>' + escape(label) + '</span><strong>' + escape(value) + '</strong></div>';
  const tools = '<div class="row">' + actionButton('Refresh','mcf-refresh') +
    (!disabled && data.mappings.some(item => item.enabled) ? actionButton('Sync inventory','mcf-inventory','',true) : '') + '</div>';
  const inventory = data.mappings.map(item => [
    '<strong>' + escape(item.name) + '</strong> · ' + escape(item.label) +
      '<details><summary>Review identity</summary><code>' + escape(item.variant) + '<br>' +
      escape(item.fingerprint) + '</code></details>',
    escape(item.sku),escape(item.sellerSku || 'Awaiting approval'),
    badge(item.stale ? 'Stale' : item.verified ? 'Verified' : item.enabled ? 'Unverified' : 'Disabled',
      item.verified ? 'good' : item.enabled ? 'low' : ''),
    item.verified ? '<strong>' + item.available + '</strong>' : '—',date(item.checked),
    item.sellerSku ? actionButton(item.enabled ? 'Disable' : 'Enable',
      item.enabled ? 'mcf-disable' : 'mcf-enable',item.variant) : ''
  ]);
  const orders = data.orders.map(order => {
    const cancelling = order.cancel && active(order);
    const status = order.error || (order.phase === 'cancel_rejected' ? 'Cancellation rejected' :
      cancelling ? 'Cancellation requested' : order.pending ? 'Syncing…' :
      order.state === 'cancelled' && order.payment === 'paid' ? 'Review refund' :
      order.phase === 'queued' ? 'Queued for submission' : order.phase === 'sending' ? 'Confirming receipt' : '');
    const tone = order.error || cancelling ? 'low' : ['delivered','shipped'].includes(order.state) ? 'good' : '';
    const shipments = order.shipments.flatMap(s => s.packages.map(p =>
      '<div class="mcf-package">' + escape(p.carrier) + ' · ' + escape(p.state.replaceAll('_',' ')) +
      '<br><code>' + escape(p.number || p.id) + '</code></div>')).join('');
    return [
      '<a class="mcf-link" href="/admin?section=orders&amp;order=' + encodeURIComponent(order.order_id) + '">' +
        escape(order.ref) + '</a><small>Payment ' + escape(order.payment) + '</small>',
      badge(order.state,tone) + (status ? '<small>' + escape(status.replaceAll('_',' ')) + '</small>' : ''),money(order.fee),
      shipments || (order.shipments.length ? shipmentDetails(order.shipments) : '—'),date(order.last_sync),
      active(order) ? '<div class="mcf-actions">' + actionButton('Reconcile','mcf-sync',order.order_id) +
        (order.cancel || order.state === 'shipped' ? '' : actionButton('Request cancellation','mcf-cancel',order.order_id)) +
        '</div>' : ''
    ];
  });
  adminContent.innerHTML = '<div class="mcf-panel">' +
    heading('Amazon MCF',data.mode.toUpperCase() + ' · ' + data.region.toUpperCase() +
      ' · Marketplace ' + data.marketplace,tools) +
    '<div class="mcf-summary">' + summary('Amazon connection',status) + summary('Verified SKUs',ready.length) +
    summary('Open orders',data.orders.filter(active).length) + summary('Failed requests',data.failures.length) + '</div>' +
    (disabled ? '<p>Amazon delivery is disabled on this server. Local and parcel delivery remain available.</p>' : '') +
    '<div class="row spread"><h2>SKU mappings and inventory</h2><span class="muted">' +
    (data.inventoryPending ? 'Syncing inventory…' : data.connection ?
      'Last check · ' + escape(data.connection.created) + ' UTC' : 'Awaiting inventory sync') + '</span></div>' +
    (inventory.length ? table(['Toy variant','Store SKU','Amazon SKU','Mapping','Available','Checked (' + (usStore ? config.timezone : 'Sydney') + ')',''],inventory) :
      '<p class="table-card admin-empty">No eligible toy listings. Create a toy in Products for independent review.</p>') +
    '<h2>Fulfilment orders</h2>' +
    (orders.length ? table(['Order ID','Status','Fee','Shipment and tracking','Synced (' + (usStore ? config.timezone : 'Sydney') + ')','Actions'],orders) :
      '<p class="table-card admin-empty">Amazon orders will appear here after checkout.</p>') +
    '<h2>Failed requests</h2>' +
    (data.failures.length ? table(['Operation','Reference','Error','Attempts','Next retry'],data.failures.map(job =>
      [escape(job.kind),escape(job.target || 'Inventory'),escape(job.error),job.attempts,date(job.due)])) :
      '<p class="table-card admin-empty">No outstanding errors.</p>') +
    '<details class="mcf-history"><summary>Synchronisation history</summary>' +
    table(['Time (UTC)','Reference','Event'],data.history.map(row =>
      [escape(row.created),escape(row.target || 'Inventory'),
        escape(row.event.replace(':',' · ').replaceAll('_',' ').toLowerCase())])) + '</details>' +
    '<p class="muted">Only independently approved toys can be enabled. Shipment email is ' +
    (data.email ? 'enabled' : 'off') + '.</p></div>';
}

async function loadMCF(attempt) {
  // Follow queued work briefly. Do not re-fetch the customer directory while polling.
  for (let n = 0; n < 16; n++) {
    if (attempt !== refreshId || section !== 'mcf') return;
    const data = await api('mcf');
    if (attempt !== refreshId) return;
    const busy = data.inventoryPending || data.orders.some(order => order.pending);
    if (!n || !busy || n === 15) renderMCF(data);
    if (!busy) return;
    await new Promise(resolve => setTimeout(resolve, 750));
  }
}
function renderAdmin(data, coupons) {
  if (section === 'overview') {
    const paid = shopOrders.filter(order => ['paid','refunded','refund requires attention'].includes(order.payment));
    const sales = paid.reduce((sum, order) => sum + order.total - order.refunded, 0);
    const metrics = [['Net paid orders',money(sales)],['Orders',shopOrders.length],['To fulfill',
      shopOrders.filter(order => order.payment === 'paid' && ['processing','assigned','out for delivery','shipped','delivery failed'].includes(order.state)).length],
      ['Low-stock variants',allVariants().filter(item => item.active && item.stock <= 5).length]];
    adminContent.innerHTML = heading('Overview','Store performance and recent orders', actionButton('Export orders CSV','export')) +
      '<div class="kpis">' + metrics.map(([label,value]) => '<div class="kpi">' + label + '<strong>' + value + '</strong></div>').join('') +
      '</div><section class="store-setup" aria-label="Store setup"><h2>Set up your store</h2>' +
      '<p>Save design changes as a draft. Preview your work before you ' + (config.demo ? 'apply it to this demo.' : 'publish it.') + '</p>' +
      '<div>' + [
        ['readiness','Review launch checklist','Setup, permissions and urgent tasks'],
        ['studio','Plan product releases','Drafts, CSV and options'],
        ['dispatch','Pack shipments','Printing, split shipments and labels'],
        ['editor&amp;panel=brand','Edit store name','Logo, colours and shopping labels'],
        ['editor','Design homepage','Sections, banners and layout'],
        ['editor&amp;panel=header','Edit navigation','Header links and menus'],
        ['editor&amp;panel=templates','Design shop pages','Products, cart and checkout'],
        ['pages','Manage pages','Policies and store information'],
        ['products','Manage catalog','Products, prices and categories']
      ].map(([url,label,detail]) => '<a href="/admin?section=' + url + '"><strong>' + label + '</strong>' +
        '<span>' + detail + '</span></a>').join('') + '</div></section>' +
      '<h2>Recent orders</h2>' + orderTable(shopOrders.slice(0,10));
  } else if (section === 'products') {
    adminContent.innerHTML = heading('Products','Manage listings, photos, videos, pricing and variants.',actionButton('Add product','product','',true));
    listControls('<input class="field" aria-label="Search products" placeholder="Search products or SKUs"><select class="field" aria-label="Product status">' +
      '<option value="">All statuses</option><option value="listed">Listed</option><option value="archived">Archived</option></select>',
      (q,status) => table(['Product','Status','Category','Variants','From',''],storeProducts.filter(product =>
        (!status || status === (product.active ? 'listed' : 'archived')) &&
        [product.name,...product.variants.map(v => v.sku)].some(value => value.toLowerCase().includes(q))).map(product => [
        '<div class="row"><img src="' + escape(product.image) + '" alt="">' + escape(product.name) + '</div>',
        badge(product.active ? 'Listed' : 'Archived', product.active ? 'good' : ''), escape(product.category),
        product.variants.length, money(product.price), '<div class="row">' + actionButton('Edit','product',product.id) +
        actionButton('Variants','variants',product.id) + actionButton('Gallery','gallery',product.id) + actionButton(product.active ? 'Archive' : 'Restore','publish',product.id) + '</div>'
      ])));
  } else if (section === 'inventory') {
    adminContent.innerHTML = heading('Inventory','Stock by SKU. Low stock means five units or fewer.');
    listControls('<input class="field" aria-label="Search inventory" placeholder="Search product or SKU"><select class="field" aria-label="Stock status">' +
      '<option value="">All stock</option><option value="low">Low stock</option><option value="out">Out of stock</option></select>', (q,status) =>
      table(['SKU','Product','Variant','Available','Status',''], allVariants().filter(item =>
        (!status || (status === 'out' ? item.stock === 0 : item.stock <= 5)) &&
        [item.sku,productName(item.product_id)].some(value => value.toLowerCase().includes(q))).map(item => [
        escape(item.sku),escape(productName(item.product_id)),escape(item.label),item.stock,
        badge(item.active ? (item.stock ? item.stock <= 5 ? 'Low stock' : 'In stock' : 'Sold out') : 'Hidden',
          item.stock <= 5 ? 'low' : 'good'),actionButton('Adjust stock','variant',item.id)
      ])));
    adminContent.insertAdjacentHTML('beforeend', '<h2>Recent adjustments</h2>' +
      table(['SKU','Change','Reason','Date'],stockHistory.slice(0,25).map(item => [
        escape(allVariants().find(v => v.id === item.variant_id)?.sku || item.variant_id), (item.change > 0 ? '+' : '') + item.change,
        escape(item.reason),escape(dates.format(new Date(item.created.replace(' ','T') + 'Z')))
      ])));
  } else if (section === 'orders' || section === 'delivery') {
    const local = section === 'delivery';
    const detail = shopOrders.find(order => order.id === detailId);
    if (detail) {
      adminContent.innerHTML = heading(detail.id,'Order details',actionButton('Back to queue','queue')) +
        '<section class="shop-box admin-detail">' + orderControls(detail) + '</section>';
      return;
    }
    adminContent.innerHTML = heading(local ? 'Local delivery' : 'Orders',
      local ? 'Assign paid local orders, dispatch drivers and review proof of delivery.' : 'Review payment, shipment, returns and refunds.');
    listControls('<input class="field" aria-label="Search orders" placeholder="Order, customer or email"><select class="field" aria-label="Fulfillment status">' +
      '<option value="">All fulfillment statuses</option>' + [...new Set(shopOrders.map(order => order.state))].sort().map(state =>
      '<option>' + escape(state) + '</option>').join('') + '</select>', (q,state) =>
      orderTable(shopOrders.filter(order => (!local || (order.method === 'local' && order.payment === 'paid')) && (!state || order.state === state) && orderSearch(order,q))));
  } else if (section === 'customers') {
    adminContent.innerHTML = heading('Customers','Search registered accounts and guest orders.');
    const accounts = new Set(directory.accounts);
    const emails = [...new Set([...accounts,...shopOrders.map(order => order.email)])].sort();
    listControls('<input class="field" aria-label="Search customers" placeholder="Name or email"><select class="field" aria-label="Customer type"><option value="">All types</option><option>Account</option><option>Guest</option></select>',
      (q,type) => table(['Email','Type','Orders',''],emails.filter(email =>
        (!type || type === (accounts.has(email) ? 'Account' : 'Guest')) &&
        (email.toLowerCase().includes(q) || shopOrders.some(order => order.email === email && orderSearch(order,q)))).map(email => [
          escape(email),badge(accounts.has(email) ? 'Account' : 'Guest'),shopOrders.filter(order => order.email === email).length,
          actionButton('View customer','customer',email)
        ])));
  } else if (section === 'reports') {
    adminContent.innerHTML = heading('Reports','Review recorded sales, refunds and staff activity.',actionButton('Export orders CSV','export'));
    listControls('<input class="field" type="date" aria-label="Orders from date">', q => {
      const matching = shopOrders.filter(order => !q || new Intl.DateTimeFormat('en-CA',{timeZone:config.timezone,year:'numeric',month:'2-digit',day:'2-digit'})
        .format(new Date(order.created.replace(' ','T') + 'Z')) >= q);
      const paid = matching.filter(order => ['paid','refunded','refund pending','refund failed','refund requires attention'].includes(order.payment));
      const gross = paid.reduce((sum,order) => sum+order.total,0);
      const refunds = paid.reduce((sum,order) => sum+order.refunded,0);
      return '<div class="kpis">' + [['Orders',matching.length],['Gross charged',money(gross)],['Refunds',money(refunds)],['Net',money(gross-refunds)]]
        .map(([label,value]) => '<div class="kpi">' + label + '<strong>' + value + '</strong></div>').join('') + '</div>' + orderTable(matching);
    });
    adminContent.insertAdjacentHTML('beforeend','<h2>Staff audit history</h2>' + table(['When','Staff','Action','Reference'],
      directory.audit.map(row => [escape(dates.format(new Date(row.created.replace(' ','T')+'Z'))),
        escape(row.actor),escape(row.action),escape(row.target)])));
  } else if (section === 'discounts') {
    adminContent.innerHTML = heading('Discounts','Percentage codes for checkout.',actionButton('Add discount','coupon','',true)) +
      table(['Code','Discount','Status',''],coupons.map(item => [escape(item.code),item.percent + '%',
        badge(item.active ? 'Active' : 'Disabled',item.active ? 'good' : ''),actionButton('Edit','coupon',item.code)]));
  } else {
    adminContent.innerHTML = heading('Support','Review customer and partner requests and maintain the store locator.',
      '<button class="secondary" data-view="manage-locations">Store locations</button>') +
      table(['Reference','Type','Email','Status',''],data.requests.map(item => [
        escape(item.id),escape(item.kind),escape(item.email),badge(item.status),actionButton('Review','request',item.id)
      ]));
  }
}
let adminRequests = [], adminCoupons = [], refreshId = 0;
const navigationGroups = [
  ['Store', ['overview','readiness','tasks','editor','pages']],
  ['Products', ['products','studio','inventory','supply']],
  ['Fulfillment', ['orders','dispatch','parcels','delivery','mcf']],
  ['Customers', ['customers','care','support','mail']],
  ['Marketing', ['marketing','discounts','growth']],
  ['Finance', ['finance','books','reports','payments']],
  ['Settings', ['market','tax','team']],
];
function renderAdminNavigation(available) {
  const choices = new Map(available);
  let desktop = '', mobile = '';
  for (const [group, ids] of navigationGroups) {
    const visible = ids.filter(id => choices.has(id));
    if (!visible.length) continue;
    desktop += '<span class="nav-group">'+group+'</span>';
    mobile += '<optgroup label="'+group+'">';
    for (const id of visible) {
      const label=escape(choices.get(id));
      desktop += '<button data-tab="'+id+'"'+(id===section?' aria-current="page"':'')+'>'+label+'</button>';
      mobile += '<option value="'+id+'"'+(id===section?' selected':'')+'>'+label+'</option>';
    }
    mobile += '</optgroup>';
  }
  adminNav.innerHTML = '<select aria-label="Admin section">'+mobile+'</select>'+desktop;
  const select=adminNav.querySelector('select');
  select.onchange=()=>{
    const target=select.value;
    select.value=section;
    adminNav.querySelector('[data-tab="'+target+'"]').click();
  };
  if (matchMedia('(min-width: 761px)').matches) {
    const active=adminNav.querySelector('[aria-current]');
    if (active) adminNav.scrollTop = Math.max(0,active.offsetTop-adminNav.clientHeight/2);
  }
}

async function refreshAdmin() {
  storefrontEditor.close();
  const attempt = ++refreshId;
  try {
    const [{user}, settings] = await Promise.all([api('me'),api('catalog')]);
    if (attempt !== refreshId) return;
    applySettings(settings);
    merchant = ['admin','staff'].includes(user?.role) ? user : null;
    signout.hidden = !user;
    document.querySelector('#identity').textContent = user?.email || siteName;
    if (!merchant) {
      adminNav.innerHTML = '';
      adminContent.innerHTML = heading('Store admin','Sign in with an administrator account.') +
        (config.demo && !config.restored_demo ? '<p>Demo account <strong>dispatch@foamfield.test</strong> / <strong>demo-dispatch</strong></p>' : '') +
        adminForm('login',input('Email','email','email','autocomplete="username"') +
          input('Password','password','password','autocomplete="current-password"') +
          '<label>Authenticator code (if enabled)<input name="otp" inputmode="numeric" autocomplete="one-time-code" maxlength="6"></label>','Sign in') +
        (config.restored_demo ? '' : '<button class="secondary" data-view="reset">Forgot password?</button>');
      return;
    }
    const available = [...tabs].filter(([id])=>merchant.role==='admin'||id==='tasks'||merchant.permissions.includes(id));
    if (!available.length) {
      adminNav.innerHTML='';
      adminContent.innerHTML=heading('Account ready','Ask the store owner to assign access.');
      return;
    }
    if (!available.some(([id])=>id===section)) section=available[0][0];
    renderAdminNavigation(available);
    if (section === 'tasks') {
      const {tasks} = await api('tasks');
      if (attempt === refreshId) adminContent.innerHTML = heading('My tasks','Work assigned to your account.') +
        (tasks.length ? table(['Assigned','Task','Action'],tasks.map(t=>[escape(t.assigned),escape(t.description),actionButton('Mark complete','complete-task',t.id)])) : '<p>No open tasks.</p>');
      return;
    }
    if (operations.tabs.has(section)) {
      const view = await operations.page(section);
      if (attempt === refreshId) adminContent.innerHTML = view;
      return;
    }
    if (section === 'mcf') return await loadMCF(attempt);
    if (section === 'editor' || section === 'pages') {
      const data = await api('cms');
      const panel = new URLSearchParams(location.search).get('panel');
      const initial = ['brand','header','templates'].includes(panel) ? panel : 'home';
      if (attempt === refreshId) storefrontEditor.open(adminContent, data, section === 'pages' ? 'pages' : initial);
      return;
    }
    const [productsResult, ordersResult, couponsResult, directoryResult] = await Promise.all([
      api('manage-catalog'),api('orders'),api('coupons'),api('admin-directory')
    ]);
    if (attempt !== refreshId) return;
    directory = directoryResult;
    storeProducts = productsResult.products;
    stockHistory = productsResult.stock_history;
    shopOrders = ordersResult.orders;
    shopDrivers = ordersResult.drivers;
    adminRequests = ordersResult.requests;
    adminCoupons = couponsResult.coupons;
    renderAdmin(ordersResult,adminCoupons);
  } catch (error) {
    if (attempt !== refreshId) return;
    adminContent.innerHTML = '<p class="error">' + escape(error.message) + '</p>';
  }
}

function adminForm(kind, controls, label) {
  return '<form method="post" class="panel-form" data-admin-form="' + kind + '">' + controls +
    '<button class="button">' + label + '</button><output class="error" role="status"></output></form>';
}
const hidden = (name,value) => '<input type="hidden" name="' + name + '" value="' + escape(value) + '">';
const valueAttr = value => 'value="' + escape(value) + '"';
function manageGallery(item) {
  let media = productMedia(item);
  show('Product gallery',
    '<p><strong>' + escape(item.name) + '</strong></p>' +
    '<div class="media-editor"><form class="panel-form">' +
    '<label>Photos and videos<input name="files" type="file" multiple required accept="image/jpeg,image/png,image/webp,video/mp4,.mp4"></label>' +
    '<small>Add up to 10 photos (JPG, PNG or WebP, 5 MB each) and 4 videos (H.264 MP4, optional AAC audio, 32 MB, 4K, 5 minutes each).</small>' +
    '<div class="media-labels"></div><button class="button" type="submit" disabled>Upload media</button></form>' +
    '<output role="status" aria-live="polite"></output>' +
    '<p>Drag to reorder or use the arrows. The first photo is the main image. Changes save immediately.</p>' +
    '<ol aria-label="Gallery order"></ol></div>');
  const editor = body.querySelector('.media-editor');
  const form = editor.querySelector('form');
  const picker = form.elements.files;
  const submit = form.querySelector('button');
  const labels = form.querySelector('.media-labels');
  const output = editor.querySelector('output');
  const list = editor.querySelector('ol');
  let busy = false, dragging = null;
  const video = file => file.type === 'video/mp4' || /\.mp4$/i.test(file.name);
  function render() {
    list.innerHTML = media.map((entry, i) => {
      const action = (key, text, title) => '<button type="button" data-move="' + key +
        '" aria-label="' + escape(title + ' ' + entry.label) + '">' + text + '</button>';
      const removable = !['main','packaging'].includes(entry.id);
      const type = !i ? 'Main photo' : entry.video ? 'Video' : 'Photo';
      return '<li tabindex="-1" draggable="true" data-index="' + i + '">' +
        '<img draggable="false" src="' + escape(entry.url) + '" alt="">' +
        '<div><small>' + type + '</small><strong>' + escape(entry.label) + '</strong></div><div class="media-actions">' +
        (i && !entry.video && entry.url ? action('main','Make main','Make main photo') : '') +
        (i > 1 ? action('up','↑','Move up') : '') +
        (i && i < media.length - 1 ? action('down','↓','Move down') : '') +
        (i && removable ? action('remove','Remove','Remove') : '') + '</div></li>';
    }).join('');
  }
  function lock(state) {
    busy = state;
    list.inert = form.inert = state;
    editor.setAttribute('aria-busy', String(state));
  }
  async function save(change) {
    const result = await api('manage-gallery', {id:item.id, ...change});
    media = result.media;
    render();
  }
  async function move(from, to) {
    if (busy || from === to) return;
    const previous = media.map(m => m.id);
    const order = [...previous];
    const remove = to === -1;
    if (remove) {
      if (!window.confirm('Remove ' + media[from].label + ' from this gallery?')) return;
    } else {
      order.splice(to, 0, ...order.splice(from, 1));
      if (media.find(m => m.id === order[0]).video) {
        output.textContent = 'The main image must be a photo. Move the video after it.';
        return;
      }
    }
    lock(true);
    try {
      await save(remove ? {action:'remove', photo_id:previous[from]} : {action:'arrange', previous, order});
      output.textContent = remove ? 'Media removed.' : 'Gallery order saved.';
    } catch (error) { output.textContent = error.message; }
    finally { lock(false); }
    list.children[remove ? Math.max(0,from-1) : to]?.focus();
  }
  list.onclick = event => {
    const action = event.target.closest('button')?.dataset.move;
    if (!action) return;
    const i = Number(event.target.closest('li').dataset.index);
    move(i, {main:0, up:i-1, down:i+1, remove:-1}[action]);
  };
  list.ondragstart = event => {
    dragging = event.target.closest('li');
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('text/plain', dragging.dataset.index);
  };
  list.ondragover = event => {
    if (!dragging) return;
    event.preventDefault();
    const target = event.target.closest('li');
    for (const row of list.children) row.classList.toggle('drop-here', row === target && row !== dragging);
  };
  list.ondragend = () => {
    dragging = null;
    list.querySelector('.drop-here')?.classList.remove('drop-here');
  };
  list.ondrop = event => {
    event.preventDefault();
    const target = event.target.closest('li');
    if (dragging && target) move(Number(dragging.dataset.index), Number(target.dataset.index));
    list.ondragend();
  };
  picker.onchange = () => {
    const files = [...picker.files];
    output.textContent = '';
    labels.innerHTML = '';
    submit.disabled = true;
    const clips = files.filter(video).length;
    const used = media.filter(m => !['main','packaging'].includes(m.id));
    const count = used.filter(m => m.video).length;
    if (count + clips > 4 || used.length - count + files.length - clips > 10) {
      output.textContent = 'Space remaining for ' + (10 - used.length + count) + ' photos and ' + (4 - count) + ' videos.';
      return;
    }
    labels.innerHTML = files.map((file,i) => '<label>' + escape(file.name) +
      '<input required maxlength="100" name="label" aria-label="Media label ' + (i+1) +
      '" placeholder="Describe this ' + (video(file) ? 'video' : 'photo') + ' for shoppers"></label>').join('');
    submit.disabled = !files.length;
  };
  form.onsubmit = async event => {
    event.preventDefault();
    if (busy || submit.disabled) return;
    const files = [...picker.files];
    const names = [...labels.querySelectorAll('input')].map(input => input.value.trim());
    if (names.some(name => !name)) {
      output.textContent = 'Describe each file before uploading.';
      return;
    }
    lock(true);
    const failures = [];
    let saved = 0;
    try {
      for (const [i,file] of files.entries()) {
        if (!dialog.open || !editor.isConnected) break;
        output.textContent = 'Uploading ' + (i+1) + ' of ' + files.length + '…';
        try {
          const clip = video(file);
          await save({action:'add', label:names[i], video:clip, photo:await encodePhoto(file, clip)});
          saved++;
        } catch (error) {
          failures.push(file.name + ' — ' + error.message);
          if (error.status === 403) break;
        }
      }
      output.textContent = 'Uploaded ' + saved + ' of ' + files.length + '. ' + failures.join(' ');
      form.reset();
      labels.innerHTML = '';
      submit.disabled = true;
    } finally { lock(false); }
  };
  render();
}

function editVariant(item, productId) {
  const adjusting = section === 'inventory';
  const labels = adjusting ? hidden('label',item.label) + hidden('sku',item.sku) + hidden('price',(item.price / 100).toFixed(2)) +
    hidden('active',String(Boolean(item.active))) :
    input('Variant name','label','text',valueAttr(item?.label)) + input('SKU','sku','text',valueAttr(item?.sku)) +
    input('Price (' + currencyCode + ')','price','number','step="0.01" min="0.01" ' + valueAttr(item ? (item.price / 100).toFixed(2) : '')) +
    '<label>Availability<select name="active"><option value="true">Sellable</option><option value="false"' +
    (item && !item.active ? ' selected' : '') + '>Hidden</option></select></label>';
  show(adjusting ? 'Adjust stock' : item ? 'Edit variant' : 'Add variant',
    '<p>' + escape(productName(productId)) + (item ? ' · ' + item.stock + ' units available' : '') + '</p>' +
    adminForm('manage-variant', hidden('id',item?.id) + hidden('product_id',productId) + labels +
    input('Quantity change','change','number','step="1" value="0"') +
    '<label>Reason for stock change<input name="reason" placeholder="Stock received or count correction"></label>', 'Save variant'));
}
function orderControls(order) {
  if (order.method === 'mcf') {
    const missing = order.payment === 'paid' && order.shortfall?.length
      ? '<h3>Closed shipment with missing units</h3><p>Check earlier credits before issuing a refund. No local stock will be added.</p>' +
        order.shortfall.map((qty, index) => qty ? adminForm('partial_refund',hidden('id',order.id) +
          hidden('balance',String(order.refunded)) + hidden('line',String(index)) +
          input(escape(order.items[index].name) + ' · ' + qty + ' unshipped','quantity','number','min="1" max="' + qty + '" value="1"'),
          'Refund missing units') : '').join('') : '';
    return orderDetails(order,true) + missing + staffActions(order,'admin',shopDrivers);
  }
  const partial = order.payment === 'paid' && order.state === 'delivered' && order.return_reason ?
    '<h3>Partial refund</h3>' + adminForm('partial_refund',hidden('id',order.id) + hidden('balance',String(order.refunded)) +
    '<label>Item<select name="line">' + order.items.map((item,index) =>
      '<option value="' + index + '">' + escape(item.name) + ' · ' + item.qty + ' ordered</option>').join('') +
    '</select></label>' + input('Quantity','quantity','number','min="1" step="1" value="1"') +
    '<label class="row"><input type="checkbox" name="restock"> Restock inspected items</label>' +
    '<p>Leave unchecked to keep damaged units off sale, including after a balance refund.</p>','Issue partial refund') : '';
  const restock = order.payment === 'refunded' && !order.restocked && order.items.some(item => item.variant) ?
    adminForm('restock',hidden('id',order.id),'Restock returned items') : '';
  return orderDetails(order,true) + staffActions(order,'admin',shopDrivers) + partial + restock;
}
document.addEventListener('click', async event => {
  const button = event.target.closest('button');
  if (!button) return;
  const {tab,adminAction,id} = button.dataset;
  try {
    if ((tab || button === signout) && !storefrontEditor.canLeave()) return;
    if (tab) {
      detailId = '';
      section = tab;
      window.scrollTo(0,0);
      history.replaceState(null,'','/admin?section=' + tab);
      return await refreshAdmin();
    }
    if (button === signout) {
      await api('logout',{});
      return clearPrivateView();
    }
    if (!adminAction) return;
    if (adminAction === 'complete-task') {
      await api('tasks',{id});
      return await refreshAdmin();
    }
    if (adminAction.startsWith('mcf-')) {
      const action = adminAction.slice(4);
      if (action === 'cancel' && !window.confirm('Request cancellation for ' + id + '? This does not issue a refund.')) return;
      button.disabled = true;
      try {
        if (action !== 'refresh') await api('mcf',{action,id});
      } finally { button.disabled = false; }
      return await refreshAdmin();
    }
    if (adminAction === 'product') return await editProduct(id);
    if (adminAction === 'publish') {
      const item = storeProducts.find(product => product.id === id);
      await api('manage-catalog',{action:item.active ? 'archive' : 'restore',id});
      return await refreshAdmin();
    }
    if (adminAction === 'variants') {
      const item = storeProducts.find(product => product.id === id);
      return show('Product variants','<p>' + escape(item.name) + '</p><p>' + actionButton('Add variant','add-variant',id,true) +
        '</p>' + table(['Variant','SKU','Available',''],item.variants.map(variant => [
          escape(variant.label),escape(variant.sku),variant.stock,actionButton('Edit','variant',variant.id)
        ])));
    }
    if (adminAction === 'add-variant') return editVariant(null,id);
    if (adminAction === 'variant') {
      const item = allVariants().find(variant => variant.id === id);
      return editVariant(item,item.product_id);
    }
    if (adminAction === 'order' || adminAction === 'queue') {
      if (section !== 'delivery') section = 'orders';
      detailId = adminAction === 'order' ? id : '';
      if (dialog.open) dialog.close();
      history.replaceState(null,'','/admin?section=' + section + (detailId ? '&order=' + encodeURIComponent(detailId) : ''));
      return await refreshAdmin();
    }
    if (adminAction === 'customer') {
      return show('Customer details','<p>' + escape(id) + '</p>' + orderTable(shopOrders.filter(order => order.email === id)));
    }
    if (adminAction === 'gallery') return manageGallery(storeProducts.find(product => product.id === id));
    if (adminAction === 'request') {
      const item = adminRequests.find(request => request.id === id);
      return show(item.id,'<p>' + escape(item.email) + '</p><p>' + escape(item.detail) + '</p>' +
        adminForm('request-status',hidden('id',item.id) + '<label>Status<select name="status">' +
        ['New','In review','Closed'].map(status => '<option' + (status === item.status ? ' selected' : '') + '>' +
          status + '</option>').join('') + '</select></label>','Save status'));
    }
    if (adminAction === 'coupon') {
      const item = adminCoupons.find(coupon => coupon.code === id);
      return show(item ? 'Edit discount' : 'Add discount',adminForm('coupons',
        input('Code','code','text',valueAttr(item?.code) + (item ? ' readonly' : '')) +
        input('Percentage','percent','number','min="1" max="90" ' + valueAttr(item?.percent)) +
        '<label>Status<select name="active"><option value="true">Active</option><option value="false"' +
        (item && !item.active ? ' selected' : '') + '>Disabled</option></select></label>','Save discount'));
    }
    if (adminAction === 'export') {
      const cell = value => {
        const raw = String(value ?? '');
        return '"' + (/^[=+@\-\t\r\n]/.test(raw) ? "'" : '') + raw.replaceAll('"','""') + '"';
      };
      const rows = [['Order','Date (UTC)','Payment','Fulfillment','Total ' + currencyCode,'Refunded ' + currencyCode],
        ...shopOrders.map(order => [order.id,order.created,order.payment,order.state,
          (order.total / 100).toFixed(2),(order.refunded / 100).toFixed(2)])];
      const url = URL.createObjectURL(new Blob([rows.map(row => row.map(cell).join(',')).join('\r\n')],{type:'text/csv'}));
      const link = Object.assign(document.createElement('a'),{href:url,download:'foam-field-orders.csv'});
      link.click();
      setTimeout(() => URL.revokeObjectURL(url),1000);
    }
  } catch (error) { toast(error.message); }
});
document.addEventListener('submit', async event => {
  const form = event.target;
  const {adminForm: kind} = form.dataset;
  if (!kind) return;
  event.preventDefault();
  const data = Object.fromEntries(new FormData(form));
  const submit = event.submitter || form.querySelector('button');
  const output = form.querySelector('output');
  submit.disabled = true;
  output.textContent = '';
  try {
    if (kind === 'login') await api('login',data);
    else if (kind === 'manage-variant') await api(kind,{...data,price:Math.round(Number(data.price)*100),
      change:Number(data.change),active:data.active === 'true'});
    else if (kind === 'coupons') await api(kind,{...data,percent:Number(data.percent),active:data.active === 'true'});
    else if (kind === 'partial_refund' || kind === 'restock') {
      if (!window.confirm(kind === 'restock' ? 'Return only the remaining inspected units to sellable stock? Earlier partial returns are excluded.' : 'Issue this refund?')) return;
      await api('fulfillment',{...data,action:kind,line:Number(data.line),quantity:Number(data.quantity),restock:data.restock === 'on'});
    } else await api(kind,data);
    if (dialog.open) dialog.close();
    else await refreshAdmin();
  } catch (error) { output.textContent = error.message; }
  finally { submit.disabled = false; }
});
dialog.addEventListener('close',refreshAdmin);
document.addEventListener('order-updated',refreshAdmin);
refreshAdmin();
