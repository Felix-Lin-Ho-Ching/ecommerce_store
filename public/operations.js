const operations = (() => {
  const tabs = new Map([['mail', 'Email']]);
  tabs.set('team', 'Employees');
  const pages = { team, mail };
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
  function team({ staff, tasks, activity, self }) {
    const fields = (p = {}) =>
      select(
        'Role',
        'role',
        [
          ['driver', 'Driver'],
          ['admin', 'Administrator'],
        ],
        p.role
      ) +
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
                (p.id !== self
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
