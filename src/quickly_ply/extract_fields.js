// Reads the form fields on the page. Adapted from the ticket 01 spike's extractor.
// It never clicks or types. It only tags each field with `data-qp-ref` (and each radio option with
// `data-qp-ref="<field>-<option>"`) so Form work can find it again to fill it, first clearing the tags of an
// earlier read, such as those on a page of a multi-page form now hidden. Form work passes in
// `shownChoice`, from shown_choice.js. A custom dropdown's options are often missing until it is opened; Form
// work opens it and reads them separately.
shownChoice => {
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
    if (el.labels && el.labels.length) return clean([...el.labels].map(labelText).join(' '));
    const wrap = el.closest('label');
    if (wrap) return labelText(wrap);
    return '';
  };
  // A label's text without that of a select or listbox wrapped inside it, which would add every option.
  const labelText = label => {
    if (!label.querySelector('select, [role=listbox]')) return clean(label.innerText);
    const copy = label.cloneNode(true);
    copy.querySelectorAll('select, [role=listbox]').forEach(c => c.remove());
    return clean(copy.textContent);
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
    if (type === 'password') return 'password';
    return 'text';
  };

  // A trailing "*", "(required)" or Workday's "Required" marks a required question; it isn't part of the label.
  const REQUIRED_MARK = /(\s*\*|\s*\(required\)|\s+Required)\s*$/;
  const isRequired = (el, label) =>
    !!el.required || el.getAttribute('aria-required') === 'true' ||
    !!el.closest('[aria-required=true]') || REQUIRED_MARK.test(label);

  const PLACEHOLDER = /^(select|choose|--)/i;
  // The value a field holds before anything is typed into it: what the portal prefilled.
  const currentValue = (el, kind) => {
    // A password, perhaps autofilled from a Portal Session, is a secret: it is never read.
    if (kind === 'password') return '';
    if (kind === 'select') {
      // A native select without a placeholder shows its first option until something is chosen; only a choice the
      // page made counts as prefilled.
      if (el.tagName === 'SELECT' && el.selectedIndex === 0 && !el.options[0].defaultSelected) return '';
      const shown = shownChoice(el);
      return PLACEHOLDER.test(shown) ? '' : shown;
    }
    if (kind === 'file' || kind === 'checkbox') return '';
    return el.isContentEditable ? clean(el.innerText) : (el.value || '').trim();
  };
  // Strip required marks from a label, and, from a dropdown's, the choice Workday appends: its aria-label reads
  // "Country/Region India Required" for the question "Country/Region".
  const bareLabel = (label, el, kind) => {
    for (let before = ''; before !== label;) { before = label; label = label.replace(REQUIRED_MARK, ''); }
    const shown = kind === 'select' ? shownChoice(el) : '';
    if (shown && label.endsWith(' ' + shown)) label = label.slice(0, -shown.length).trim();
    return label;
  };

  const optionLabel = el =>
    ownLabel(el) || el.getAttribute('data-value') || clean(el.innerText) || el.value || '';

  // A file input is usually hidden behind its upload widget's buttons, so it counts unless what hides it hides more
  // than the input, as a hidden page of a multi-page form does. Everything inside a hidden element has no boxes, so
  // the outermost element without any is what hides it.
  const fileShown = el => {
    let hider = null;
    for (let a = el; a && a !== document.body && !a.getClientRects().length; a = a.parentElement) hider = a;
    return !hider || hider === el ||
      !hider.querySelector('input:not([type=file]), select, textarea, button, label, [role]');
  };

  document.querySelectorAll('[data-qp-ref]').forEach(el => el.removeAttribute('data-qp-ref'));
  const SKIP_TYPES = new Set(['hidden', 'submit', 'button', 'reset', 'image']);
  let controls = [...document.querySelectorAll(
    'input, select, textarea, [role=radio], [role=checkbox], [role=combobox], [role=listbox], [role=textbox], ' +
    '[contenteditable=true], button[aria-haspopup=listbox]'
  )]
    .filter(el => !(el.tagName === 'INPUT' && SKIP_TYPES.has(el.type)))
    .filter(el => el.type === 'file' ? fileShown(el) : visible(el))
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
      // Radios with neither a name nor a group container are one question if they share a parent.
      const key = el.tagName === 'INPUT' && el.name ? `name:${el.name}`
        : (container || (kind === 'radio' && el.parentElement) || el);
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
      el, label, kind,
      options: (el.tagName === 'SELECT'
        ? [...el.options].map(o => clean(o.text))
        // Google Forms keeps a listbox's options in the DOM; most other ARIA dropdowns render them on open.
        : [...el.querySelectorAll('[role=option]')].map(o => clean(o.innerText || o.getAttribute('data-value')))
      ).filter(t => t && !/^(select|choose|--)/i.test(t)),
    });
  }

  return {
    fields: fields.map((f, ref) => {
      if (!f.group) {
        f.el.setAttribute('data-qp-ref', String(ref));
        return { ref: String(ref), label: bareLabel(f.label, f.el, f.kind), kind: f.kind,
                 required: isRequired(f.el, f.label), options: f.options, value: currentValue(f.el, f.kind),
                 max_length: f.el.maxLength > 0 ? f.el.maxLength : null };
      }
      const { kind, container, members } = f.group;
      const first = members[0];
      if (members.length === 1 && kind === 'checkbox') {
        first.setAttribute('data-qp-ref', String(ref));
        const label = ownLabel(first) || nearbyText(first.parentElement);
        return { ref: String(ref), label: bareLabel(label, first, kind), kind,
                 required: isRequired(first, label), options: [], value: '' };
      }
      members.forEach((m, i) => m.setAttribute('data-qp-ref', `${ref}-${i}`));
      const options = members.map(optionLabel);
      let anchor = container;
      if (!anchor) { anchor = first.parentElement; while (anchor && !members.every(m => anchor.contains(m))) anchor = anchor.parentElement; }
      const label = nearbyText(anchor, new Set(options));
      const checked = members.map((m, i) => m.checked === true || m.getAttribute('aria-checked') === 'true'
        ? options[i] : null).filter(o => o !== null);
      return {
        ref: String(ref), label: bareLabel(label, first, kind), kind,
        required: members.some(m => isRequired(m, label)) || !!container?.closest('[aria-required=true]'),
        options, value: kind === 'radio' && checked.length === 1 ? checked[0] : '',
      };
    }),
    text: (document.body?.innerText || '').slice(0, 15000),
  };
}
