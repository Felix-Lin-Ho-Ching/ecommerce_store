const dialog = document.querySelector('#panel');
const body = document.querySelector('#panel-body');
const query = new URLSearchParams(location.search);
const siteName = document.body.dataset.site || 'Store';
const sampleTheme = document.body.hasAttribute('data-sample');
const usStore = document.documentElement.lang === 'en-US';
const currencyCode = usStore ? 'USD' : 'AUD';
const currency = new Intl.NumberFormat(document.documentElement.lang, {style:'currency', currency:currencyCode});
let dates;
function applySettings(settings) {
  config = settings;
  dates = new Intl.DateTimeFormat(document.documentElement.lang, {
    timeZone:config.timezone, dateStyle:'medium', timeStyle:'short'
  });
}
function usAddress() {
  return input('Street address','street','text','maxlength="80" autocomplete="address-line1"') +
    input('City','suburb','text','maxlength="50" autocomplete="address-level2"') +
    '<label>State<select name="state" required autocomplete="address-level1"><option value="">Select state</option>' +
    config.states.map(code => '<option>' + code + '</option>').join('') + '</select></label>' +
    input('ZIP code','postcode','text','pattern="[0-9]{5}(-[0-9]{4})?" maxlength="10" autocomplete="postal-code"') +
    '<input type="hidden" name="country" value="US">';
}
const money = cents => currency.format(cents / 100);
const escape = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
})[char]);
let products = [], config = {}, currentTrack = '', authMode = 'login';
let cart = {}, basket = {changes:[]};
const cartUpdates = 'BroadcastChannel' in window ? new BroadcastChannel('store-cart') : null;
function showBasket(result) {
  basket = result;
  cart = result.items;
  const count = document.querySelector('#count');
  if (count) count.textContent = Object.values(cart).reduce((sum,qty) => sum + qty, 0);
}
function cartAlert() {
  return basket.changes.length ? '<div class="shop-box" role="status">' +
    basket.changes.map(change => '<p>' + escape(change) + '</p>').join('') +
    '<button class="secondary" data-dismiss-cart>Review changes</button></div>' : '';
}
async function refreshBasket() {
  let next = await api('basket');
  if (next.hasGuest) next = await api('basket', {action:'merge'});
  showBasket(next);
}
function announceBasket() {
  cartUpdates?.postMessage('refresh');
}
if (cartUpdates) cartUpdates.onmessage = async () => {
  if (!config.products || document.querySelector('#admin-root')) return;
  await refreshBasket();
  if (location.pathname === '/cart') cartPage();
  if (location.pathname === '/checkout' && !query.has('token')) {
    reviewedOrder = undefined;
    const summary = document.querySelector('#quote');
    if (summary) summary.innerHTML = '<p role="status">Cart updated in another tab. <a href="/cart">Check your cart before continuing.</a></p>';
  }
};
// Never put account details, tokens or addresses into cross-tab messages.
const authChannel = 'BroadcastChannel' in window ? new BroadcastChannel('store-session') : null;
const authSignal = 'store-session-change';
let observedIdentity, identityEpoch = 0, checkingIdentity = false, clearingIdentity = false;
const userKey = user => user ? String(user.id) + '/' + user.role : '';
function forgetRecent() {
  try { sessionStorage.removeItem('recent-products'); } catch { /* Storage may be disabled. */ }
}
function clearPrivateView() {
  if (clearingIdentity) return;
  clearingIdentity = true;
  forgetRecent();
  if (typeof storefrontEditor !== 'undefined') storefrontEditor.close();
  // Clear old content immediately, even on a slow or disconnected network.
  document.body.replaceChildren();
  history.replaceState(null, '', location.pathname);
  location.reload();
}
function announceIdentity() {
  identityEpoch++;
  observedIdentity = undefined;
  forgetRecent();
  if (authChannel) authChannel.postMessage('changed');
  else {
    try { localStorage.setItem(authSignal, String(Date.now()) + '-' + Math.random()); }
    catch { /* The focus check also works without local storage. */ }
  }
}
if (authChannel) authChannel.onmessage = clearPrivateView;
window.addEventListener('storage', e => { if (e.key === authSignal) clearPrivateView(); });
async function recheckIdentity() {
  if (clearingIdentity || checkingIdentity || document.hidden || observedIdentity === undefined) return;
  checkingIdentity = true;
  const epoch = identityEpoch;
  try {
    const response = await fetch('/api/me', {cache:'no-store'});
    if (!response.ok) throw new Error('Session unavailable');
    const {user} = await response.json();
    if (epoch === identityEpoch && userKey(user) !== observedIdentity) clearPrivateView();
  } catch {
    if (epoch === identityEpoch && observedIdentity) clearPrivateView();
  } finally { checkingIdentity = false; }
}
window.addEventListener('focus', recheckIdentity);
document.addEventListener('visibilitychange', recheckIdentity);
window.addEventListener('pageshow', e => { if (e.persisted) clearPrivateView(); });
document.addEventListener('click',async e=>{
  if (!e.target.closest('[data-dismiss-cart]')) return;
  showBasket(await api('basket',{action:'dismiss'}));
  if (location.pathname === '/cart') cartPage(); else cartView();
});
let toastTimer;

// A picture element swaps sources automatically but has only one alt attribute.
function syncBannerAlt(doc) {
  for (const source of doc.querySelectorAll('picture source[data-alt]')) {
  const image = source.parentElement.querySelector('img');
  const desktopAlt = image.alt;
  const mobile = doc.defaultView.matchMedia(source.media);
  const update = () => { image.alt = mobile.matches ? source.dataset.alt : desktopAlt; };
  mobile.addEventListener('change', update);
  update();
  }
}
syncBannerAlt(document);

function setupVideos(doc, preview = false) {
  const mobile = doc.defaultView.matchMedia('(max-width: 660px)');
  const reduced = doc.defaultView.matchMedia('(prefers-reduced-motion: reduce)');
  for (const video of doc.querySelectorAll('.hero-video')) {
    const button = video.nextElementSibling;
    let play = !reduced.matches;
    const start = () => {
      const src = mobile.matches ? video.dataset.mobile : video.dataset.desktop;
      if (video.getAttribute('src') !== src) video.src = src;
      video.muted = true;
      video.play().catch(() => { if (video.paused) button.textContent = 'Play background video'; });
    };
    video.onplaying = () => {
      video.classList.add('playing');
      button.textContent = 'Pause background video';
    };
    video.onpause = () => { button.textContent = 'Play background video'; };
    video.onerror = () => {
      video.classList.remove('playing');
      button.hidden = true;
    };
    button.hidden = preview;
    button.onclick = () => {
      play = video.paused;
      if (play) start();
      else video.pause();
    };
    reduced.addEventListener('change', () => {
      if (reduced.matches) {
        play = false;
        video.pause();
      }
    });
    mobile.addEventListener('change', () => {
      video.classList.remove('playing');
      button.hidden = preview;
      if (play) start();
    });
    if (play) start();
  }
  if (preview) return;
  for (const button of doc.querySelectorAll('button[data-embed]')) {
    button.onclick = () => {
      const frame = doc.createElement('iframe');
      frame.title = button.dataset.title;
      frame.referrerPolicy = 'strict-origin-when-cross-origin';
      frame.allow = 'fullscreen; picture-in-picture';
      frame.src = button.dataset.embed;
      button.replaceWith(frame);
      frame.focus();
    };
  }
}
setupVideos(document);

