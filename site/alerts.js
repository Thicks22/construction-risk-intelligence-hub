'use strict';
(() => {
  const agency = document.getElementById('alert-agency');
  const status = document.getElementById('alert-status');
  const list = document.getElementById('alert-list');
  const more = document.getElementById('more-alerts');
  function card(alert) {
    const article = document.createElement('article');
    article.className = 'headline';
    const meta = document.createElement('p');
    meta.className = 'meta';
    const badge = document.createElement('strong');
    badge.style.cssText = 'color:var(--green);background:var(--green-tint);padding:.15rem .35rem';
    badge.textContent = alert.agency;
    meta.append(badge, ' · ' + [alert.tag, alert.type, alert.date].filter(Boolean).join(' · '));
    const link = document.createElement('a');
    link.href = alert.url;
    link.textContent = alert.title;
    article.append(meta, link);
    if (alert.summary) {
      const text = document.createElement('p');
      text.textContent = alert.summary;
      article.append(text);
    }
    return article;
  }
  fetch('alerts.json', {cache:'no-cache'}).then(response => response.json()).then(({alerts}) => {
    let limit = 5;
    function render() {
      const matches = alerts.filter(a => !agency.value || a.agency === agency.value);
      list.replaceChildren(...matches.slice(0, limit).map(card));
      status.textContent = 'Showing ' + list.childElementCount + ' of ' + matches.length + ' alerts';
      more.hidden = limit >= matches.length;
    }
    agency.onchange = () => { limit = 5; render(); };
    more.onclick = () => { limit += 10; render(); };
    render();
  }).catch(() => { status.textContent = 'Official alerts are temporarily unavailable.'; });
})();
