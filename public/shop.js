const page = document.querySelector('.shop-page');
const route = location.pathname;
const orderToken = query.get('token') || '';
const titles = {'/collections':'Shop Nerf toys','/cart':'Your cart','/checkout':'Checkout','/confirmation':'Order confirmation','/tracking':'Order tracking'};
if (titles[route] && !document.querySelector('link[rel="canonical"]')) document.title = titles[route] + ' | ' + siteName;
const crumb = (label = 'Shop') => '<p class="crumb"><a href="/">Home</a> / ' + escape(label) + '</p>';
const priceRow = (label, cents) => '<div class="price-row"><span>' + escape(label) + '</span><strong>' + money(cents) + '</strong></div>';
const routeForm = (type, controls, label) => '<form method="post" class="panel-form" data-route-form="' + type + '">' +
  controls + '<button class="button">' + label + '</button><output class="error" role="status"></output></form>';

function collection() {
  page.innerHTML = crumb() + `
    <h1>Shop Nerf toys</h1>
    <div class="shop-filters">
      <label>
        Search
        <input id="collection-search" class="field" type="search" placeholder="Toy or gear">
      </label>
      <label>
        Category
        <select class="field" id="category">
          <option value="">All gear</option>
          <option>Blasters</option>
          <option>Darts &amp; Gear</option>
          <option>Puzzles</option>
          <option>Building Sets</option>
          <option>Plush Toys</option>
          <option>Board Games</option>
        </select>
      </label>
      <label>
        Availability
        <select class="field" id="availability">
          <option value="">Any</option>
          <option value="stock">In stock</option>
        </select>
      </label>
      <label>
        Sort by
        <select class="field" id="sort">
          <option value="">Featured</option>
          <option value="low">Price low to high</option>
          <option value="high">Price high to low</option>
        </select>
      </label>
    </div>
    <p id="collection-count" role="status"></p>
    <div class="grid" id="collection-grid"></div>`;

  const controls = page.querySelector('.shop-filters');
  const fields = ['collection-search', 'category', 'availability', 'sort'].map(id =>
    document.getElementById(id)
  );
  const keys = ['q', 'category', 'availability', 'sort'];
  fields.forEach((field, index) => {
    field.value = query.get(keys[index]) || '';
  });

  function draw(updateUrl) {
    const [search, category, availability, sort] = fields.map(field => field.value);
    const term = search.trim().toLowerCase();
    const results = products.filter(item =>
      (!category || item.category === category) &&
      (!availability || item.variants.some(variant => variant.stock > 0)) &&
      [item.name, item.description, item.category].join(' ').toLowerCase().includes(term)
    );
    if (sort) results.sort((a, b) => sort === 'low' ? a.price - b.price : b.price - a.price);
    const noun = results.length === 1 ? 'product' : 'products';
    page.querySelector('#collection-count').textContent = `${results.length} ${noun}`;
    page.querySelector('#collection-grid').innerHTML =
      results.map(card).join('') || '<p>No products match these filters.</p>';
    if (updateUrl) {
      const params = new URLSearchParams();
      fields.forEach((field, index) => {
        if (field.value) params.set(keys[index], field.value);
      });
      history.replaceState(null, '', route + (params.size ? '?' + params : ''));
    }
  }

  controls.addEventListener('input', () => draw(true));
  draw(false);
  if (location.hash === '#collection-search') fields[0].focus();
}
function productPage(id) {
  const item = products.find(product => product.id === id);
  if (!item) return '<h1>Product unavailable</h1><a class="button" href="/collections">Browse available toys</a>';
  const gallery = [{url:item.image,label:'Product photo'},...(item.gallery || [])];
  if (!document.querySelector('link[rel="canonical"]')) document.title = item.name + ' | ' + siteName;
  return crumb(item.category) + '<div class="shop-columns product-columns"><section class="shop-box" aria-label="Product gallery">' +
    '<img class="shop-photo" id="main-photo" src="' + escape(item.image) + '" alt="' + escape(item.name) + '">' +
    '<div class="gallery-buttons">' + gallery.map((photo,index) => '<button type="button" data-photo="' + escape(photo.url) +
      '" data-caption="' + escape(item.name + ' — ' + photo.label) + '" aria-label="' + escape(photo.label) +
      '" aria-pressed="' + (index === 0) + '"><img src="' + escape(photo.url) + '" alt=""></button>').join('') + '</div></section>' +
    '<section class="shop-box"><p class="eyebrow">' + escape(item.series) + '</p><h1>' + escape(item.name) + '</h1><p>' +
    escape(item.description) + '</p><p>' + escape(item.feature) + '</p>' +
    (item.variants.some(variant => variant.stock > 0) ? routeForm('add',
      '<label>Option<select class="field" name="variant">' + offers(item).map(variant => '<option value="' +
      escape(variant.id) + '"' + (variant.stock ? '' : ' disabled') + '>' + escape(variant.label) + ' · ' +
      money(variant.price) + ' · ' + (variant.stock ? variant.stock + ' available' : 'Sold out') + '</option>').join('') +
      '</select></label>', 'Add to cart') : '<p>Sold out</p>') +
    '<p><a href="/cart">View cart →</a></p><p>' + (item.variants.some(variant => variant.mcf) ?
      'Amazon Standard is available for eligible options. Review your delivery fee and dates at checkout.' :
      'Australian parcel delivery. Local employee delivery depends on your postcode.') + '</p></section></div>';
}
function cartPage() {
  const lines = cartLines();
  page.innerHTML = crumb('Cart') + '<h1>Your cart</h1>' + (query.has('cancel') ? '<p class="demo-note">Checkout cancelled. Your cart is saved.</p>' : '') +
    (lines.length ? '<div class="shop-columns"><section class="shop-box" aria-label="Cart items">' + lines.map(item =>
      '<div class="shop-cart-item"><div><strong>' + escape(item.name) + '</strong><p>' + money(item.price) +
      ' each · ' + item.stock + ' available</p></div><div class="row"><button class="secondary" data-cart-change="-1" data-id="' +
      escape(item.id) + '" aria-label="Decrease quantity for ' + escape(item.name) + '">−</button><strong>' + cart[item.id] + '</strong><button class="secondary" data-cart-change="1" data-id="' +
      escape(item.id) + '" aria-label="Increase quantity for ' + escape(item.name) + '">+</button></div></div>').join('') + '</section><aside class="shop-box shop-side"><h2>Summary</h2>' +
      priceRow('Subtotal',cartTotal()) + '<p>Delivery and discounts are calculated at checkout.</p><a class="button" href="/checkout">Checkout →</a></aside></div>'
      : '<p>Your cart is empty.</p><a class="button" href="/collections">Keep shopping</a>');
}
function summary(quote) {
  return '<h2>Order summary</h2>' + quote.items.map(item => priceRow(item.qty + ' × ' + item.name,item.price * item.qty)).join('') +
    priceRow('Subtotal',quote.subtotal) + priceRow('Discount',-quote.discount) + priceRow('Delivery',quote.shipping) + taxLine(quote.tax) +
    (quote.estimate ? '<p>Amazon Standard · estimated delivery ' + escape(quote.estimate.earliest) +
      ' to ' + escape(quote.estimate.latest) + ' (UTC)</p>' : '') + '<hr>' + priceRow('Total AUD',quote.total);
}
let reviewedOrder;
async function checkoutPage() {
  if (!cartLines().length) return cartPage();
  const {user} = await api('me');
  page.innerHTML = crumb('Checkout') + '<h1>Checkout</h1>' +
    (config.demo ? '<p class="demo-note">Demo checkout. Use fictional details and an email ending in .test. No card or bank details are collected.</p>' : '') +
    '<div class="shop-columns"><section class="shop-box">' +
    (user?.role === 'customer' ? '<p>Checking out as ' + escape(user.email) + '</p>' :
      '<p>Checkout as a guest or <button class="name" data-view="account">sign in</button>.</p>') +
    routeForm('review',input('Full name','name','text','autocomplete="name"') +
      input('Email','email','email','autocomplete="email" value="' + escape(user?.role === 'customer' ? user.email : '') + '"') +
      input('Street address','street','text','autocomplete="address-line1"') +
      input('Suburb','suburb','text','autocomplete="address-level2"') +
      '<label>State or territory<select class="field" name="state" autocomplete="address-level1">' +
      ['NSW','ACT','VIC','QLD','SA','WA','TAS','NT'].map(state => '<option>' + state + '</option>').join('') + '</select></label>' +
      input('Postcode','postcode','text','inputmode="numeric" pattern="[0-9]{4}" maxlength="4" autocomplete="postal-code"') +
      '<label>Delivery method<select class="field" name="method"><option value="parcel">Parcel delivery</option></select></label>' +
      '<label>Discount code (optional)<input name="coupon" maxlength="24"></label>','Review order') + '</section>' +
    '<aside class="shop-box shop-side" id="quote"><h2>Order summary</h2>' + priceRow('Subtotal',cartTotal()) +
    '<p>Enter delivery details to see your final total.</p></aside></div>';
  const form = page.querySelector('form');
  const postcode = form.elements.postcode;
  if (user?.role === 'customer') {
    const profile = await api('profile');
    form.elements.namedItem('name').value = profile.name;
    for (const address of profile.addresses) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'secondary';
      button.textContent = 'Use ' + address.street + ', ' + address.suburb;
      button.onclick = () => {
        for (const key of ['street','suburb','state','postcode']) form.elements[key].value = address[key];
        postcode.dispatchEvent(new Event('input',{bubbles:true}));
      };
      form.prepend(button);
    }
  }
  const select = form.elements.method;
  const localStock = cartLines().every(item => (item.localStock ?? item.stock) >= cart[item.id]);
  const amazonStock = cartLines().every(item => item.mcf >= cart[item.id]);
  if (!localStock && !amazonStock) {
    form.querySelector('button').disabled = true;
    page.querySelector('#quote').innerHTML = '<h2>Delivery unavailable</h2><p>No single delivery method covers this cart. ' +
      '<a href="/cart">Review quantities or order items separately.</a></p>';
    return;
  }
  if (amazonStock) {
    select.add(new Option('Amazon Standard','mcf'));
    if (!localStock) select.remove(0);
    select.closest('label').insertAdjacentHTML('afterend',
      '<small>Amazon delivery uses your name, address and items to check availability and quote the fee. ' +
      (config.demo ? 'Use fictional details only.' : 'Amazon receives these details when you review your order.') +
      (user?.role === 'customer' ? '' : ' Sign in before checkout to see package tracking. Guest links show order status only.') + '</small>');
  }
  postcode.addEventListener('input', () => {
    const eligible = localStock && config.postcodes.includes(postcode.value);
    const local = select.querySelector('option[value="local"]');
    if (eligible && !local) select.add(new Option('Local employee delivery','local'));
    if (!eligible && local) local.remove();
  });
  form.addEventListener('input', () => {
    if (!reviewedOrder) return;
    reviewedOrder = null;
    page.querySelector('#quote').innerHTML = '<h2>Order summary</h2><p>Details changed. Review your order again.</p>';
  });
}
function trackingForm(message = '') {
  page.innerHTML = crumb('Tracking') + '<h1>Track your order</h1><p>Use the private tracking link or code from checkout.</p>' +
    routeForm('tracking',input('Tracking code or link','token'),'Track order');
  page.querySelector('output').textContent = message;
}
async function statusPage(confirming) {
  if (!orderToken) return trackingForm();
  if (!validTrackingCode(orderToken)) return trackingForm('Enter a valid tracking link or code.');
  let order;
  try {
    order = await api('track?token=' + encodeURIComponent(orderToken));
  } catch (error) {
    if (error.status !== 404) throw error;
    return trackingForm(error.message);
  }
  currentTrack = orderToken;
  if (confirming && order.payment === 'paid' && sessionStorage.getItem('foam-checkout') === orderToken) {
    cart = {};
    saveCart();
    sessionStorage.removeItem('foam-checkout');
  }
  const tracking = trackingPath(orderToken);
  const title = confirming && order.payment === 'paid' ? 'Order confirmed' : 'Track your order';
  page.innerHTML = crumb(title) + '<h1>' + title + '</h1><div class="shop-columns"><section class="shop-box">' +
    orderDetails(order) + (confirming ? '<a class="button" href="' + tracking + '">Track order</a>' :
    order.payment === 'paid' && order.state === 'delivered' && !order.return_requested ? '<button class="secondary" data-view="returns">Request a return</button>' : '') +
    '</section><aside class="shop-box shop-side"><h2>Delivery timeline</h2><ol class="timeline">' +
    order.history.map(event => '<li>' + escape(event.event) + '</li>').join('') + '</ol><label>Private tracking link<input class="field" readonly value="' +
    escape(location.origin + tracking) + '"></label></aside></div>';
}
async function demoPage() {
  const order = await api('track?token=' + encodeURIComponent(orderToken));
  currentTrack = orderToken;
  if (order.payment !== 'pending') return statusPage(true);
  page.innerHTML = crumb('Demo payment') + '<h1>Demo payment</h1><p class="demo-note">Choose a simulated outcome. No real charge is made.</p>' +
    '<div class="shop-columns"><section class="shop-box">' + orderDetails(order) + '</section><section class="shop-box">' +
    '<form class="panel-form" data-form="demo-pay"><button class="button" value="approve">Simulate payment</button>' +
    '<button class="secondary" value="decline">Simulate decline</button><button class="secondary" value="cancel">Cancel payment</button>' +
    '<output class="error" role="status"></output></form></section></div>';
}
page.addEventListener('click', event => {
  const button = event.target.closest('button');
  if (!button) return;
  if (button.dataset.photo) {
    const image = page.querySelector('#main-photo');
    image.src = button.dataset.photo;
    image.alt = button.dataset.caption;
    page.querySelectorAll('[data-photo]').forEach(item => item.setAttribute('aria-pressed',String(item === button)));
  }
  if (button.dataset.cartChange) {
    const { id, cartChange } = button.dataset;
    if (!changeCart(id,Number(cartChange))) toast('No more units available');
    cartPage();
    const controls = Array.from(page.querySelectorAll('[data-cart-change]'));
    const sameControl = controls.find(item => item.dataset.id === id && item.dataset.cartChange === cartChange);
    (sameControl || controls[0] || page.querySelector('a[href="/collections"]'))?.focus();
  }
});
page.addEventListener('submit', async event => {
  const kind = event.target.dataset.routeForm;
  if (!kind) return;
  event.preventDefault();
  const data = Object.fromEntries(new FormData(event.target));
  const submit = event.submitter;
  const output = event.target.querySelector('output');
  submit.disabled = true;
  try {
    if (kind === 'add') {
      if (!changeCart(data.variant,1)) throw new Error('No more units available.');
      output.classList.remove('error');
      output.textContent = 'Added to your cart.';
    } else if (kind === 'tracking') {
      location.assign(trackingPath(parseTracking(data.token)));
    } else if (kind === 'review') {
      const payload = {...data,items:cart,address:[data.street,data.suburb,data.state].join(', ')};
      const quote = await api('checkout-quote',payload);
      const current = Object.fromEntries(new FormData(event.target));
      if (JSON.stringify(current) !== JSON.stringify(data)) throw new Error('Your details changed. Review your order again.');
      reviewedOrder = {...payload,expected:quote};
      const panel = page.querySelector('#quote');
      panel.innerHTML = summary(quote) + routeForm('pay','',config.demo ? 'Continue to demo payment' : 'Continue to payment');
      panel.querySelector('button').focus();
    } else if (kind === 'pay' && reviewedOrder) {
      const result = await api('checkout',reviewedOrder);
      sessionStorage.setItem('foam-checkout',result.tracking);
      location.assign(config.demo ? '/checkout?token=' + encodeURIComponent(result.tracking) : result.url);
    }
  } catch (error) {
    output.classList.add('error');
    output.textContent = error.message;
  } finally { submit.disabled = false; }
});
(async () => {
  try {
    await loadCatalog();
    if (route === '/collections') collection();
    else if (route.startsWith('/products/')) page.innerHTML = productPage(route.split('/').at(-1));
    else if (route === '/cart') {
      if (query.has('cancel')) sessionStorage.removeItem('foam-checkout');
      cartPage();
    } else if (route === '/checkout') {
      if (orderToken && config.demo) await demoPage();
      else await checkoutPage();
    } else await statusPage(route === '/confirmation');
  } catch (error) {
    page.innerHTML = '<h1>Something went wrong</h1><p class="error">' + escape(error.message) +
      '</p><a class="button" href="/collections">Back to shop</a>';
  }
})();