async function api(route, data) {
  const epoch = identityEpoch;
  const result = await fetch('/api/' + route, data === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json', ...(['cms','manage-gallery'].includes(route) && data.video === true ? {'X-CMS-Video':'1'} : {}) }, body: JSON.stringify(data)
  });
  const payload = await result.json();
  if (!result.ok) throw Object.assign(new Error(payload.error), { status: result.status });
  if (route==='me' && epoch===identityEpoch) observedIdentity = userKey(payload.user);
  if (data && (['login','signup','logout','password'].includes(route) ||
      (route==='profile' && data.action==='delete'))) announceIdentity();
  return payload;
}
function toast(message) {
  const notice = document.querySelector('#toast');
  notice.textContent = message;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { notice.textContent = ''; }, 3000);
}
function show(title, html) {
  const heading = document.querySelector('#panel-title');
  const focusWasInContent = body.contains(document.activeElement);
  heading.textContent = title;
  body.innerHTML = html;
  if (!dialog.open) dialog.showModal();
  else if (focusWasInContent) heading.focus();
  dialog.scrollTop = 0;
}
function form(name, fields, label) {
  return '<form method="post" class="panel-form" data-form="' + name + '">' + fields +
    '<button class="button">' + label + '</button><output class="error"></output></form>';
}
function input(label, name, type = 'text', extra = '') {
  return '<label>' + label + '<input name="' + name + '" type="' + type + '" required ' + extra + '></label>';
}
function productNotices(lines) {
  return lines.filter(v => v.warning || v.minimumAge || v.groundOnly || v.adultSignature || Object.keys(v.stateAges || {}).length).map(v =>
    '<div class="product-notice"><strong>' + escape(v.name) + '</strong>' +
    (Object.keys(v.stateAges || {}).length ? '<p>Additional state age checks apply.</p>' : '') +
    (v.minimumAge ? '<p>Minimum age ' + v.minimumAge + ' years.</p>' : '') +
    (v.prop65 ? '<p><b>California Proposition 65</b></p>' : '') +
    (v.groundOnly ? '<p>Ground delivery only.</p>' : '') +
    (v.adultSignature ? '<p>Adult signature required on delivery (21+).</p>' : '') +
    (v.warning ? '<p>' + escape(v.warning) + '</p>' : '') + '</div>').join('');
}
function offers(product) {
  return product.variants.map(variant => ({
    ...variant, image: variant.photo || product.image, name: product.name + (variant.label === 'Standard' ? '' : ' — ' + variant.label)
  }));
}
const availableOffers = () => products.flatMap(offers);
let basketWrite;
async function updateBasket(data) {
  if (basketWrite) throw new Error('Please wait for your cart to update.');
  basketWrite = api('basket', data);
  try {
    showBasket(await basketWrite);
    announceBasket();
    return true;
  } finally {
    basketWrite = undefined;
  }
}
function changeCart(id, delta) {
  return updateBasket({action:'change',variant:id,delta});
}
// A quick tap on View cart or Checkout must not cancel an in-flight write.
document.addEventListener('click', async event => {
  const link = event.target.closest('a[href="/cart"],a[href="/checkout"]');
  if (!link || !basketWrite || event.defaultPrevented) return;
  event.preventDefault();
  try {
    await basketWrite;
    location.assign(link.href);
  } catch { /* The action that started the update displays the error. */ }
});
function shopLabels(doc = document) {
  const labels = JSON.parse(doc.body.dataset.labels || '{}');
  return Object.fromEntries(Object.entries(labels).map(([key, value]) => [key, escape(value)]));
}
const shopWords = shopLabels();
function card(product, words = shopWords) {
  const [first] = product.variants;
  const inStock = product.variants.some(variant => variant.stock > 0);
  const href = '/products/' + encodeURIComponent(product.id);
  const name = escape(product.name);
  const hasOptions = product.variants.length > 1;
  let action = '<span>' + (product.variants.some(v=>v.blocked)?'Pending approval':words.sold) + '</span>';
  if (inStock) {
    action = hasOptions
      ? `<a class="secondary" href="${href}" aria-label="${words.options} for ${name}">${words.options}</a>`
      : `<button type="button" data-add="${escape(first.id)}" aria-label="${words.add}: ${name}">${words.add}</button>`;
  }
  return `
    <article class="card">
      <a class="card-link" href="${href}">
        <span class="photo">
          <img src="${escape(product.image)}" alt="">
          <span aria-hidden="true">${escape(product.series)}</span>
        </span>
        <span class="card-name">${name}</span>
      </a>
      <div class="card-body">
        ${stars(product)}
        <div class="card-bottom">
          <strong>${first?.was>product.price&&!hasOptions?'<s>'+money(first.was)+'</s> ':''}${hasOptions ? 'From ' : ''}${money(product.price)}</strong>
          ${action}
        </div>
      </div>
    </article>`;
}
const crumb = (label = 'Shop') => '<p class="crumb"><a href="/">Home</a> / ' + escape(label) + '</p>';
const routeForm = (type, controls, label) => '<form method="post" class="panel-form" data-route-form="' + type + '">' +
  controls + '<button class="button">' + label + '</button><output class="error" role="status"></output></form>';

function productMedia(item) {
  return [item.cover || {id:'main', url:item.image, label:'Product photo'}, ...(item.gallery || [])];
}

function productPrice(option) {
  const before = option.was > option.price ? '<s>' + money(option.was) + '</s> Now ' : '';
  return before + money(option.price);
}

function productDetail(item, words = shopWords) {
  const gallery = productMedia(item);
  const available = item.variants.find(option => option.stock > 0);
  const single = gallery.length === 1 ? ' hidden' : '';
  return crumb(item.category) + '<div class="shop-columns product-columns"><section class="shop-box" aria-label="Product gallery">' +
    '<div class="gallery-view"><div class="gallery-stage">' +
    '<img class="shop-photo" id="main-photo" src="' + escape(item.image) + '" alt="' + escape(item.name) + '">' +
    '</div><div class="gallery-tools">' +
    '<button type="button" data-step="-1" aria-label="Previous media"' + single + '>‹</button>' +
    '<span role="status"' + single + '>1 / ' + gallery.length + '</span>' +
    '<button type="button" data-step="1" aria-label="Next media"' + single + '>›</button>' +
    '<button type="button" data-zoom hidden>Zoom in</button>' +
    '<button type="button" data-expand>Full screen</button></div>' +
    '<div class="gallery-buttons"' + single + '>' + gallery.map((entry,index) =>
      '<button type="button" data-media="' + index + '" aria-label="' + (entry.video ? 'Play video: ' : '') + escape(entry.label) +
      '" aria-pressed="' + (index === 0) + '"><img src="' + escape(entry.url) + '" alt="">' +
      (entry.video ? '<span aria-hidden="true">▶</span>' : '') + '</button>').join('') + '</div></div></section>' +
    '<section class="shop-box"><p class="eyebrow">' + escape(item.series) + '</p><h1>' + escape(item.name) + '</h1>' +
    (available ? '<p class="product-price" aria-live="polite">' + productPrice(available) + '</p>' : '') +
    '<p>' + escape(item.description) + '</p>' +
    productNotices(offers(item)) + stars(item) + (available ? routeForm('add',
      '<label' + (item.variants.length === 1 ? ' hidden' : '') + '>Option<select class="field" name="variant">' + offers(item).map(variant => '<option value="' +
      escape(variant.id) + '"' + (variant.stock ? '' : ' disabled') + '>' + escape([variant.label,variant.colour,variant.size].filter(Boolean).join(' · ')) + ' · ' +
      money(variant.price) + ' · ' + (variant.stock ? variant.stock + ' available' : words.sold) + '</option>').join('') +
      '</select></label><label class="quantity-field">Quantity<input name="quantity" type="number" inputmode="numeric" min="1" max="' + Math.min(20,available.stock) + '" value="1" required></label>', words.add) : '<p>' + money(item.price) + ' · ' + (item.variants.some(v=>v.blocked)?'Pending approval':words.sold) + '</p>') +
    '<div class="shopping-promises"><span>Order tracking</span><span>' + (config.demo ? 'Demo checkout' : 'Hosted payment') + '</span><span>Customer support</span></div>' +
    '<p><a href="/cart">' + words.viewCart + ' →</a></p>' +
    '<details class="item-info" open><summary>Product details</summary><p>' + escape(item.feature) + '</p></details>' +
    '<details class="item-info"><summary>Delivery &amp; returns</summary><p>' + (item.variants.some(variant => variant.mcf) ?
      'Amazon Standard is available for eligible options. Review your delivery fee and dates at checkout.' :
      usStore ? 'US delivery options and rates are calculated at checkout.' : 'Australian parcel delivery. Local employee delivery depends on your postcode.') + '</p><button type="button" class="name" data-view="returns">Request a return</button></details></section></div>';
}
function renderProducts(doc = document, entries = products) {
  const words = shopLabels(doc);
  const categories = [...new Set(entries.map(p => p.category))];
  const sample = doc.body.hasAttribute('data-sample');
  for (const grid of doc.querySelectorAll('[data-product-grid]')) {
    const section = grid.closest('.catalog');
    const filter = section?.dataset.category || 'All';
    grid.innerHTML = entries.filter(product => filter === 'All' || product.category === filter).map(p => card(p, words)).join('') ||
      '<p>' + words.emptyCatalog + '</p>';
    const filters = section?.querySelector('.filters');
    if (!filters) continue;
    if (!filters.childElementCount) filters.innerHTML = ['All', ...categories].map(category =>
      `<button type="button" data-filter="${escape(category)}">${escape(category === 'All' ? (sample ? 'All gear' : 'All products') : sample && category === 'Darts & Gear' ? 'Darts & gear' : category)}</button>`).join('');
    filters.querySelectorAll('button').forEach(button => {
      button.classList.toggle('selected', button.dataset.filter === filter);
      button.setAttribute('aria-pressed', String(button.dataset.filter === filter));
    });
  }
  for (const slot of doc.querySelectorAll('[data-featured],[data-example-product]')) {
    const id = slot.dataset.featured || slot.dataset.exampleProduct;
    const product = id ? entries.find(p => p.id === id) : entries[0];
    slot.innerHTML = product ? (slot.dataset.featured ? card(product, words) : productDetail(product, words)) : '<p>Product unavailable</p>';
  }
}

