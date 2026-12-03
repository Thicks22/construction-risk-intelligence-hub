'use strict';
const monitor = document.getElementById('monitor');
const hub = window.HUB_DATA;
const stamp = value => value ? new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York', dateStyle: 'medium', timeStyle: 'short',
}).format(new Date(value)) + ' ET' : 'No result recorded';
const row = (name,url,lines) => {
  const article = document.createElement('article');
  article.className = 'headline';
  const title = document.createElement('h2');
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.textContent = name;
  title.append(anchor);
  article.append(title);
  for (const value of lines) {
    const paragraph = document.createElement('p');
    paragraph.textContent = value;
    article.append(paragraph);
  }
  monitor.append(article);
};
for (const source of hub.sources) {
  const status = source.ok ? 'Operational' :
    ['HTTP 403','HTTP 401'].includes(source.error) ? 'Access restricted' : 'Temporarily unavailable';
  row(source.name,source.website || source.url,[
    [status,source.classification,source.coverage,source.method,source.error].filter(Boolean).join(' · '),
    'Last attempt · ' + stamp(source.checkedAt || hub.lastAttempt),
    'Last success · ' + stamp(source.lastSuccess),
    'Articles collected · ' + (source.collected ?? 'Unavailable') + ' · Added to archive · ' + (source.added ?? 'Unavailable'),
  ]);
}
for (const [name,url,classification,coverage,status] of hub.referenceSources || []) {
  row(name,url,[status,classification + ' · ' + coverage]);
}
