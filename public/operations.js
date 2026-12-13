const operations = (() => {
  const tabs = new Map([['mail', 'Email']]);
  const pages = { mail };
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
    `<section class="shop-box admin-detail"><h2>${escape(title)}</h2>${html}</section>`;
  const fold = (title, html) =>
    `<details class="shop-box"><summary>${escape(title)}</summary>${html}</details>`;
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
      await api('operations/' + section, {
        ...Object.fromEntries(new FormData(f)),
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
      return pages[name](await api('operations/' + name + location.search));
    },
  };
})();
