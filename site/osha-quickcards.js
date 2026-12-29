'use strict';
(() => {
  const panel = document.querySelector('.quickcard-filter');
  if (!panel) return;
  const items = [...document.querySelectorAll('.quickcard-entry')];
  const input = document.getElementById('quickcard-search');
  const count = document.getElementById('quickcard-count');
  const normalize = text => text.toLocaleLowerCase('en').normalize('NFD').replace(/\p{M}/gu,'');
  function filter() {
    const term = normalize(input.value.trim());
    let visible = 0;
    for (const item of items) {
      item.hidden = !normalize(item.textContent).includes(term);
      if (!item.hidden) visible++;
    }
    count.textContent = visible + ' of ' + items.length + ' publications';
  }
  panel.hidden = false;
  input.addEventListener('input', filter);
  filter();
})();
