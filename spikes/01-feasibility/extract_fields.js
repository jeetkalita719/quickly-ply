// Reads the form controls on one frame. Read-only: it never clicks, types or changes the page.
() => {
  const clean = s => (s || '').replace(/\s+/g, ' ').trim();
  const firstLine = el => clean((el.innerText || '').trim().split('\n')[0]);
  const textOfIds = ids =>
    clean(ids.split(/\s+/).map(id => document.getElementById(id)?.innerText || '').join(' '));
  const visible = el => {
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden') return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  };

  const ownLabel = el => {
    const by = el.getAttribute('aria-labelledby');
    if (by) { const t = textOfIds(by); if (t) return t; }
    const aria = el.getAttribute('aria-label');
    if (aria) return clean(aria);
    if (el.labels && el.labels.length) return clean([...el.labels].map(l => l.innerText).join(' '));
    const wrap = el.closest('label');
    if (wrap) return clean(wrap.innerText);
    return '';
  };

  // Walk up from `node` to the nearest ancestor that carries descriptive text,
  // skipping text that is just one of the options.
  const nearbyText = (node, exclude = new Set()) => {
    for (let depth = 0; node && depth < 6; depth++, node = node.parentElement) {
      const by = node.getAttribute('aria-labelledby');
      if (by) { const t = textOfIds(by); if (t) return t; }
      const head = node.querySelector(':scope > legend, :scope > label, :scope > [role=heading]');
      if (head && clean(head.innerText)) return clean(head.innerText);
      const t = firstLine(node);
      if (t && t.length < 300 && !exclude.has(t)) return t;
    }
    return '';
  };

  const kindOf = el => {
    const role = el.getAttribute('role');
    const type = (el.type || '').toLowerCase();
    if (role === 'radio' || type === 'radio') return 'radio';
    if (role === 'checkbox' || type === 'checkbox') return 'checkbox';
    if (el.tagName === 'SELECT' || role === 'combobox' || role === 'listbox' ||
        el.getAttribute('aria-haspopup') === 'listbox') return 'select';
    if (el.tagName === 'TEXTAREA' || el.isContentEditable) return 'long_text';
    if (type === 'file') return 'file';
    if (type === 'date') return 'date';
    if (type === 'url') return 'link';
    return 'text';
  };

  const hints = el => ({
    id: el.id || null,
    name: el.getAttribute('name'),
    automationId: el.closest('[data-automation-id]')?.getAttribute('data-automation-id') || null,
  });

  const isRequired = (el, label) =>
    !!el.required || el.getAttribute('aria-required') === 'true' ||
    !!el.closest('[aria-required=true]') || /\*\s*$/.test(label);

  const optionLabel = el =>
    ownLabel(el) || el.getAttribute('data-value') || clean(el.innerText) || el.value || '';

  const SKIP_TYPES = new Set(['hidden', 'submit', 'button', 'reset', 'image']);
  let controls = [...document.querySelectorAll(
    'input, select, textarea, [role=radio], [role=checkbox], [role=combobox], [role=listbox], [role=textbox], ' +
    '[contenteditable=true], button[aria-haspopup=listbox]'
  )]
    .filter(el => !(el.tagName === 'INPUT' && SKIP_TYPES.has(el.type)))
    .filter(el => el.type === 'file' || visible(el))
    // react-select and similar widgets add an aria-hidden twin input just for HTML `required` validation.
    .filter(el => el.type === 'file' || !el.closest('[aria-hidden=true]'));
  // A widget often nests a native input inside an ARIA wrapper; keep only the outermost.
  controls = controls.filter(el => !controls.some(o => o !== el && o.contains(el)));

  const fields = [];
  const groups = new Map();
  for (const el of controls) {
    const kind = kindOf(el);
    if (kind === 'radio' || kind === 'checkbox') {
      const container = el.closest('[role=radiogroup], [role=group], fieldset, [role=list]');
      const key = el.tagName === 'INPUT' && el.name ? `name:${el.name}` : (container || el);
      if (!groups.has(key)) {
        const group = { kind, container, members: [] };
        groups.set(key, group);
        fields.push({ group });
      }
      groups.get(key).members.push(el);
      continue;
    }
    const label = ownLabel(el) || nearbyText(el.parentElement) || el.placeholder || el.getAttribute('name') || '';
    fields.push({
      label, kind,
      required: isRequired(el, label),
      options: (el.tagName === 'SELECT'
        ? [...el.options].map(o => clean(o.text))
        // Google Forms keeps a listbox's options in the DOM; most other ARIA dropdowns render them on open.
        : [...el.querySelectorAll('[role=option]')].map(o => clean(o.innerText || o.getAttribute('data-value')))
      ).filter(t => t && !/^(select|choose|--)/i.test(t)),
      current: el.tagName === 'SELECT' ? clean(el.selectedOptions[0]?.text) : (el.value || clean(el.innerText) || ''),
      hints: hints(el),
    });
  }

  const resolved = fields.map(f => {
    if (!f.group) return f;
    const { kind, container, members } = f.group;
    const first = members[0];
    if (members.length === 1 && kind === 'checkbox') {
      const label = ownLabel(first) || nearbyText(first.parentElement);
      return { label, kind, required: isRequired(first, label), options: [], current: String(first.checked ?? first.getAttribute('aria-checked') === 'true'), hints: hints(first) };
    }
    const options = members.map(optionLabel);
    let anchor = container;
    if (!anchor) { anchor = first.parentElement; while (anchor && !members.every(m => anchor.contains(m))) anchor = anchor.parentElement; }
    const label = nearbyText(anchor, new Set(options));
    const checked = members.filter(m => m.checked || m.getAttribute('aria-checked') === 'true').map(optionLabel);
    return {
      label, kind,
      required: members.some(m => isRequired(m, label)) || !!container?.closest('[aria-required=true]'),
      options, current: checked.join(' | '), hints: hints(first),
    };
  });

  const buttons = [...document.querySelectorAll('button, input[type=submit], input[type=button], [role=button]')]
    .filter(b => visible(b) && b.getAttribute('aria-haspopup') !== 'listbox')
    .map(b => clean(b.innerText || b.value || b.getAttribute('aria-label')))
    .filter(Boolean);

  return {
    title: document.title,
    url: location.href,
    fields: resolved,
    buttons: [...new Set(buttons)],
    text: (document.body?.innerText || '').slice(0, 15000),
  };
}
