'use strict';

window.renderSourceTicker = async data => {
  const ticker = document.getElementById('source-intelligence');
  const viewport = document.getElementById('source-ticker-window');
  const track = document.getElementById('source-ticker-track');
  const list = document.getElementById('source-ticker-list');
  const toggle = document.getElementById('source-ticker-toggle');
  const sources = new Map();
  const approved = new Map();
  const archive = new Map();
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const format = new Intl.DateTimeFormat('en-US',{
    timeZone:'America/New_York',month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short',
  });
  const validTime = value => typeof value === 'string' && /(?:Z|[+-][0-9]{2}:[0-9]{2})$/.test(value) && Number.isFinite(Date.parse(value));
  const stamp = value => validTime(value) ? format.format(new Date(value)) : value;
  function add(name, details = {}) {
    if (!name) return;
    const current = sources.get(name);
    sources.set(name,{name,...current,...details});
  }
  for (const review of [...(data.sourceReviews?.history || [])].reverse()) {
    if (review.decision === 'approve') approved.set(review.name,review.reviewedAt);
  }
  for (const article of data.articles || []) {
    if (!validTime(article.retrievedAt)) continue;
    const name = article.document ? 'Federal Register · ' + article.source : article.source;
    if (Date.parse(article.retrievedAt) > (Date.parse(archive.get(name)) || 0)) archive.set(name,article.retrievedAt);
  }
  for (const [name,website] of data.referenceSources || []) add(name,{manual:true,website});
  for (const source of data.manualChecks || []) {
    add(source.name,{...source,manual:true,failed:Boolean(source.checkedAt && source.ok === false)});
  }
  for (const source of data.pausedSources || []) add(source.name,{...source,manual:true,held:true,failed:source.ok === false});
  for (const source of data.sources || []) {
    add(source.name,{...source,manual:false,failed:source.ok === false,
      lastContentAt:source.lastContentAt || archive.get(source.name)});
  }
  for (const source of Object.values(data.dobNotices?.checks || {})) {
    add(source.name,{...source,failed:source.outcome === 'Unavailable',partial:source.outcome === 'Partial check'});
  }
  for (const source of data.statistics?.sources || []) {
    const check = data.statistics.checks?.[source.id];
    add(source.agency + ' · ' + source.method,{...check,manual:!source.adapter, verificationName:'Safety Statistics · ' + (check?.name || source.agency + ' · ' + source.method),
      failed:check?.outcome === 'Unavailable',partial:check?.outcome === 'Manual review required'});
  }
  for (const [name,source] of Object.entries(data.trafficSourceChecks || {})) {
    add('NY traffic · ' + name,{lastSuccess:source.lastSuccess || (source.status === 'verified' ? source.lastChecked : null),
      lastContentAt:source.lastChanged,failed:source.status === 'unavailable'});
  }
  for (const request of data.sourceReviews?.pending || []) {
    if (request.scope === 'new') add(request.name,{manual:true,held:true});
  }

  // Forecast checks live in the existing forecast snapshot, alongside the individual presets.
  try {
    const response = await fetch('weather-forecast.json',{signal:AbortSignal.timeout(5000)});
    if (response.ok) {
      const weather = await response.json();
      for (const source of Object.values(weather._checks || {})) add(source.name,{...source,failed:source.ok === false});
    }
  } catch { /* The main source snapshot remains available. */ }

  list.replaceChildren();
  for (const source of sources.values()) {
    const item = document.createElement('li');
    const name = document.createElement('strong');
    name.textContent = source.name;
    const details = [];
    const reviewed = source.lastVerified || approved.get(source.verificationName || source.name);
    if (source.manual && reviewed) details.push('Verified ' + stamp(reviewed));
    if (validTime(source.lastSuccess)) details.push('Successful check ' + stamp(source.lastSuccess));
    if ((!source.manual || !reviewed) && !validTime(source.lastSuccess)) {
      let trusted = false;
      try {
        const site = new URL(source.website || source.url);
        trusted = site.protocol === 'https:' && site.host === data.trustedPublishers?.[source.name];
      } catch { /* A source without a configured publisher URL has no trust classification. */ }
      details.push(trusted ? (source.manual ? 'Reference only · no verification date recorded' : 'No successful check recorded')
        : 'Awaiting Verification');
    }
    if (validTime(source.lastContentAt)) details.push('Content retrieved ' + stamp(source.lastContentAt));
    if (source.failed) details.push('Latest check failed');
    else if (source.partial) details.push('Latest check needs review');
    if (source.held) details.push('Manual approval required');
    item.append(name,' · ' + details.join(' · '));
    list.append(item);
  }
  if (!sources.size) {
    list.textContent = 'Source statuses unavailable.';
    return;
  }

  const duplicate = list.cloneNode(true);
  duplicate.removeAttribute('id');
  duplicate.setAttribute('aria-hidden','true');
  track.append(duplicate);
  let manuallyPaused = motion.matches;
  function setPaused(paused) {
    manuallyPaused = paused;
    ticker.classList.toggle('source-ticker-stopped',paused);
    toggle.setAttribute('aria-pressed',String(paused));
    toggle.textContent = paused ? 'Play' : 'Pause';
    toggle.setAttribute('aria-label',paused ? 'Play source ticker' : 'Pause source ticker');
  }
  function measure() {
    const width = list.getBoundingClientRect().width;
    track.style.setProperty('--ticker-distance',width + 'px');
    track.style.setProperty('--ticker-duration',width / 25 + 's');
  }
  setPaused(manuallyPaused);
  toggle.hidden = false;
  measure();
  new ResizeObserver(measure).observe(list);
  toggle.addEventListener('click',() => setPaused(!manuallyPaused));
  motion.addEventListener('change',event => setPaused(event.matches));
};
