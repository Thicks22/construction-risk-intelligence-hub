'use strict';
const monitor = document.getElementById('monitor');
const hub = window.HUB_DATA;
const sourceTrust = (name,url) => {
  try {
    const site = new URL(url);
    return site.protocol === 'https:' && site.host === hub.trustedPublishers?.[name] ? 'Trusted publisher' : '';
  } catch { return ''; }
};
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
if (hub.priorityChecks) {
  const heading = document.createElement('h2');
  heading.textContent = 'Priority regulatory checks';
  monitor.append(heading);
  for (const source of Object.values(hub.priorityChecks)) {
    row(source.name,source.url,[
      [source.publisher,source.method,source.ok ? 'Checked' : 'Incomplete',source.error].filter(Boolean).join(' · '),
      'Last attempt · ' + stamp(source.checkedAt) + ' · Last successful check · ' + stamp(source.lastSuccess),
      'Most recent publication discovered · ' + (source.latest || 'None recorded') +
        ' · Relevant items verified this check · ' + source.count,
    ]);
  }
}
for (const source of hub.sources) {
  const changes = (source.added || 0) + (source.updated || 0);
  const status = source.ok
    ? changes ? 'Checked · new or updated qualifying items'
      : source.unverifiedLinks ? 'Checked · candidate links awaiting verification' : 'Checked · no qualifying updates'
    : source.outcome === 'parse-failed' ? 'Could not parse source response'
      : source.outcome === 'processing-failed' ? 'Source processing failed'
      : 'Could not be checked';
  row(source.name,source.website || source.url,[
    [status,sourceTrust(source.name,source.website || source.url),source.classification,source.coverage,source.method,source.error].filter(Boolean).join(' · '),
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
      ['Reference only',sourceTrust(source.name,source.website),source.coverage].filter(Boolean).join(' · '),
      source.reason,
      'Last automated attempt · ' + stamp(source.checkedAt) + (source.error ? ' · ' + source.error : ''),
      'Last successful check · ' + stamp(source.lastSuccess),
      ...(source.url ? ['Previous automated endpoint · ' + source.url] : []),
    ]);
  }
}
for (const [name,url,classification,coverage,status] of hub.referenceSources || []) {
  row(name,url,[status,[sourceTrust(name,url),classification,coverage].filter(Boolean).join(' · ')]);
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
if (!reviewState.pending.length) reviewText(reviewQueue,'No sources requiring attention.');
for (const source of reviewState.pending) {
  const panel = document.createElement('details');
  panel.className = 'headline';
  const summary = document.createElement('summary');
  summary.textContent = source.name;
  panel.append(summary);
  reviewText(panel, source.category);
  reviewText(panel, source.reason);
  if (source.verifiedDate) reviewText(panel,'Official publication reviewed · ' + source.verifiedDate);
  if (source.supportingLink) {
    reviewLink(panel,'Supporting official publication',source.supportingLink);
  }
  if (source.approvalReady === false) reviewText(panel,'Approval is available after the source and record verification are complete.');
  reviewText(panel, 'Flagged · ' + (/^\d{4}-\d{2}-\d{2}$/.test(source.flaggedAt) ? source.flaggedAt : stamp(source.flaggedAt)));
  reviewText(panel, 'Last successful automated check · ' + stamp(source.lastSuccess));
  reviewText(panel, 'Last manual review · ' + stamp(source.lastReview));
  reviewLink(panel, 'Publisher website', source.website);
  panel.append(' · ');
  reviewLink(panel, 'Inspect the source', source.inspectUrl);

  const approve = document.createElement('button');
  approve.type = 'button';
  approve.textContent = 'Approve verification';
  approve.hidden = source.approvalReady === false;
  const decline = document.createElement('button');
  decline.type = 'button';
  decline.textContent = 'Decline verification';

  const form = document.createElement('form');
  form.hidden = true;
  const reasonLabel = document.createElement('label');
  const reason = document.createElement('textarea');
  reason.required = true;
  reason.maxLength = 500;
  reasonLabel.append('Public decline reason ', reason);
  const submitDecline = document.createElement('button');
  submitDecline.type = 'submit';
  submitDecline.textContent = 'Continue to GitHub';
  form.append(reasonLabel, document.createElement('br'), submitDecline);
  reason.addEventListener('input', () => reason.setCustomValidity(''));

  const handoff = document.createElement('div');
  handoff.hidden = true;
  const instructions = document.createElement('p');
  const command = document.createElement('input');
  command.readOnly = true;
  command.setAttribute('aria-label','GitHub CLI command');
  command.addEventListener('focus',() => command.select());
  const status = document.createElement('p');
  status.setAttribute('role','status');
  handoff.append(instructions);
  reviewLink(handoff,'Open authenticated GitHub workflow',workflow);
  reviewText(handoff,'Alternatively, run this prefilled command in an authenticated GitHub CLI.');
  handoff.append(command,status);
  let attempt;

  function beginReview(decision, note = '') {
    if (!/^[a-f0-9]{24}$/.test(source.id)) {
      handoff.hidden = false;
      status.textContent = 'This review ID is invalid. Reload Source Monitoring and try again.';
      return;
    }
    window.open(workflow,'_blank','noopener');
    handoff.hidden = false;
    form.hidden = true;
    command.value = 'gh workflow run refresh.yml -R Thicks22/construction-risk-intelligence-hub --ref main' +
      ' -f review_id=' + source.id + ' -f decision=' + decision +
      (note ? " -f note='" + note.replaceAll("'", "'\"'\"'") + "'" : '');
    instructions.textContent = 'In GitHub, select Run workflow. Enter review ID ' + source.id +
      ' and choose ' + decision + (note ? '. Paste the reason you entered here: ' + note : '. Leave the note blank.');
    status.textContent = 'Pending until GitHub saves and publishes the decision.';
    const started = Date.now();
    const token = {};
    attempt = token;
    async function checkDecision() {
      if (attempt !== token) return;
      try {
        const response = await fetch('data.js?review=' + Math.floor(Date.now() / 15_000),{cache:'no-store'});
        if (!response.ok) throw new Error('Could not read published decisions');
        const body = await response.text();
        const data = JSON.parse(body.replace(/^window\.HUB_DATA = /,'').trimEnd().replace(/;$/,''));
        if (data.sourceReviews?.history.some(entry => entry.id === source.id)) {
          const confirmed = new URL(location.href);
          confirmed.searchParams.set('reviewSaved',source.id);
          confirmed.hash = 'source-review-history';
          location.replace(confirmed);
          return;
        }
      } catch { /* Retry while GitHub Pages publishes the result. */ }
      if (attempt !== token) return;
      try {
        const response = await fetch('https://api.github.com/repos/Thicks22/construction-risk-intelligence-hub/actions/workflows/refresh.yml/runs?event=workflow_dispatch&per_page=20');
        if (response.ok) {
          const runs = (await response.json()).workflow_runs || [];
          const run = runs.find(run => run.display_title === 'Source review ' + decision + ' ' + source.id &&
            Date.parse(run.created_at) >= started - 5000);
          if (run?.status === 'completed' && run.conclusion !== 'success') {
            status.textContent = 'GitHub did not publish this decision. The source is still pending. ';
            reviewLink(status,'View the workflow error',run.html_url);
            return;
          }
        }
      } catch { /* The authenticated workflow remains available to check errors. */ }
      if (attempt !== token) return;
      if (Date.now() - started >= 5 * 60_000) {
        status.textContent = 'Could not confirm the save. The source is still pending. Check the workflow result in GitHub before retrying.';
        return;
      }
      setTimeout(checkDecision,15_000);
    }
    setTimeout(checkDecision,5000);
  }

  approve.addEventListener('click', () => beginReview('approve'));
  decline.addEventListener('click', () => {
    form.hidden = false;
    reason.focus();
  });
  form.addEventListener('submit', event => {
    event.preventDefault();
    const note = reason.value.trim();
    if (!note) {
      reason.setCustomValidity('Enter a short reason before declining.');
      reason.reportValidity();
      return;
    }
    beginReview('decline',note);
  });
  panel.append(' ',approve,' ',decline,form,handoff);
  reviewQueue.append(panel);
}
const history = document.getElementById('source-review-decisions');
if (location.hash === '#source-review-history') history.parentElement.open = true;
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

const alertsHeading = document.createElement('h2');
alertsHeading.textContent = 'Official OSHA & DOL Alerts';
monitor.append(alertsHeading);
fetch('alerts.json', {cache:'no-cache'}).then(response => response.json()).then(({checks}) => {
  for (const [name, check] of Object.entries(checks)) {
    row(name, check.url, [
      check.ok ? 'Checked · ' + check.count + ' qualifying records' : check.error,
      'Last attempt · ' + stamp(check.checkedAt) + ' · Last successful check · ' + stamp(check.lastSuccess),
      ...(check.lastFailure ? ['Last failure · ' + stamp(check.lastFailure) + ' · ' + check.lastError] : [])
    ]);
  }
}).catch(() => alertsHeading.append(' · Check results unavailable'));

const stormHeading = document.createElement('h2');
stormHeading.textContent = 'Storm Watch';
monitor.append(stormHeading);
fetch('storm-watch.json',{cache:'no-cache'}).then(r=>r.json()).then(data=>{
  const failures = Object.entries(data.checks).filter(([,c])=>!c.ok);
  row('Storm Watch source health','storm-watch.html#health',[
    'Generated '+stamp(data.generatedAt)+' · '+failures.length+' unavailable checks',
    ...failures.map(([name,c])=>name+' · '+c.error+' · '+stamp(c.checkedAt))
  ]);
}).catch(()=>stormHeading.append(' · Unavailable'));

const trafficHeading = document.createElement('h2');
trafficHeading.textContent = 'New York work zones and road notices';
monitor.append(trafficHeading);
for (const file of ['work-zone-cameras.geojson','work-zones-live.json']) {
  fetch(file,{cache:'no-cache'}).then(r=>r.json()).then(data=>{
    const records=data.schedule ? {workzone:data.schedule,...Object.fromEntries(
      Object.entries(data.layers || {}).map(([k,v])=>[k,v.metadata]))} : {live:data.metadata};
    for (const [key,m] of Object.entries(records)) {
      row(zoneHealth.names[key],m.source,[zoneHealth.status(key,m,stamp)]);
    }
  }).catch(()=>row(file,'work-zone-cameras.html',['Snapshot unavailable']));
}
