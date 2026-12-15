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
const dobChecks = Object.values(hub.dobNotices?.checks || {});
if (dobChecks.length) {
  const heading = document.createElement('h2');
  heading.id = 'dob-source-checks';
  heading.textContent = 'NYC DOB notice checks';
  monitor.append(heading);
  for (const source of dobChecks) {
    row(source.name,source.url,[
      [source.outcome,source.detail].filter(Boolean).join(' · '),
      'Last attempt · ' + stamp(source.lastChecked),
      'Last successful check · ' + stamp(source.lastSuccess),
    ]);
  }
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

const reviewState = hub.sourceReviews || {pending: [], history: []};
const reviewQueue = document.getElementById('source-review-queue');
document.getElementById('source-review-heading').textContent += ' (' + reviewState.pending.length + ' pending)';
const workflow = 'https://github.com/Thicks22/construction-risk-intelligence-hub/actions/workflows/refresh.yml';
const reviewText = (parent, value) => {
  const paragraph = document.createElement('p');
  paragraph.textContent = value;
  parent.append(paragraph);
};
const reviewLink = (parent, label, url) => {
  const anchor = document.createElement('a');
  anchor.textContent = label;
  anchor.href = url;
  parent.append(anchor);
};
if (!reviewState.pending.length) reviewText(reviewQueue,'No sources awaiting manual verification.');
for (const source of reviewState.pending) {
  const panel = document.createElement('details');
  panel.className = 'headline';
  const summary = document.createElement('summary');
  summary.textContent = source.name;
  panel.append(summary);
  reviewText(panel, source.category);
  reviewText(panel, source.reason);
  reviewText(panel, 'Flagged · ' + (/^\d{4}-\d{2}-\d{2}$/.test(source.flaggedAt) ? source.flaggedAt : stamp(source.flaggedAt)));
  reviewText(panel, 'Last successful automated check · ' + stamp(source.lastSuccess));
  reviewText(panel, 'Last manual review · ' + stamp(source.lastReview));
  reviewLink(panel, 'Publisher website', source.website);
  panel.append(' · ');
  reviewLink(panel, 'Inspect the source', source.inspectUrl);

  const action = document.createElement('div');
  action.hidden = true;
  const noteLabel = document.createElement('label');
  const note = document.createElement('textarea');
  note.maxLength = 500;
  noteLabel.append('Public note ', note);
  const command = document.createElement('input');
  command.readOnly = true;
  command.setAttribute('aria-label','GitHub CLI command');
  const status = document.createElement('p');
  status.setAttribute('role','status');
  const formHelp = document.createElement('p');
  reviewText(action,'GitHub write access is required. The reviewer and note will be public.');
  action.append(formHelp, noteLabel, document.createElement('br'));
  reviewLink(action,'Open authenticated GitHub workflow',workflow);
  reviewText(action,'You can also copy this prefilled command for the GitHub CLI.');
  action.append(command, status);
  let decision;
  function prepareCommand() {
    const value = note.value.trim();
    const missing = decision === 'decline' && !value;
    command.hidden = missing;
    status.textContent = missing ? 'Enter a short reason to prepare the decline command.' : '';
    const shellNote = "'" + value.replaceAll("'", "'\"'\"'") + "'";
    command.value = 'gh workflow run refresh.yml -R Thicks22/construction-risk-intelligence-hub --ref main' +
      ' -f review_id=' + source.id + ' -f decision=' + decision + ' -f note=' + shellNote;
  }
  for (const [value,label] of [['approve','Approve verification'],['decline','Decline verification']]) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = label;
    button.addEventListener('click', () => {
      decision = value;
      action.hidden = false;
      formHelp.textContent = 'In GitHub, select Run workflow and enter review ID ' + source.id +
        '. Set decision to ' + value + (value === 'decline' ? ' and enter a short reason.' : '.');
      prepareCommand();
      note.focus();
    });
    panel.append(' ',button);
  }
  note.addEventListener('input',prepareCommand);
  command.addEventListener('focus',() => command.select());
  panel.append(action);
  reviewQueue.append(panel);
}
const history = document.getElementById('source-review-decisions');
if (!reviewState.history.length) reviewText(history,'No saved review decisions.');
for (const entry of reviewState.history) {
  const item = document.createElement('article');
  item.className = 'headline';
  reviewLink(item,entry.name,entry.website);
  reviewText(item,(entry.decision === 'approve' ? 'Manually verified' : 'Verification declined') +
    ' · ' + entry.reviewer + ' · ' + stamp(entry.reviewedAt));
  if (hub.reviewHolds?.[entry.name] && entry.decision === 'decline') reviewText(item,'Follow-up required');
  if (entry.note) reviewText(item,entry.note);
  history.append(item);
}
for (const source of hub.pausedSources || []) {
  row(source.name,source.website,[source.hold,'Last successful automated check · ' + stamp(source.lastSuccess)]);
}