function setupRotations(doc) {
  const win = doc.defaultView;
  for (const group of doc.querySelectorAll('[data-cycle]')) {
    const slides = [...group.querySelectorAll('[data-slide]')];
    const seconds = Number(group.dataset.cycle);
    const pause = group.querySelector('[data-step="pause"]');
    let current = 0, paused = win.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const display = () => {
      slides.forEach((slide, i) => { slide.hidden = i !== current; });
      if (pause) pause.textContent = paused ? 'Play' : 'Pause';
    };
    const move = delta => {
      current = (current + delta + slides.length) % slides.length;
      display();
    };
    group.addEventListener('click', event => {
      const step = event.target.dataset.step;
      if (!step) return;
      if (step === 'pause') { paused = !paused; display(); }
      else move(Number(step));
    });
    if (seconds) win.setInterval(() => {
      if (!paused && !doc.hidden && !group.matches(':hover,:focus-within')) move(1);
    }, seconds * 1000);
    display();
  }
  doc.querySelector('[data-dismiss]')?.addEventListener('click', e => { e.target.closest('.bulletin').hidden = true; });
}
setupRotations(document);
document.addEventListener('keydown', event => {
  const drawer = document.querySelector('.compact-menu[open]');
  if (drawer && event.key === 'Escape') {
    drawer.open = false;
    drawer.querySelector('summary').focus();
  }
});
document.addEventListener('click', event => {
  const drawer = document.querySelector('.compact-menu[open]');
  if (drawer && (!drawer.contains(event.target) || event.target.closest('a,button'))) drawer.open = false;
});
const cartLines = () => availableOffers().filter(product => cart[product.id]);
const cartTotal = () => cartLines().reduce((sum, product) => sum + cart[product.id] * product.price, 0);
function cartView() {
  const lines = cartLines();
  if (!lines.length) return show('Your cart', cartAlert() + '<p>' + shopWords.empty + '</p><button class="button" data-view="browse">' + shopWords.continue + '</button>');
  show('Your cart', cartAlert() + lines.map(product => '<div class="entry row spread"><div><b>' + escape(product.name) + '</b><p>' +
    money(product.price) + ' each</p></div><div class="row"><button class="secondary" aria-label="Decrease quantity" data-qty="-' +
    escape(product.id) + '">−</button><strong>' + cart[product.id] + '</strong><button class="secondary" aria-label="Increase quantity" data-qty="+' +
    escape(product.id) + '">+</button></div></div>').join('') + '<p><strong>Subtotal ' + money(cartTotal()) +
    '</strong></p><button class="button" data-view="checkout">' + shopWords.checkout + ' →</button>');
}
async function checkoutView() {
  await loadCatalog();
  if (!cartLines().length) return cartView();
  if (usStore || cartLines().some(item => item.mcf)) return location.assign('/checkout');
  const { user } = await api('me');
  show('Checkout', '<p><b>Subtotal ' + money(cartTotal()) + ' AUD</b></p>' +
    (config.demo ? '<p class="muted">Demo checkout. Use fictional details and an email ending in .test.</p>' : '') +
    form('checkout', input('Full name', 'name', 'text', 'autocomplete="name"') +
    input('Email', 'email', 'email', 'autocomplete="email" value="' + escape(user?.role === 'customer' ? user.email : '') + '"') +
    input('Street address, suburb and state', 'address', 'text', 'autocomplete="street-address"') +
    input('Postcode', 'postcode', 'text', 'inputmode="numeric" pattern="[0-9]{4}" autocomplete="postal-code"') +
    '<label>Delivery method<select name="method"><option value="parcel">Parcel delivery ' + (cartTotal() >= 10000 ? '(free)' : '($9.95)') +
    '</option><option value="local">Local employee delivery ' + (cartTotal() >= 10000 ? '(free)' : '($5.95)') + '</option></select></label>' +
    (config.demo ? '<label>Discount code (optional)<input name="coupon" maxlength="24"></label>' : '') +
    '<small>Local postcodes ' + escape(config.postcodes.join(', ')) + '</small>', config.demo ? 'Open demo payment' : 'Continue to Stripe'));
}
function shipmentDetails(shipments = []) {
  return shipments.map(shipment => '<div class="entry"><b>Shipment · ' + escape(shipment.state) + '</b>' +
    shipment.items.map(item => '<div>Item ' + escape(item.line) + ' × ' + escape(item.qty) +
      (item.package ? ' · Package ' + escape(item.package) : '') + '</div>').join('') +
    shipment.packages.map(box => '<p>Package ' + escape(box.id) + ' · ' + escape(box.state.replaceAll('_',' ')) +
      '<br>' + escape(box.carrier) + (box.number ? ' · Tracking number <strong>' + escape(box.number) + '</strong>' : '') + '</p>').join('') +
    '</div>').join('');
}
function taxLine(tax) {
  return tax && tax.mode !== 'none' ? '<p>Tax · ' + escape(tax.name) + ' (' + escape(tax.mode) + ') ' +
    money(tax.goods + tax.shipping) + '</p>' : '';
}
function orderDetails(order, staff = false) {
  const items = order.items.map(line => '<div>' + line.qty + ' × ' + escape(line.name) + ' · ' + money(line.price * line.qty) + '</div>').join('');
  return '<div class="entry"><strong>' + escape(order.id) + '</strong><p>Payment <b>' + escape(order.payment) +
    '</b> · Delivery <b>' + escape(order.state) + '</b></p><p>' +
    (order.method === 'mcf' ? 'Amazon MCF' : order.method === 'local' ? 'Local employee delivery' : 'Parcel delivery') +
    '</p>' + items + '<p>Delivery fee ' + money(order.shipping) + ' · Total <strong>' + money(order.total) + ' ' + currencyCode + '</strong></p>' +
    (staff ? '<p>' + escape(order.name) + ' · ' + escape(order.email) + '</p><p>' + escape(order.address) + ' · ' + escape(order.postcode) + '</p>' : '') +
    taxLine(order.tax) +
    (order.documents || []).map(doc => '<p><a class="secondary" download href="/api/invoices/' + doc.id + '.pdf">' +
      (doc.kind === 'INV' ? 'Invoice' : 'Credit note') + ' #' + doc.id + ' · PDF</a></p>').join('') +
    shipmentDetails(order.shipments) + orderUpdates(order) +
    (order.proof ? '<p>Delivery note · ' + escape(order.proof) + '</p>' : '') +
    (order.carrier ? '<p>Carrier and tracking · ' + escape(order.carrier) + '</p>' : '') +
    (order.return_reason ? '<p>Return request · ' + escape(order.return_reason) + '</p>' : '') +
    (order.discount ? '<p>Discount' + (order.discount.code ? ' ' + escape(order.discount.code) : '') +
      ' · −' + money(order.discount.amount) + '</p>' : '') +
    (order.refunded ? '<p>' + (order.payment === 'refund requires attention' ? 'Credit issued, repayment under review ' : 'Refunded ') + money(order.refunded) + '</p>' : '') +
    (staff && order.intent ? '<p class="muted">Transaction ' + escape(order.intent) + '</p>' : '') +
    (staff && order.refund_id ? '<p class="muted">Refund ' + escape(order.refund_id) + '</p>' : '') +
    '<details><summary>Order history</summary><ul>' + order.history.map(event =>
      '<li>' + escape(event.event) + ' · ' + escape(dates.format(new Date(event.created.replace(' ', 'T') + 'Z'))) +
      ' ' + escape(usStore ? config.timezone : 'Sydney time') + '</li>').join('') + '</ul></details></div>';
}
const validTrackingCode = code => typeof code === 'string' && code.length === 32 && /^[A-Za-z0-9_-]+$/.test(code);
function parseTracking(value) {
  const input = value.trim();
  if (validTrackingCode(input)) return input;
  let code;
  try {
    const { searchParams } = new URL(input, location.origin);
    code = searchParams.get('token') || searchParams.get('track');
  } catch {}
  if (validTrackingCode(code)) return code;
  throw new Error('Enter a valid tracking link or code.');
}
const trackingPath = token => '/tracking?token=' + encodeURIComponent(token);
async function track(token, clearPaidCart = false) {
  if (!validTrackingCode(token)) throw new Error('Enter a valid tracking link or code.');
  const order = await api('track?token=' + encodeURIComponent(token));
  currentTrack = token;
  if (clearPaidCart && order.payment === 'paid') { await refreshBasket(); announceBasket(); }
  const link = location.origin + trackingPath(token);
  show('Track your order', orderDetails(order) +
    '<p><label>Private tracking link<input class="field" readonly value="' + escape(link) + '"></label></p>' +
    (order.payment === 'pending' ? '<p>Payment confirmation may take a moment.</p><button class="secondary" data-refresh>Refresh status</button>' : '') +
    (order.payment === 'paid' && order.state === 'delivered' && !order.return_requested ? '<button class="secondary" data-view="returns">Request a return</button>' : ''));
}
async function demoPay(token) {
  if (!config.demo) return;
  const order = await api('track?token=' + encodeURIComponent(token));
  currentTrack = token;
  if (order.payment !== 'pending') return track(token, true);
  show('Demo payment', orderDetails(order) + '<p>Choose an outcome to test. No card or bank details are needed.</p>' +
    '<form class="panel-form" data-form="demo-pay"><div class="row">' +
    '<button class="button" name="outcome" value="approve">Simulate payment</button>' +
    '<button class="secondary" name="outcome" value="decline">Simulate decline</button>' +
    '<button class="secondary" name="outcome" value="cancel">Cancel payment</button></div>' +
    '<output class="error" role="status"></output></form>');
}
function showAccount(title, html) {
  const core = location.pathname === '/account' && document.querySelector('#commerce');
  if (!core) return show(title, html);
  if (dialog.open) dialog.close();
  const heading = core.parentElement.dataset.title || 'Your account';
  core.innerHTML = '<h1>' + escape(heading) + '</h1><section class="shop-box account-content">' +
    (title === 'Your account' ? '' : '<h2>' + escape(title) + '</h2>') + html + '</section>';
}
function renderAuth(target) {
  const staff = target === 'staff';
  const signup = !staff && config.demo && authMode === 'signup';
  const mode = signup ? 'signup' : 'login';
  (staff ? show : showAccount)(staff ? 'Staff sign-in' : 'Your account',
    (staff && config.demo && !config.restored_demo ? '<p class="muted">Demo dispatcher <b>dispatch@foamfield.test</b> / <b>demo-dispatch</b><br>Demo driver <b>driver@foamfield.test</b> / <b>demo-driver</b></p>' : '') +
    (signup ? '<p>Use the fictional email and private invitation from the demo operator. Choose a password for this demo.</p>' : '') +
    form(mode, input('Email', 'email', 'email', 'autocomplete="username"') +
      input('Password', 'password', 'password', signup ? 'autocomplete="new-password"' : 'autocomplete="current-password"') +
      (staff ? '<label>Authenticator code (if enabled)<input name="otp" inputmode="numeric" autocomplete="one-time-code" maxlength="6"></label>' : '') +
      (signup ? input('Private invitation', 'invite', 'password', 'autocomplete="off"') : ''),
      signup ? 'Create account' : 'Sign in') +
    (!config.restored_demo && !signup ? '<p class="row">' + (!staff ? '<button class="secondary" data-view="verify">Register by email</button>' : '') +
      '<button class="secondary" data-view="reset">Forgot password?</button></p>' : '') +
    (!staff && config.demo ? '<p><button class="secondary" data-auth>' + (signup ? 'Sign in instead' : 'Create an account') + '</button></p>' : ''));
}
function staffActions(order, role, drivers) {
  const fields = [];
  const admin = role === 'admin';
  const action = (id, label, controls = '') => form('staff-action',
    '<input type="hidden" name="id" value="' + escape(order.id) + '"><input type="hidden" name="action" value="' + id + '">' + controls, label);
  if (order.method === 'mcf') {
    const refundable = order.shortfall?.length || ['cancelled', 'unfulfillable'].includes(order.state) ||
      (order.state === 'delivered' && order.return_reason);
    return admin && refundable && ['paid','refund pending','refund failed'].includes(order.payment)
      ? action('refund', order.payment === 'refund pending' ? 'Refresh refund status' : 'Confirm full refund')
      : '<p>Manage shipments in <a href="/admin?section=mcf">Amazon MCF</a>.</p>';
  }
  if (order.held) fields.push('<p>Payment under review. Dispatch is on hold.</p>');
  if (order.stopSale) fields.push('<p>Dispatch stopped. Check archived products and SKU approvals.</p>');
  if (order.payment === 'paid' && !order.held && !order.stopSale) {
    if (admin && order.state === 'processing') fields.push(action('prepare', 'Mark prepared'));
    if (admin && order.method === 'local' && ['processing', 'prepared', 'assigned', 'delivery failed'].includes(order.state) && drivers.length) {
      fields.push(action('assign', 'Assign delivery', '<label>Employee<select name="employee">' + drivers.map(driver =>
        '<option value="' + driver.id + '"' + (order.assigned === driver.id ? ' selected' : '') + '>' + escape(driver.email) +
        '</option>').join('') + '</select></label>'));
    }
    if (order.state === 'assigned') fields.push(action('out', 'Mark out for delivery'));
    if (order.state === 'out for delivery') {
      fields.push(action('deliver', 'Record delivery', input('Proof of delivery or receipt reference', 'detail')));
      fields.push(action('failed', 'Record failed attempt', input('Reason', 'detail')));
    }
    if (admin && order.method === 'parcel' && ['processing','prepared'].includes(order.state)) fields.push(action('ship', 'Mark shipped', input('Carrier and tracking number', 'detail')));
    if (admin && order.method === 'parcel' && order.state === 'shipped') fields.push(action('parcel_delivered', 'Mark delivered'));
  }
  if (admin && ['paid', 'refund pending', 'refund failed'].includes(order.payment) &&
    (order.return_reason || ['processing', 'prepared', 'assigned', 'delivery failed','cancelled'].includes(order.state))) {
    fields.push(action('refund', order.payment === 'refund pending' ? 'Refresh refund status' : 'Confirm full refund'));
  }
  return fields.join('');
}
function deliveryDetails(order) {
  return '<div class="entry"><strong>' + escape(order.id) + '</strong><p>Delivery <b>' + escape(order.state) +
    '</b></p><p>' + escape(order.name) + '</p><p>' + escape(order.address) + ' · ' + escape(order.postcode) +
    '</p>' + order.items.map(line => '<div>' + escape(line.qty) + ' × ' + escape(line.name) + '</div>').join('') + '</div>';
}
async function account(target) {
  const { user } = await api('me');
  if (!user) return renderAuth(target);
  if(user.role==='staff') return location.assign('/admin');
  const { orders, drivers, requests } = await api('orders');
  const staff = user.role !== 'customer';
  if (target === 'staff' && !staff) {
    return show('Staff portal', '<p>Sign in with a dispatcher or driver account.</p><button class="secondary" data-logout>Sign out</button>');
  }
  (target === 'staff' ? show : showAccount)(staff ? (user.role === 'admin' ? 'Dispatch desk' : 'My deliveries') : 'Your orders',
    '<div class="row spread entry"><span>' + escape(user.email) + '</span><button class="secondary" data-logout>Sign out</button></div>' +
    (user.role === 'admin' ? '<p class="row"><button class="button" data-view="manage-catalog">Manage products</button>' +
      '<button class="secondary" data-view="manage-locations">Manage store locations</button></p>' : '') +
    (staff ? '<button class="secondary" data-view="tasks">My tasks</button>' : '') +
    (!staff ? '<button class="secondary" data-view="profile">Profile & privacy</button>' : '') +
    (!staff ? '<details><summary>Claim guest order</summary><p>Use the order number and private code from your payment receipt within 30 days. Sign in with the same email used at checkout.</p>' +
      form('claim-order', input('Order number','order') + input('Receipt code','code','text','autocomplete="off"'), 'Add to my orders') + '</details>' : '') +
    (!staff ? await accountTools() : '') +
    (orders.length ? orders.map(order => '<section class="entry">' +
      (user.role === 'driver' ? deliveryDetails(order) : orderDetails(order, staff)) +
      (staff ? staffActions(order, user.role, drivers) :
        '<button class="secondary" data-track="' + escape(order.tracking) + '">Track order</button>' + orderHelp(order)) + '</section>').join('') : '<p>No orders yet.</p>') +
    (user.role === 'admin' && requests.length ? '<h3>Customer and partner requests</h3>' + requests.map(ticket =>
      '<div class="entry"><b>' + escape(ticket.id) + ' · ' + escape(ticket.kind) + '</b><p>' + escape(ticket.email) +
      '</p><p>' + escape(ticket.detail) + '</p>' + form('request-status',
        '<input type="hidden" name="id" value="' + escape(ticket.id) + '"><label>Status<select name="status">' +
        ['New', 'In review', 'Closed'].map(status => '<option' + (status === ticket.status ? ' selected' : '') + '>' +
          status + '</option>').join('') + '</select></label>', 'Update status') + '</div>').join('') : ''));
}

