'use strict';
const monitor = document.getElementById('monitor');
const hub = window.HUB_DATA;
const stamp = value => value ? new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York', dateStyle: 'medium', timeStyle: 'short',
}).format(new Date(value)) + ' ET' : 'No result recorded';
document.getElementById('source-completed').textContent =
  'Last completed source check · ' + stamp(hub.lastCompleted || hub.lastAttempt);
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
  const changes = (source.added || 0) + (source.updated || 0);
  const status = source.ok
    ? changes ? 'Checked · new or updated qualifying items'
      : source.unverifiedLinks ? 'Checked · candidate links awaiting verification' : 'Checked · no qualifying updates'
    : source.outcome === 'parse-failed' ? 'Could not parse source response'
      : source.outcome === 'processing-failed' ? 'Source processing failed'
      : source.pendingVerification ? 'Automation candidate · verification incomplete' : 'Could not be checked';
  row(source.name,source.website || source.url,[
    [status,source.classification,source.coverage,source.method,source.error].filter(Boolean).join(' · '),
    'Last attempt · ' + stamp(source.checkedAt || hub.lastAttempt),
    'Last successful check · ' + stamp(source.lastSuccess),
    source.ok ? [
      ['Discovered',source.discovered],['New',source.added],['Updated',source.updated ?? 0],['Below relevance threshold',source.excluded],
      ['Outside source scope or date window',source.outOfScope],['Duplicates',source.duplicates],
      ['Links unavailable or unverified',source.unverifiedLinks ?? 0],
    ].map(([label,count]) => label + ' · ' + (count ?? 'Unavailable')).join('  |  ') : 'Collection totals unavailable for this attempt.',
  ]);
}
if (hub.manualChecks?.length) {
  const heading = document.createElement('h2');
  heading.id = 'manual-checks';
  heading.textContent = 'Manual verification and coverage gaps';
  monitor.append(heading);
  for (const source of hub.manualChecks) {
    row(source.name,source.website,[
      'Manual verification · ' + source.coverage,
      source.reason,
      'Last automated attempt · ' + stamp(source.checkedAt) + (source.error ? ' · ' + source.error : ''),
      'Last successful check · ' + stamp(source.lastSuccess),
      ...(source.url ? ['Previous automated endpoint · ' + source.url] : []),
    ]);
  }
}
for (const [name,url,classification,coverage,status] of hub.referenceSources || []) {
  row(name,url,[status,classification + ' · ' + coverage]);
}
