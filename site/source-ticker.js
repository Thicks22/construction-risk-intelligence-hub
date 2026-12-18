'use strict';

window.renderSourceTicker = async data => {
  const ticker = document.getElementById('source-intelligence');
  const track = document.getElementById('source-ticker-track');
  const list = document.getElementById('source-ticker-list');
  const toggle = document.getElementById('source-ticker-toggle');
  const sources = new Map();
  const archive = new Map();
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const format = new Intl.DateTimeFormat('en-US',{
    timeZone:'America/New_York',month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short',
  });
  const validTime = value => typeof value === 'string' && /(?:Z|[+-][0-9]{2}:[0-9]{2})$/.test(value) && Number.isFinite(Date.parse(value));
  function add(name, contentTime) {
    if (!name) return;
    const previous = sources.get(name);
    const latest = [previous, contentTime, archive.get(name)].filter(validTime)
      .reduce((newest, value) => !newest || Date.parse(value) > Date.parse(newest) ? value : newest, null);
    sources.set(name,latest);
  }
  for (const article of data.articles || []) {
    if (!validTime(article.retrievedAt)) continue;
    const name = article.document ? 'Federal Register · ' + article.source : article.source;
    if (Date.parse(article.retrievedAt) > (Date.parse(archive.get(name)) || 0)) archive.set(name,article.retrievedAt);
  }
  for (const [name] of data.referenceSources || []) add(name);
  for (const source of Object.values(data.priorityChecks || {})) add(source.name,source.lastContentAt);
  for (const source of data.manualChecks || []) add(source.name,source.lastContentAt);
  for (const source of data.sources || []) add(source.name,source.lastContentAt);
  for (const source of Object.values(data.dobNotices?.checks || {})) add(source.name,source.lastContentAt);
  for (const source of data.statistics?.sources || []) {
    add(source.agency + ' · ' + source.method,data.statistics.checks?.[source.id]?.lastContentAt);
  }
  for (const [name,source] of Object.entries(data.trafficSourceChecks || {})) {
    add('NY traffic · ' + name,source.lastChanged);
  }

  // Forecast checks live in the existing forecast snapshot, alongside the individual presets.
  try {
    const response = await fetch('weather-forecast.json',{signal:AbortSignal.timeout(5000)});
    if (response.ok) {
      const weather = await response.json();
      for (const source of Object.values(weather._checks || {})) add(source.name,source.lastContentAt);
    }
  } catch { /* The main source snapshot remains available. */ }

  list.replaceChildren();
  for (const [source,contentTime] of sources) {
    const item = document.createElement('li');
    const name = document.createElement('strong');
    name.textContent = source;
    item.append(name);
    if (contentTime) item.append(' · ' + format.format(new Date(contentTime)));
    list.append(item);
  }
  if (!sources.size) {
    ticker.hidden = true;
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