async function manageProducts() {
  const { products: entries } = await api('manage-catalog');
  show('Manage products', '<div class="entry row spread"><button class="button" data-edit-product="">Add product</button>' +
    '<button class="secondary" data-view="staff">Back to dispatch</button></div>' +
    entries.map(item => '<div class="entry row spread"><div><b>' + escape(item.name) + '</b><p>' +
      money(item.price) + ' · ' + (item.active ? 'Listed' : 'Archived') + '</p></div>' +
      '<div class="row"><button class="secondary" data-edit-product="' + escape(item.id) + '">Edit</button>' +
      '<button class="secondary" data-catalog-id="' + escape(item.id) + '" data-catalog-action="' +
      (item.active ? 'archive">Remove from shop' : 'restore">Restore') + '</button></div></div>').join(''));
}

async function editProduct(id) {
  const { products: entries } = await api('manage-catalog');
  const item = entries.find(product => product.id === id);
  const value = key => 'value="' + escape(item?.[key]) + '"';
  show(item ? 'Edit product' : 'Add product',
    (item ? '<img class="detail-image" src="' + escape(productMedia(item).find(m => m.id === 'main').url) + '" alt="Original product photo">' : '') +
    form('save-product', '<input type="hidden" name="id" value="' + escape(id) + '">' +
      input('Product name', 'name', 'text', value('name') + ' maxlength="160"') +
      input('Category', 'category', 'text', value('category') + ' maxlength="60" list="product-categories" placeholder="Choose or type a category"') +
      '<datalist id="product-categories">' + [...new Set(entries.map(p => p.category))].sort().map(category =>
        '<option value="' + escape(category) + '"></option>').join('') + '</datalist>' +
      input('Series', 'series', 'text', value('series') + ' maxlength="40"') +
      input('Price (' + currencyCode + ')', 'price', 'number', 'min="0.01" max="9999.99" step="0.01" value="' +
        (item ? ((item.variants.find(variant => variant.id === item.id)?.price ?? item.price) / 100).toFixed(2) : '') + '"') +
      input('Key feature', 'feature', 'text', value('feature') + ' maxlength="100"') +
      '<label>Description<textarea name="description" required maxlength="2000">' +
      escape(item?.description) + '</textarea></label>' +
      '<label><input type="checkbox" name="draft"> Save privately as a draft</label>' +
      '<label>' + (item ? (item.cover?.id !== 'main' ? 'Replace original photo (gallery cover stays selected)' : 'Replace photo (optional)') : 'Product photo') +
      '<input type="file" name="photo" accept="image/jpeg,image/png,image/webp"' + (item ? '' : ' required') +
      '></label><small>JPG, PNG or WebP, up to 5 MB.</small>', 'Save product') +
    '<p><button class="secondary" data-view="manage-catalog">Back to products</button></p>');
}

