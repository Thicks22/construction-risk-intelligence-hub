'use strict';
// Read the already-published official alerts. No new feed, acceptance rule or
// notification behavior is introduced by this display-only layer.
(() => {
  const preview = document.getElementById('osha-preview');
  const status = document.getElementById('osha-preview-status');
  const centerDates = document.getElementById('osha-center-dates');
  if (!preview && !centerDates) return;
  const dayFormat = new Intl.DateTimeFormat('en-CA', {
    timeZone:'America/New_York', year:'numeric', month:'2-digit', day:'2-digit',
  });
  const dateKey = date => {
    const fields = Object.fromEntries(dayFormat.formatToParts(date).map(({type,value}) => [type,value]));
    return [fields.year,fields.month,fields.day].join('-');
  };
  const today = dateKey(new Date());
  const cutoff = dateKey(new Date(Date.now() - 30 * 86400000));
  const until = dateKey(new Date(Date.now() + 60 * 86400000));
  const el = (tag, text, className) => {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const officialUpdate = a => ['Final rule','Proposed rule'].includes(a.type)
    || (a.type === 'Notice' && Boolean(a.deadlines?.comment || a.deadlines?.effective))
    || (a.type === 'Official news release' && /rule|regulat|standard|compliance|enforcement|guidance|directive/i.test(a.title));
  function row(a, deadline) {
    const item = el('article', '', 'priority-item');
    const meta = el('p', '', 'meta');
    const label = el('strong', a.type, a.type === 'Final rule' ? 'rule-final' : a.type === 'Proposed rule' ? 'rule-proposed' : 'rule-other');
    meta.append(label, ' · ' + a.agency + ' · ' + (deadline ? deadline.kind + ' ' + deadline.date : a.date));
    const link = el('a', a.title);
    link.href = a.url;
    item.append(meta,link);
    return item;
  }
  fetch('alerts.json', {cache:'no-cache'}).then(response => {
    if (!response.ok) throw new Error('Alert snapshot unavailable');
    return response.json();
  }).then(({alerts,checks,updated}) => {
    if (!Array.isArray(alerts)) throw new Error('Invalid alert snapshot');
    const sorted = alerts.filter(a => a.title && a.url && a.date)
      .sort((a,b) => b.date.localeCompare(a.date) || a.title.localeCompare(b.title));
    if (preview) {
      const recent = sorted.filter(a => a.date >= cutoff && a.date <= today && officialUpdate(a));
      const osha = recent.filter(a => a.agency === 'OSHA').slice(0,3);
      const others = recent.filter(a => a.agency !== 'OSHA').slice(0,2);
      preview.replaceChildren(...[...osha,...others].map(a => row(a)));
      if (!osha.length) preview.prepend(el('p','No qualifying OSHA updates in the published 30-day alert snapshot.','meta'));
      const failures = Object.values(checks || {}).filter(c => c.ok === false).length;
      const freshness = updated ? 'Alert snapshot: ' + new Date(updated).toLocaleString('en-US',{timeZone:'America/New_York'}) + ' ET.' : 'Alert snapshot time unavailable.';
      status.textContent = freshness + (failures ? ' Some official source checks failed; see Source Monitoring. Remaining alerts may be incomplete.' : ' Based on published official sources; not a guarantee of complete coverage.');
    }
    if (centerDates) {
      const dated = sorted.filter(a => a.agency === 'OSHA').flatMap(a =>
        [['effective','Effective date'],['comment','Comment deadline']]
          .filter(([key]) => a.deadlines?.[key] >= today && a.deadlines[key] <= until)
          .map(([key,kind]) => ({a,kind,date:a.deadlines[key]})))
        .sort((a,b) => a.date.localeCompare(b.date));
      centerDates.replaceChildren(...dated.slice(0,6).map(d => row(d.a,d)));
      if (!dated.length) centerDates.append(el('p','No upcoming OSHA dates in the published 60-day alert snapshot.','meta'));
    }
  }).catch(() => {
    if (preview) preview.replaceChildren(el('p','Official alert snapshot temporarily unavailable. Check the OSHA Intelligence Center and Source Monitoring.','meta'));
    if (status) status.textContent = 'Alert data could not be loaded.';
    if (centerDates) centerDates.replaceChildren(el('p','OSHA date snapshot temporarily unavailable.','meta'));
  });
})();
