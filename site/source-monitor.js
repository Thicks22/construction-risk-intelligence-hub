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
const row = (name,url,lines,target=monitor) => {
  const article = document.createElement('article');
  article.className = 'headline';
  const title = document.createElement('h3');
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
  target.append(article);
  return article;
};
const policy = hub.monitoring;
document.getElementById('source-cadence').textContent = policy
  ? 'Hourly official regulatory checks · Industry/regional every ' + (policy.intervalHours ?? 6) + ' hours · Daily specialist checks. Latest industry attempt: ' +
      stamp(policy.lastIndustryAttempt) + ' · Latest full attempt: ' + stamp(policy.lastFullAttempt) +
      ' · Minimum score ' + (policy.minimumScore ?? 40) + ' · Default publication window ' + (policy.windowDays ?? 90) + ' days.'
  : 'The new acceptance counters will appear after the first refreshed snapshot is published.';
const reasons = {
  belowRelevance:'Below relevance threshold', untrustedPublisher:'Untrusted publisher or redirect',
  outsideWindow:'Outside publication window', duplicate:'Duplicates',
  unverifiedLink:'Original link not verified', manualReview:'Sensitive matter requiring human review',
};
const priority = Object.values(hub.priorityChecks || {});
const regular = hub.sources || [];
const overview = document.getElementById('source-health-overview');
const incomplete = source => !source.ok || Boolean(source.unverifiedLinks);
const measured = [...priority,...regular].filter(source => !incomplete(source) && source.rejections);
function metric(label,value) {
  const card = document.createElement('div'); card.className = 'monitor-metric';
  const number = document.createElement('strong'); number.textContent = String(value);
  const title = document.createElement('span'); title.textContent = label;
  card.append(number,title); overview.append(card);
}
if (measured.length) {
  const total = field => measured.reduce((sum, source) => sum + (source[field] || 0),0);
  metric('Items seen',total('discovered'));
  metric('New articles',total('added'));
  metric('Updates',total('updated'));
  metric('Rule-filtered',measured.reduce((sum,source)=>sum+Object.values(source.rejections).reduce((a,b)=>a+b,0),0));
  const breakdown = document.createElement('div'); breakdown.className = 'monitor-breakdown';
  for (const [key,label] of Object.entries(reasons)) {
    const value = measured.reduce((sum,source)=>sum+(source.rejections[key]||0),0);
    const line = document.createElement('p'); line.textContent = label + ' · ' + value; breakdown.append(line);
  }
  const scope = document.createElement('p');
  scope.textContent = 'Filtered by adapter scope or date · ' + total('outOfScope'); breakdown.append(scope);
  overview.append(breakdown);
} else {
  metric('Acceptance counts','Pending refresh');
}
metric('Unavailable or incomplete checks',[...priority,...regular].filter(incomplete).length);
metric('Manual coverage gaps',(hub.manualChecks || []).length);
const groups = document.getElementById('source-health-groups');
function sourceGroup(label,sources,lane) {
  const section = document.createElement('details'); section.className = 'monitor-group'; section.open = true;
  const summary = document.createElement('summary'); summary.textContent = label + ' (' + sources.length + ')';
  section.append(summary);
  const control = document.createElement('select'); control.setAttribute('aria-label','Filter ' + label);
  for (const [value,text] of [['all','All checks'],['new','New or updated articles'],['empty','Checked, no new articles'],['failed','Unavailable or incomplete']]) {
    control.append(new Option(text,value));
  }
  section.append(control);
  const entries = [];
  for (const source of sources) {
    const changes = (source.added || 0) + (source.updated || 0);
    const state = incomplete(source) ? 'failed' : changes ? 'new' : 'empty';
    const status = !source.ok ? 'Unavailable or incomplete' :
      source.unverifiedLinks ? 'Partial coverage · candidate links unverified' :
      changes ? 'Checked · new or updated articles' :
      source.discovered === 0 ? 'Checked · no records detected' : 'Checked · no qualifying new articles';
    const lines = [
      [status,sourceTrust(source.name,source.website || source.url),source.classification,source.coverage,source.method,source.error].filter(Boolean).join(' · '),
      'Last attempt · ' + stamp(source.checkedAt || hub.lastAttempt) + ' · Last successful check · ' + stamp(source.lastSuccess),
      'Last new or updated material · ' + stamp(source.lastContentAt),
    ];
    if (source.retryFrom) lines.push('Recovery window begins · ' + source.retryFrom);
    if (source.officialAlternates) lines.push(source.officialAlternates + ' document(s) verified via alternate official GovInfo text; original Federal Register listings retained.');
    if (source.ok && source.discovered === 0) lines.push('An empty result does not confirm that the publisher has no new material.');
    if (source.unverifiedLinks) lines.push('Unverified candidates were not published; coverage remains incomplete.');
    const days = Object.values(policy?.sourcePerformance?.[lane+':'+source.name]?.days || {});
    if (days.length) {
      const sum = field => days.reduce((total,day)=>total+(day[field]||0),0);
      lines.push('Last 7 days (since monitoring rollout) · ' + sum('attempts') + ' attempts · ' +
        sum('failed') + ' incomplete · ' + sum('added') + ' new · ' + sum('updated') + ' updated');
    }
    if (source.rejections) {
      lines.push('Discovered (' + (source.discoveryScope || 'index records') + ') · ' + (source.discovered ?? 'Unavailable') + ' | New · ' + (source.added ?? 0) +
        ' | Updated · ' + (source.updated ?? 0) + ' | Adapter scope/date exclusions · ' + (source.outOfScope ?? 0));
      const reasonLine = Object.entries(source.rejections).map(([key,n])=>(reasons[key]||key)+' · '+n).join(' | ');
      if (reasonLine) lines.push(reasonLine);
      if (incomplete(source)) lines.push('Counts reflect partial results; coverage is not complete.');
    } else {
      lines.push('Rule-level counters not yet available for this check.');
      if (source.ok && source.discovered !== undefined) lines.push('Discovered · '+source.discovered+' | New · '+(source.added ?? 0)+' | Duplicates · '+(source.duplicates ?? 0));
    }
    if (!source.ok && /^OSHA · /.test(source.name)) {
      lines.push('The direct OSHA check is still incomplete. Official OSHA & DOL Alerts and Federal Register checks provide separate coverage, not a replacement for every direct OSHA release or directive.');
    }
    entries.push([row(source.name,source.website||source.url,lines,section),state]);
  }
  const empty = document.createElement('p'); empty.textContent = 'No matching checks.'; empty.hidden = true; section.append(empty);
  const filter = () => { let count=0; for (const [element,state] of entries) {
    element.hidden = control.value !== 'all' && control.value !== state; if (!element.hidden) count++;
  } empty.hidden = count !== 0; };
  control.addEventListener('change',filter);
  filter(); groups.append(section);
}
sourceGroup('Hourly priority regulatory checks',priority,'priority');
sourceGroup('Industry, regional and daily specialist checks',regular,'regular');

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
  const manualGroup = document.createElement('details'); manualGroup.className = 'monitor-group';
  const manualTitle = document.createElement('summary'); manualTitle.textContent = heading.textContent + ' (' + hub.manualChecks.length + ')';
  manualGroup.id = heading.id; manualGroup.append(manualTitle); groups.append(manualGroup);
  for (const source of hub.manualChecks) {
    row(source.name,source.website,[
      ['Reference only',sourceTrust(source.name,source.website),source.coverage].filter(Boolean).join(' · '),
      source.reason,
      'Last automated attempt · ' + stamp(source.checkedAt) + (source.error ? ' · ' + source.error : ''),
      'Last successful check · ' + stamp(source.lastSuccess),
      ...(source.url ? ['Previous automated endpoint · ' + source.url] : []),
    ],manualGroup);
  }
}
const references = document.createElement('details'); references.className = 'monitor-group';
const refSummary = document.createElement('summary'); refSummary.textContent = 'Reference directory (' + (hub.referenceSources || []).length + ')';
references.append(refSummary);
for (const [name,url,classification,coverage,status] of hub.referenceSources || []) {
  row(name,url,[status,[sourceTrust(name,url),classification,coverage].filter(Boolean).join(' · ')],references);
}
groups.append(references);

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