function encodePhoto(file, video = false) {
  if (file.size > (video ? 32 : 5) * 1024 * 1024) throw new Error(video ? 'MP4 must be at most 32 MB.' : 'Photo must be at most 5 MB.');
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(',')[1]);
    reader.onerror = () => reject(new Error('Could not read the file.'));
    reader.readAsDataURL(file);
  });
}
const information = {
  workshops: ['Play workshops', `
    <p>Request a workshop or apply to host one.</p>
    <div class="row">
      <button type="button" class="button" data-view="workshop">Request a workshop</button>
      <button type="button" class="secondary" data-view="host">Apply to host</button>
    </div>`],
  partners: ['Retail and affiliate partners', `
    <p>Choose a retail or affiliate inquiry.</p>
    <div class="row">
      <button type="button" class="button" data-view="dealer">Retail partner inquiry</button>
      <button type="button" class="secondary" data-view="affiliate">Affiliate inquiry</button>
    </div>`],
};
function showPrivacy() {
  const days = count => `${count} ${count === 1 ? 'day' : 'days'}`;
  const retention = config.demo ? `<p>
    Use fictional details and an email ending in .test. Newsletter signups are saved locally without sending email.
  </p><p>
    The demo removes expired sessions and invitations during cleanup. Support inquiries and their status records
    are eligible for cleanup ${days(config.retention_days.support)} from submission, including open inquiries.
    Newsletter records are eligible ${days(config.retention_days.newsletter)} from signup, or from upgrade when an
    older record has no signup date. Cleanup runs periodically while the demo is running and again at startup.
    You can delete a customer profile and its saved addresses. Order records, invoices and other inquiries
    remain available for separate review. Backups are managed separately.
  </p>` : '<p>Our payment provider hosts card entry and receives the receipt email at checkout. We use a mail provider for account links, order updates and confirmed subscriptions. Unsubscribe using a campaign link or delete your profile under Profile & privacy. Orders, invoices and support records are retained separately.</p>';
  show(config.demo?'Privacy in the preview':'Account data and privacy', `
    ${usStore ? '<p>When an age confirmation is required we record the confirmed age threshold with your order. We do not ask for a birth date.</p>' : ''}<p>
    ${escape(siteName)} stores account emails, password hashes, order and delivery details, newsletter emails,
    and inquiry emails and messages in its local database. Staff can review inquiries.
  </p>` + retention + `<p>
    We store your cart on our server. A cookie identifies a guest cart for up to 30 days. When you sign in,
    we combine it with the cart on your account so you can shop across devices. We remove cart items after
    30 days without a change during routine cleanup. We keep saved products, stock alerts and reminder preferences
    with your account. This tab stores recently viewed product IDs until you sign out or close the tab.
  </p><p>
    A separate cookie keeps you signed in for up to 24 hours. Anyone with a tracking link can see order
    status, items, totals and the event timeline. Sign in to the account used for checkout to see recorded delivery details.
  </p><p>If the store uses Shippo, we send the recipient’s name and delivery address, plus parcel details,
    to request rates and arrange shipping or returns. When you choose Amazon delivery, the store uses your name, delivery address and selected items
    for Amazon delivery estimates and fulfilment. Shipment updates may be emailed to the checkout address.
    Opening Directions sends the listed store address and postal code to Google Maps.</p>`);
}
const inquiries = {
  support: ['Contact the shop', 'How can we help?', 'Send request'],
  register: ['Register a product', 'Product name and order number', 'Register product'],
  warranty: ['Request warranty help', 'Order number, product name and issue', 'Send warranty request'],
  workshop: ['Request a workshop', 'City, group size and preferred dates', 'Send workshop request'],
  host: ['Apply to host', 'Your organisation, location and experience', 'Send application'],
  dealer: ['Retail partner inquiry', 'Your business, location and products of interest', 'Send inquiry'],
  affiliate: ['Affiliate inquiry', 'Your website or channel and audience', 'Send inquiry']
};
async function storeLocations(manage) {
  const { locations } = await api('locations');
  const listing = places => places.length ? places.map(place => '<article class="entry"><b>' + escape(place.name) +
    '</b><p>' + escape(place.address) + ' · ' + escape(place.postcode) + '</p><p>' + escape(place.hours) +
    '</p><a href="https://www.google.com/maps/search/?api=1&amp;query=' +
    encodeURIComponent(place.address + ' ' + place.postcode + (usStore ? ' United States' : ' Australia')) + '" target="_blank" rel="noopener noreferrer">Directions ↗</a>' +
    (manage ? '<p class="row"><button class="secondary" data-location-edit="' + escape(place.id) + '">Edit location</button>' +
      '<button class="secondary" data-location-remove="' + escape(place.id) + '">Remove location</button></p>' : '') + '</article>').join('') :
    '<p>No stores found. You can still check parcel and local delivery options online.</p>';
  show(manage ? 'Manage store locations' : 'Find a store',
    (manage ? '<p class="row"><button class="button" data-location-edit="">Add location</button><button class="secondary" data-view="staff">Back to dispatch</button></p>' :
      '<label>' + (usStore ? 'Search by ZIP code or city' : 'Search by postcode or suburb') + '<input class="field" id="location-search" type="search"></label>') +
    '<div id="location-results">' + listing(locations) + '</div>');
  document.querySelector('#location-search')?.addEventListener('input', event => {
    const term = event.target.value.trim().toLowerCase();
    document.querySelector('#location-results').innerHTML = listing(locations.filter(place =>
      [place.postcode, place.address, place.name].some(value => value.toLowerCase().includes(term))));
  });
}
async function editLocation(id) {
  const { locations } = await api('locations');
  const place = locations.find(item => item.id === id);
  const fieldValue = key => 'value="' + escape(place?.[key]) + '"';
  show(place ? 'Edit location' : 'Add location', '<p>Store name, address, postal code and hours are public. Use a business location.</p>' + form('manage-locations',
    '<input type="hidden" name="id" value="' + escape(id) + '">' +
    input('Store name', 'name', 'text', fieldValue('name')) + input(usStore ? 'Address, city and state' : 'Address and suburb', 'address', 'text', fieldValue('address')) +
    input(usStore ? 'ZIP code' : 'Postcode', 'postcode', 'text', fieldValue('postcode') + (usStore ? ' pattern="[0-9]{5}(-[0-9]{4})?"' : ' inputmode="numeric" pattern="[0-9]{4}"')) +
    input('Opening hours', 'hours', 'text', fieldValue('hours')), 'Save location') +
    '<p><button class="secondary" data-view="manage-locations">Back to locations</button></p>');
}
async function view(name) {
  if (information[name]) return show(...information[name]);
  if (inquiries[name]) {
    const [title, label, submit] = inquiries[name];
    return show(title, '<p>Staff can review your email and message. ' + (config.demo ? 'In the demo, use a fictional .test email and fictional details. ' : '') + 'Leave passwords and payment details out of your message.</p>' +
      form(name, input('Email', 'email', 'email') + '<label>' + label +
      '<textarea required maxlength="1000" name="detail"></textarea></label>', submit));
  }
  switch (name) {
    case 'reset': case 'verify':
      return show(name === 'verify' ? 'Register by email' : 'Password recovery',
        (config.demo ? '<p>Use a fictional .test address. Ask the local operator for the mock email.</p>' : '') +
        form('access', hiddenAction(name) + input('Email','email','email'),'Send link'));
    case 'profile': return profilePage();
    case 'tasks': return taskPage();
    case 'browse': dialog.close(); location.assign(document.querySelector('#shop') ? '/#shop' : '/collections'); return;
    case 'cart': await loadCatalog(); return cartView();
    case 'manage-catalog': return manageProducts();
    case 'locations': case 'manage-locations': return storeLocations(name === 'manage-locations');
    case 'gift':
      await loadCatalog();
      return show('Gift guide', '<p>Browse products by price.</p>' +
        products.slice().sort((a, b) => a.price - b.price).map(product => '<div class="entry row spread"><button class="name" data-product="' +
          escape(product.id) + '">' + escape(product.name) + '</button><b>' + money(product.price) + '</b></div>').join(''));
    case 'checkout': return checkoutView();
    case 'account-page': location.assign('/account'); return;
    case 'account': case 'staff': return account(name);
    case 'privacy':
      if (!config.products) await loadCatalog();
      return showPrivacy();
    case 'track':
      return show('Track your order', '<p>Enter the private tracking link or code from your order confirmation.</p>' +
        form('track', input('Tracking link or code', 'token'), 'Track order'));
    case 'shipping':
      if (!config.postcodes) await loadCatalog();
      if (usStore) return show('US delivery',
        '<p>Enter your state and ZIP code at checkout for eligible services. Free delivery thresholds apply before discounts.</p>' +
        config.zones.map(z => '<div class="entry"><b>' + escape(z.name) + '</b> · ' +
          (z.method === 'mcf' ? 'Amazon Standard · quoted at checkout for eligible items' :
            (z.method === 'local' ? 'Local delivery' : 'Parcel') + ' · ' + money(z.fee) + (z.threshold == null ? '' : ' · Free from ' + money(z.threshold))) +
          '<p>' + escape(z.states.split(',').join(', ')) + (z.low ? ' · ZIP ' + escape(z.low + '–' + z.high) : '') + '</p></div>').join(''));
      return show('Shipping & local delivery',
        (config.demo ? '<p>These are sample delivery options and prices for the demo.</p>' : '') +
        '<p>Choose parcel shipping or employee delivery at checkout. Dispatch assigns eligible local orders to a driver. ' +
        'Shipment status appears after staff record the shipment.</p><p>Delivery costs $5.95 locally or $9.95 by parcel. ' +
        'Local and parcel delivery are free on orders of $100 or more. For eligible products, Amazon Standard has a separate fee shown at checkout.</p>' +
        form('postcode', input('Check your postcode', 'postcode', 'text', 'inputmode="numeric" pattern="[0-9]{4}"'), 'Check local delivery') +
        '<p><a class="secondary" href="/tracking">Track an order</a></p>');
    case 'returns':
      return show('Request a return', '<p>Use the private tracking link for your delivered order. The dispatch team reviews the request and records any refund.</p>' +
        form('return', input('Tracking link or code', 'token', 'text', 'value="' + escape(currentTrack) + '"') +
          '<label>Reason<textarea required maxlength="500" name="reason"></textarea></label>', 'Submit request'));
    case 'compare':
      if (!config.products) await loadCatalog();
      return show(sampleTheme ? 'Compare blasters' : 'Compare products', `
        <table class="compare">
          <thead>
            <tr><th scope="col">Product</th><th scope="col">Feature</th><th scope="col">Price</th></tr>
          </thead>
          <tbody>${products.filter(item => !sampleTheme || item.category === 'Blasters').map(item => `
            <tr>
              <th scope="row"><a class="name" href="/products/${encodeURIComponent(item.id)}">${escape(item.name)}</a></th>
              <td>${escape(item.feature)}</td>
              <td>${money(item.price)}</td>
            </tr>`).join('')}
          </tbody>
        </table>`);
  }
}
document.addEventListener('click', async event => {
  const button = event.target.closest('button');
  if (!button) return;
  const data = button.dataset;
  try {
    if (button.id === 'close') return dialog.close();
    if (data.filter) { button.closest('.catalog').dataset.category = data.filter; return renderProducts(); }
    if (data.view) return await view(data.view);
    if ('editProduct' in data) return await editProduct(data.editProduct);
    if ('locationEdit' in data) return await editLocation(data.locationEdit);
    if (data.locationRemove) {
      if (!window.confirm('Remove this store from the locator?')) return;
      await api('manage-locations', { action: 'remove', id: data.locationRemove });
      return await storeLocations(true);
    }
    if (data.catalogAction) {
      button.disabled = true;
      await api('manage-catalog', { action: data.catalogAction, id: data.catalogId });
      await loadCatalog();
      return await manageProducts();
    }
    if (data.product) return location.assign('/products/' + encodeURIComponent(data.product));
    if (data.add) { toast(await changeCart(data.add, 1) ? 'Added to your cart' : 'No more units available'); return; }
    if (data.qty) { await changeCart(data.qty.slice(1), data.qty[0] === '+' ? 1 : -1); return cartView(); }
    if ('auth' in data) { authMode = authMode === 'signup' ? 'login' : 'signup'; return renderAuth('account'); }
    if ('logout' in data) { await api('logout', {}); return clearPrivateView(); }
    if (data.track) return location.assign(trackingPath(data.track));
    if ('refresh' in data) return await track(currentTrack, query.has('track'));
  } catch (error) { show('Something went wrong', '<p class="error">' + escape(error.message) + '</p>'); }
});
document.addEventListener('submit', async event => {
  const target = event.target;
  const kind = target.dataset.form || (target.id === 'subscribe' ? 'subscribe' : '');
  if (!kind) return;
  event.preventDefault();
  const data = Object.fromEntries(new FormData(target));
  const submit = event.submitter || target.querySelector('button[type="submit"],button');
  const buttons = Array.from(target.querySelectorAll('button'));
  const output = target.querySelector('output');
  buttons.forEach(button => { button.disabled = true; });
  output.textContent = '';
  try {
    if (kind === 'newsletter') {
      await api(kind,data);
      show('Newsletter','<p>' + (data.action==='confirm' ? 'Subscription confirmed.' : 'Unsubscribed.') + '</p>');
    } else if (kind === 'tasks') {
      await taskPage(data);
    } else if (kind === 'claim-order') {
      await api('profile', {...data,action:'claim'});
      await account('account');
    } else if (kind === 'profile') {
      if (['delete','remove'].includes(data.action) && !confirm('Permanently remove this ' + (data.action === 'delete' ? 'account' : 'address') + '?')) return;
      await api(kind,data);
      if (data.action === 'delete') return clearPrivateView();
      else await profilePage();
    } else if (kind === 'access') {
      await api(kind,data);
      show('Check your email','<p>If eligible, you’ll receive a single-use link valid for 30 minutes.</p>');
    } else if (kind === 'password') {
      await api(kind,data);
      authMode = 'login';
      renderAuth('account');
      toast('Password saved. Sign in to continue.');
    } else if (kind === 'case' || kind === 'shopping') {
      if (data.action==='cancel' && !confirm('Cancel this order and request a refund review?')) return;
      const result=await api(kind==='case'?'cases':'shopping',data);
      if (['review','watch','wish'].includes(data.action)) {
        if(data.action==='review'){output.classList.remove('error');output.textContent='Thank you. Your review is awaiting moderation.';return;}
        return location.reload();
      }
      await account('account');
      toast(result.reference?'Request '+result.reference:'Saved');
    } else if (kind === 'checkout') {
      const result = await api(kind, { ...data, items: cart });
      location.assign(result.url);
    } else if (kind === 'demo-pay') {
      const outcome = submit.value || 'approve';
      await api(kind, { token: currentTrack, outcome });
      if (outcome === 'decline') {
        output.textContent = 'Test payment declined. You can retry or cancel.';
      } else {
        location.replace(outcome === 'cancel' ? '/cart?cancel=1' : '/confirmation?token=' + encodeURIComponent(currentTrack));
      }
    } else if (kind === 'save-product') {
      const photo = data.photo.size ? await encodePhoto(data.photo) : '';
      await api('manage-catalog', { ...data, action: 'save', photo });
      await loadCatalog();
      if (document.querySelector('#admin-root')) dialog.close();
      else await manageProducts();
      toast('Product saved');
    } else if (kind === 'manage-locations' || kind === 'request-status') {
      await api(kind, data);
      if (kind === 'manage-locations') await storeLocations(true);
      else await account('staff');
      toast('Saved');
    } else if (kind === 'track') {
      await track(parseTracking(data.token));
    } else if (kind === 'postcode') {
      output.textContent = config.postcodes.includes(data.postcode) ?
        'Local employee delivery is available.' : 'Parcel delivery is available for this postcode.';
    } else if (kind === 'login' || kind === 'signup') {
      const result = await api(kind, data);
      if(result.role==='staff') return location.assign('/admin');
      if (location.pathname === '/account' || (result.role === 'customer' && location.pathname === '/checkout')) location.reload();
      else { await refreshBasket(); await account(result.role === 'customer' ? 'account' : 'staff'); }
    } else if (kind === 'staff-action') {
      if (data.action === 'refund' && submit.textContent !== 'Refresh refund status' &&
          !window.confirm('Issue a full refund for ' + data.id + '?')) return;
      await api('fulfillment', data);
      if (document.querySelector('#admin-root')) document.dispatchEvent(new Event('order-updated'));
      else await account('staff');
      toast('Order updated');
    } else if (kind === 'return') {
      const token = parseTracking(data.token);
      await api(kind, { ...data, token });
      if (location.pathname === '/tracking') location.reload();
      else await track(token);
    } else if (kind === 'subscribe') {
      await api(kind, data);
      target.reset();
      output.textContent = config.demo ? 'Demo signup saved.' : 'Check your email to confirm your subscription.';
    } else {
      const result = await api(kind, data);
      show('Request received', '<p>Your reference is <b>' + escape(result.id) + '</b>.</p>');
    }
  } catch (error) { output.textContent = error.message; }
  finally { buttons.forEach(button => { button.disabled = false; }); }
});
async function loadCatalog() {
  applySettings(await api('catalog'));
  products = config.products;
  if (!document.querySelector('#admin-root')) await refreshBasket();
  renderProducts();
}
(async () => {
  if (document.querySelector('#admin-root, .shop-page')) return;
  try {
    await loadCatalog();
    window.addEventListener('hashchange', openEmailLink);
    if (openEmailLink()) return;
    if (location.hash === '#staff') return await account('staff');
    if (query.has('demo')) await demoPay(query.get('demo'));
    if (query.has('track')) await track(query.get('track'), true);
    if (query.has('cancel')) {
      toast('Checkout cancelled. Your cart is saved.');
    }
  } catch (error) { toast(error.message); }
})();

