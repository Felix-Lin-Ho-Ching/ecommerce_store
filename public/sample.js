// Only the original demonstration theme requests this file.
Object.assign(information, {
  safety: [
    'Set up a play zone',
    `
    <p>
      Choose an open area, agree on boundaries and set up targets away from roads, pets and bystanders.
      Wear eye protection and follow the age and safety guidance on the product packaging.
    </p>
    <p>
      For a target challenge, set up cardboard targets and take turns scoring points with foam darts.
      Pause play before retrieving darts.
    </p>`,
  ],
  about: [
    'About ' + siteName,
    `
    <p>
      ${escape(siteName)} is a storefront demonstration for Nerf foam-dart toys and accessories.
      Prices, stock, parcel shipping and local delivery are examples. Nerf is a Hasbro trademark.
    </p>`,
  ],
  resources: [
    'Product resources',
    `
    <p>
      <a href="https://instructions.hasbro.com/" target="_blank" rel="noopener noreferrer">
        Search Hasbro product manuals <span aria-hidden="true">↗</span>
      </a>
    </p>
    <details>
      <summary>Which darts fit my blaster?</summary>
      <p>Check the product packaging and manufacturer manual for the compatible dart type.</p>
    </details>
    <details>
      <summary>How do I track delivery?</summary>
      <p>Use the private tracking link from your order. The order history shows dispatch and arrival updates.</p>
    </details>
    <details>
      <summary>How do I report a faulty toy?</summary>
      <p>Submit a warranty request with the order reference and a description of the issue.</p>
    </details>
    <p class="row">
      <button type="button" class="secondary" data-view="register">Register a product</button>
      <button type="button" class="secondary" data-view="warranty">Request warranty help</button>
      <button type="button" class="secondary" data-view="support">Contact the shop</button>
    </p>`,
  ],
});
