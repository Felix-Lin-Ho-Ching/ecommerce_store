const storefrontPage = document.querySelector('.shop-page');
const page = storefrontPage.querySelector('#commerce') || storefrontPage;
const templateTitle = storefrontPage.dataset.title;
const route = location.pathname;
const orderToken = query.get('token') || '';
const titles = {'/collections':templateTitle || 'Shop','/cart':templateTitle || 'Your cart','/checkout':templateTitle || 'Checkout','/account':templateTitle || 'Your account','/confirmation':'Order confirmation','/tracking':'Order tracking'};
if (titles[route] && !document.querySelector('link[rel="canonical"]')) document.title = titles[route] + ' | ' + siteName;
const priceRow = (label, cents) => '<div class="price-row"><span>' + escape(label) + '</span><strong>' + money(cents) + '</strong></div>';
function collection() {
  page.innerHTML = crumb() + `
    <h1>${escape(titles[route])}</h1>
    <div class="shop-filters">
      <label>
        Search
        <input id="collection-search" class="field" type="search" placeholder="Product name">
      </label>
      <label>
        Category
        <select class="field" id="category">
          <option value="">All categories</option>
          ${[...new Set(products.map(item => item.category))].map(name => '<option>' + escape(name) + '</option>').join('')}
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
  refinements(controls);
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
      matchesOptions(item) && (!category || item.category === category) &&
      (!availability || item.variants.some(variant => variant.stock > 0)) &&
      [item.name, item.description, item.category,item.series,item.feature,...item.variants.flatMap(v=>[v.label,v.sku,v.size,v.colour])].join(' ').toLowerCase().includes(term)
    );
    if (sort) results.sort((a, b) => sort === 'low' ? a.price - b.price : b.price - a.price);
    const noun = results.length === 1 ? 'product' : 'products';
    page.querySelector('#collection-count').textContent = `${results.length} ${noun}`;
    page.querySelector('#collection-grid').innerHTML =
      results.map(product => card(product)).join('') ||
      '<p>' + (products.length ? 'No products match these filters.' : shopWords.emptyCatalog) + '</p>';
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
  if (!item) return '<h1>Product unavailable</h1><a class="button" href="/collections">Browse available products</a>';
  if (!document.querySelector('link[rel="canonical"]')) document.title = item.name + ' | ' + siteName;
  return productDetail(item);
}
function cartPage() {
  const lines = cartLines();
  page.innerHTML = crumb('Cart') + '<h1>' + escape(titles[route]) + '</h1>' + cartAlert() + (query.has('cancel') ? '<p class="demo-note">Checkout cancelled. Your cart is saved.</p>' : '') +
    (lines.length ? '<div class="shop-columns"><section class="shop-box" aria-label="Cart items">' + lines.map(item =>
      '<div class="shop-cart-item"><div><strong>' + escape(item.name) + '</strong><p>' + money(item.price) +
      ' each · ' + item.stock + ' available</p></div><div class="row"><button class="secondary" data-cart-change="-1" data-id="' +
      escape(item.id) + '" aria-label="Decrease quantity for ' + escape(item.name) + '">−</button><strong>' + cart[item.id] + '</strong><button class="secondary" data-cart-change="1" data-id="' +
      escape(item.id) + '" aria-label="Increase quantity for ' + escape(item.name) + '">+</button></div></div>').join('') + '</section><aside class="shop-box shop-side"><h2>Summary</h2>' +
      priceRow('Subtotal',cartTotal()) + '<p>Delivery and discounts are calculated at checkout.</p><a class="button" href="/checkout">' + shopWords.checkout + ' →</a></aside></div>'
      : '<p>' + shopWords.empty + '</p><a class="button" href="/collections">' + shopWords.continue + '</a>');
}
function summary(quote) {
  return '<h2>Order summary</h2>' + quote.items.map(item => priceRow(item.qty + ' × ' + item.name,item.price * item.qty)).join('') +
    quote.items.filter(l=>l.incoming).map(l=>'<p>'+escape(l.incoming.kind)+' · '+escape(l.name)+' expected '+escape(l.incoming.due)+'</p>').join('') +
    priceRow('Subtotal',quote.subtotal) + (quote.discount ? priceRow('Discount',-quote.discount) : '') +
    priceRow('Delivery',quote.shipping) + taxLine(quote.tax) +
    (quote.window ? '<p>Target dispatch · ' + escape(quote.window.dispatch) + '</p>' +
        (quote.window.latest ? '<p>Estimated arrival · ' + escape(quote.window.earliest) + ' to ' + escape(quote.window.latest) + '</p>' : '') : '') +
    (quote.estimate ? '<p>Amazon Standard · estimated delivery ' + escape(quote.estimate.earliest) +
      ' to ' + escape(quote.estimate.latest) + ' (UTC)</p>' : '') + '<hr>' + priceRow('Total ' + currencyCode,quote.total);
}
let reviewedOrder;
async function checkoutPage() {
  if (!cartLines().length) return cartPage();
  const {user} = await api('me');
  // Finish autofill before exposing fields so a late response cannot erase user input.
  const profile = user?.role === 'customer' ? await api('profile') : null;
  page.innerHTML = crumb('Checkout') + '<h1>' + escape(titles[route]) + '</h1>' +
    (config.demo ? '<p class="demo-note">Demo checkout. Use fictional details and an email ending in .test. No card or bank details are collected.</p>' : '') +
    '<div class="shop-columns"><section class="shop-box">' +
    (user?.role === 'customer' ? '<p>Checking out as ' + escape(user.email) + '</p>' :
      '<p>Checkout as a guest or <button class="name" data-view="account">sign in</button>.</p>') +
    routeForm('review',input('Full name','name','text','autocomplete="name"') +
      input('Email','email','email','autocomplete="email" value="' + escape(user?.role === 'customer' ? user.email : '') + '"') +
      (usStore ? usAddress() : input('Street address','street','text','autocomplete="address-line1"') +
      input('Suburb','suburb','text','autocomplete="address-level2"') +
      '<label>State or territory<select class="field" name="state" autocomplete="address-level1">' +
      ['NSW','ACT','VIC','QLD','SA','WA','TAS','NT'].map(state => '<option>' + state + '</option>').join('') + '</select></label>' +
      input('Postcode','postcode','text','inputmode="numeric" pattern="[0-9]{4}" maxlength="4" autocomplete="postal-code"')) +
      '<label>Delivery method<select class="field" name="method"><option value="parcel">Parcel delivery</option></select></label>' +
      (basket.credit?'<label><input name="credit" type="checkbox"> Apply promotional credit · '+money(basket.credit)+' available. Leaves at least '+money(50)+' in goods payable. Use separately from coupons.</label>':'')+
      '<label>Discount code (optional)<input name="coupon" maxlength="24"></label>',shopWords.review) + '</section>' +
    '<aside class="shop-box shop-side" id="quote"><h2>Order summary</h2>' + priceRow('Subtotal',cartTotal()) +
    '<p>Enter delivery details to see your final total.</p></aside></div>';
  const form = page.querySelector('form');
  const postcode = form.elements.postcode;
  if (profile) {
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
  if (usStore) {
    const labels = {parcel:'Parcel delivery', local:'Local delivery', mcf:'Amazon Standard'};
    const updateDelivery = () => {
      const previous = select.value;
      const zip = postcode.value.trim().slice(0,5);
      const state = form.elements.state.value;
      const matches = config.zones.filter(z => z.states.split(',').includes(state) &&
        (!z.low || (z.low <= zip && zip <= z.high)));
      select.replaceChildren();
      select.required = true;
      for (const [method,label] of Object.entries(labels)) {
        if (method === 'mcf' ? !amazonStock : !localStock) continue;
        const options = matches.filter(z => z.method === method);
        const zone = options.find(z => z.low) || options[0];
        if (!zone) continue;
        const fee = zone.threshold != null && cartTotal() >= zone.threshold ? 0 : zone.fee;
        select.add(new Option(label + ' · ' + (method === 'mcf' ? 'Quote on review' : money(fee)),method));
      }
      if (!select.length) select.add(new Option(state && zip.length === 5 ? 'No delivery to this address' : 'Enter state and ZIP code',''));
      if ([...select.options].some(o => o.value === previous)) select.value = previous;
    };
    postcode.addEventListener('input',updateDelivery);
    form.elements.state.addEventListener('change',updateDelivery);
    updateDelivery();
  } else postcode.addEventListener('input', () => {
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
  if (confirming && order.payment === 'paid') { await refreshBasket(); announceBasket(); }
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
page.addEventListener('click', async event => {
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
    try { await changeCart(id,Number(cartChange)); } catch (error) { toast(error.message); return; }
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
      if (!await changeCart(data.variant,1)) throw new Error('No more units available.');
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
    else if (route === '/account') await account('account');
    else if (route.startsWith('/products/')) {
      const id=route.split('/').at(-1);
      page.innerHTML=productPage(id);
      productTools(products.find(p=>p.id===id));
    }
    else if (route === '/cart') {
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


function productTools(item) {
  if(!item) return;
  const field='<input type="hidden" name="product" value="'+escape(item.id)+'">';
  const save=(action,text,extra='')=>form('shopping',field+'<input type="hidden" name="action" value="'+action+'">'+extra,text);
  const options=page.querySelector('[name=variant]');
  const gallery=page.querySelector('#main-photo');
  const info=page.querySelector('.product-columns section:last-child');
  if(!info)return;
  const available=item.variants.filter(v=>v.stock);
  if(options) {
    const note=document.createElement('div');
    note.setAttribute('role','status');
    options.closest('label').after(note);
    const update=()=>{
      const selected=available.find(v=>v.id===options.value)||available[0];
      if(!selected)return;
      options.value=selected.id;
      gallery.src=selected.photo||item.image;
      gallery.alt=[item.name,selected.colour,selected.size].filter(Boolean).join(' · ');
      note.innerHTML=(selected.was>selected.price?'<p><s>'+money(selected.was)+'</s> Now '+money(selected.price)+'</p>':'')+
        (selected.arrival?'<p>'+escape(selected.arrival.kind)+' · '+selected.onHand+' ready now. More expected '+escape(selected.arrival.due)+'.</p>':'');
      page.querySelectorAll('[data-photo]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.photo===(selected.photo||item.image))));
    };
    options.addEventListener('change',update);
    const attrs=['colour','size'].filter(k=>available.some(v=>v[k]));
    if(attrs.length){
      const box=document.createElement('div');
      box.className='row';
      for(const k of attrs){
        const label=document.createElement('label');
        label.textContent=k==='colour'?'Colour':'Size';
        const select=document.createElement('select');
        select.add(new Option('Any',''));
        for(const s of new Set(available.map(v=>v[k]).filter(Boolean))) select.add(new Option(s,s));
        select.dataset.attribute=k;
        label.append(select);box.append(label);
        select.onchange=()=>{
          const match=available.find(v=>[...box.querySelectorAll('select')].every(s=>!s.value||s.value===v[s.dataset.attribute]));
          options.closest('form').querySelector('button').disabled=!match;
          if(!match){note.textContent='This combination is unavailable.';return}
          options.value=match.id;update();
        };
      }
      options.addEventListener('change',()=>{for(const s of box.querySelectorAll('select'))s.value='';options.closest('form').querySelector('button').disabled=false});
      options.closest('label').before(box);
    }
    update();
  }
  const watch=item.variants.filter(v=>!v.stock&&!v.blocked).map(v=>save('watch',(basket.watches?.includes(v.id)?'Stop notifications for ':'Notify me when available · ')+escape(v.label),'<input type="hidden" name="variant" value="'+escape(v.id)+'">')).join('');
  info.insertAdjacentHTML('beforeend','<p>Store dispatch target · '+Number(config.dispatchDays)+' days after payment for in-stock goods.</p>'+
    (basket.signed?save('wish',basket.wishes.includes(item.id)?'Remove from saved items':'Save for later')+watch:'<p><a href="/account">Sign in</a> to save products, request stock updates and review purchases.</p>'));
  let viewed=[];
  try{
    const ids=JSON.parse(sessionStorage.getItem('recent-products')||'[]').filter(k=>k!==item.id).slice(0,5);
    viewed=ids.map(k=>products.find(p=>p.id===k)).filter(Boolean);
    sessionStorage.setItem('recent-products',JSON.stringify([item.id,...ids]));
  }catch{}
  const related=products.filter(p=>p.category===item.category&&p.id!==item.id&&p.variants.some(v=>v.stock)).slice(0,4);
  page.insertAdjacentHTML('beforeend','<section class="shop-box more-shopping"><h2>Customer reviews</h2>'+
    ((item.reviews||[]).map(r=>'<p><strong>★ '+r.score+' / 5 · Verified purchase</strong><br>'+escape(r.body)+'</p>').join('')||'<p>No reviews yet.</p>')+
    (basket.signed?'<details><summary>Review a delivered purchase</summary>'+save('review','Submit review','<label>Stars<select name="score"><option>5</option><option>4</option><option>3</option><option>2</option><option>1</option></select></label><label>Review<textarea required maxlength="800" name="body"></textarea></label>')+'</details>':'')+
    (related.length?'<h2>More in '+escape(item.category)+'</h2>'+productLinks(related):'')+
    (viewed.length?'<h2>Recently viewed</h2>'+productLinks(viewed):'')+'</section>');
}
function refinements(controls){
 const opts=k=>[...new Set(products.flatMap(p=>p.variants.map(v=>v[k])).filter(Boolean))].map(v=>'<option>'+escape(v)+'</option>').join('');
 controls.insertAdjacentHTML('beforeend','<details class="advanced-shop"><summary>More filters and comparison</summary><div class="row">'+
   ['Minimum','Maximum'].map((k,i)=>'<label>'+k+' price<input class="field" id="price'+i+'" type="number" min="0" step="0.01"></label>').join('')+
   ['colour','size'].map(k=>'<label>'+(k==='colour'?'Colour':'Size')+'<select class="field" id="attr-'+k+'"><option value="">Any</option>'+opts(k)+'</select></label>').join('')+
   '</div><div class="row">'+[1,2].map(i=>'<label>Compare product '+i+'<select class="field" id="compare'+i+'"><option value="">Select an item</option>'+products.map(p=>'<option value="'+escape(p.id)+'">'+escape(p.name)+'</option>').join('')+'</select></label>').join('')+'</div><div class="compare-items" id="versus"></div></details>');
 controls.addEventListener('change',()=>{
    const pairs=[1,2].map(i=>products.find(p=>p.id===document.querySelector('#compare'+i).value)).filter(Boolean);
    document.querySelector('#versus').innerHTML=pairs.map(p=>'<div><strong>'+escape(p.name)+'</strong><p>'+money(p.price)+' · '+escape(p.category)+'</p><p>'+escape(p.feature)+'</p>'+stars(p)+'</div>').join('');
 });
}
function matchesOptions(p){
 const min=document.querySelector('#price0').value,max=document.querySelector('#price1').value;
 const size=document.querySelector('#attr-size').value, colour=document.querySelector('#attr-colour').value;
 if(!min&&!max&&!size&&!colour) return true;
 return p.variants.some(v=>(!size||v.size===size)&&(!colour||v.colour===colour)&&(!min||v.price>=Math.round(Number(min)*100))&&(!max||v.price<=Math.round(Number(max)*100)));
}