function hiddenAction(action) {
  return '<input type="hidden" name="action" value="' + escape(action) + '">';
}
async function profilePage() {
  const {name, addresses} = await api('profile');
  showAccount('Profile & privacy',
    form('profile', hiddenAction('name') + input('Full name','name','text','value="' + escape(name) + '"'),'Save name') +
    '<h3>Delivery addresses</h3>' + addresses.map(a => form('profile', hiddenAction('remove') +
      '<input type="hidden" name="id" value="' + a.id + '"><p>' + escape([a.street,a.suburb,a.state,a.postcode].join(', ')) + '</p>', 'Remove address')).join('') +
    form('profile', hiddenAction('address') + (usStore ? usAddress() : input('Street','street') + input('Suburb','suburb') +
      input('State code','state') + input('Postcode','postcode')), 'Save address') +
    form('newsletter',hiddenAction('leave'),'Unsubscribe from marketing') +
    '<details><summary>Delete account</summary><p>Your sign-in, profile, saved addresses and subscriptions will be removed. We retain order and support records separately.</p>' +
    form('profile', hiddenAction('delete') + input('Confirm password','password','password','autocomplete="current-password"'),'Delete permanently') +
    '</details><button class="secondary" data-view="account">Back to orders</button>');
}

async function taskPage(data) {
  const {tasks} = await api('tasks',data);
  show('My tasks',(tasks.map(t => form('tasks','<input type="hidden" name="id" value="' + t.id +
    '"><p>' + escape(t.description) + '</p>','Mark complete')).join('') || '<p>No open tasks.</p>') +
    '<button class="secondary" data-view="staff">Staff portal</button>');
}

