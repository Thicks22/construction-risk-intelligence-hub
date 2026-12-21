'use strict';

(() => {
  const view = document.currentScript.dataset.view;
  const snapshot = document.createElement('script');
  const reviewReload = new URLSearchParams(location.search).has('reviewSaved');
  snapshot.src = reviewReload ? 'data.js?review=' + Date.now() : 'data.js?minute=' + Math.floor(Date.now() / 60_000);
  snapshot.addEventListener('load', () => {
    const script = document.createElement('script');
    script.src = view;
    document.head.append(script);
  });
  snapshot.addEventListener('error', () => {
    const status = document.getElementById('source-completed') || document.getElementById('status');
    if (status) status.textContent = 'The published source snapshot could not be loaded.';
  });
  document.head.append(snapshot);
})();
