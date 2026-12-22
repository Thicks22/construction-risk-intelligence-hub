'use strict';
// Progressive enhancement only. The navigation and the grouped homepage topics
// work as plain links and <details> elements without this file.
(() => {
  const groups = () => [...document.querySelectorAll('.site-nav .nav-group')];

  // Keep one dropdown open at a time.
  for (const group of groups()) {
    group.addEventListener('toggle', () => {
      if (!group.open) return;
      for (const other of groups()) if (other !== group) other.open = false;
    });
  }
  document.addEventListener('click', event => {
    if (!event.target.closest('.site-nav .nav-group')) for (const group of groups()) group.open = false;
    else if (event.target.closest('.nav-group li a')) for (const group of groups()) group.open = false;
  });
  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    const open = groups().find(group => group.open);
    if (!open) return;
    open.open = false;
    open.querySelector('summary').focus();
  });

  // The dashboard keeps the real jurisdiction selector visible, with the
  // existing results in a disclosure. Selecting a jurisdiction reveals them.
  const region = document.querySelector('.dashboard-regional #region');
  if (region) region.addEventListener('change', () => {
    const results = document.querySelector('.dashboard-regional .regional-results');
    if (results) results.open = true;
  });

  // Open a collapsed topic group when the URL targets something inside it.
  function revealTarget() {
    let id;
    try { id = decodeURIComponent(location.hash.slice(1)); } catch { return; }
    const target = id && document.getElementById(id);
    if (!target) return;
    let opened = false;
    for (let el = target.closest('details'); el; el = el.parentElement && el.parentElement.closest('details')) {
      if (!el.open) { el.open = true; opened = true; }
    }
    if (opened) target.scrollIntoView();
  }
  window.addEventListener('hashchange', revealTarget);
  revealTarget();
  // Homepage sections are filled in by app.js after load, so check once more.
  window.addEventListener('load', () => setTimeout(revealTarget, 300));
})();