function openEmailLink() {
  for (const action of ['confirm','unsubscribe']) {
    if (location.hash.startsWith('#'+action+'=')) {
      const link=location.hash.split('=')[1];
      history.replaceState(null,'','/');
      show('Newsletter',form('newsletter',hiddenAction(action)+'<input type="hidden" name="link" value="'+escape(link)+'">',
        action==='confirm'?'I agree to receive promotional emails':'Unsubscribe'));
      return true;
    }
  }
  if (location.hash.startsWith('#access=')) {
    const link = location.hash.slice(8);
    history.replaceState(null,'','/');
    show('Set your password',form('password', '<input type="hidden" name="link" value="' + escape(link) + '">' +
      input('New password · 12 or more characters','password','password','minlength="12" maxlength="128" autocomplete="new-password"'),'Confirm email and password'));
    return true;
  }
  return false;
}


// Customer tools use the signed-in customer identity supplied by the server.
function orderHelp(o){
  if(o.payment!=='paid') return '';
  const fieldId='<input type="hidden" name="id" value="'+escape(o.id)+'">';
  const request=(kind,fields,label)=>form('case',fieldId+'<input type="hidden" name="action" value="'+kind+'">'+fields,label);
  const early=o.method!=='mcf'&&['processing','prepared'].includes(o.state);
  return '<details><summary>Manage this order</summary>'+
    (early&&usStore?request('address',input('New street address in the same city and ZIP','street','text','maxlength="80"'),'Update street address'):'')+
    (early?request('cancel','<p>Cancellation stops dispatch. Staff will review the refund.</p>','Cancel order'):'')+
    (o.promise?.delay?request('accept','<p>'+escape(o.promise.delay)+'</p>','Accept revised date'):'')+
    request('case','<label>Request type<select name="kind">'+['Support','Complaint','Lost parcel',...(o.state==='delivered'?['Exchange','Damaged item','Warranty']:[])].map(k=>'<option>'+k+'</option>').join('')+
      '</select></label><label>What happened?<textarea name="body" required maxlength="1000"></textarea></label>','Send to support')+'</details>';
}
async function accountTools(){
  const [desk]=await Promise.all([api('cases'),refreshBasket()]);
  const saved=products.filter(p=>basket.wishes?.includes(p.id));
  return '<details><summary>Saved items and notifications</summary>'+productLinks(saved)+
   (saved.length?'':'<p>You have no saved products.</p>')+
   (basket.credit?'<p>Promotional credit available · '+money(basket.credit)+'</p>':'')+
   form('shopping','<input type="hidden" name="action" value="voucher">'+input('Gift voucher code','code','text','autocomplete="off"'),'Claim voucher')+
   '<p>Cart reminder emails require a confirmed newsletter subscription.</p>'+form('shopping','<input type="hidden" name="action" value="reminders"><input type="hidden" name="enabled" value="'+(basket.reminders?0:1)+'">',basket.reminders?'Stop cart reminders':'Enable cart reminders')+
   '</details><details><summary>My requests ('+desk.tickets.length+')</summary>'+
   desk.tickets.map(c=>'<article class="entry"><strong>'+escape(c.reference)+' · '+escape(c.kind)+' · '+escape(c.state)+'</strong><p>'+escape(c.summary)+'</p>'+
    c.messages.map(m=>'<p><b>'+escape(m.author)+'</b> '+escape(m.body)+'</p>').join('')+
    c.labels.filter(r=>r.url).map(r=>'<p><a href="'+escape(r.url)+'" rel="noreferrer" target="_blank">Download return label</a></p>').join('')+
    form('case','<input type="hidden" name="action" value="reply"><input type="hidden" name="reference" value="'+escape(c.reference)+'"><label>Reply<textarea required name="body" maxlength="1500"></textarea></label>','Reply to support')+'</article>').join('')+'</details>';
}
function productLinks(items){
 return items.map(p=>'<p><a href="/products/'+encodeURIComponent(p.id)+'">'+escape(p.name)+'</a> · '+money(p.price)+'</p>').join('');
}
function stars(item){
 const list=item.reviews||[];
 if(!list.length) return '';
 const rating=(list.reduce((n,r)=>n+r.score,0)/list.length).toFixed(1);
 return '<p class="product-rating">★ '+rating+' / 5 · '+list.length+' verified</p>';
}
function orderUpdates(order){
 return (order.promise?.due&&['processing','prepared','packing','assigned'].includes(order.state)?'<p>Dispatch target · '+escape(order.promise.due)+'</p>':'')+
  (order.packages||[]).map(p=>'<p>'+escape(p.carrier)+' · '+escape(p.tracking)+' · '+escape(p.state)+'</p>').join('');
}
