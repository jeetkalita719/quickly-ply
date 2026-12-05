// What a dropdown shows as chosen, placeholder included. Shared by extraction, which records it as the field's
// prefilled value, and by Form work, which reads it back to verify a replayed Fill Plan.
el => {
  const clean = s => (s || '').replace(/\s+/g, ' ').trim();
  if (el.tagName === 'SELECT') return el.selectedIndex >= 0 ? clean(el.options[el.selectedIndex].text) : '';
  if (el.getAttribute('role') === 'listbox') {  // Google Forms: the selected option stays in the listbox.
    const selected = el.querySelector('[role=option][aria-selected=true]');
    return selected ? clean(selected.innerText || selected.getAttribute('data-value')) : '';
  }
  if (el.tagName === 'INPUT') {
    if (el.value || el.getAttribute('role') !== 'combobox') return clean(el.value);
    // react-select: the input only holds search text, and the choice is shown in a box around it.
    for (let node = el.parentElement, depth = 0; node && depth < 3; node = node.parentElement, depth++) {
      if (node.querySelector('label, [role=option]')) break;
      const text = clean(node.innerText);
      if (text) return text;
    }
    return '';
  }
  return clean(el.innerText);  // Workday: a button showing its choice as its text.
}
