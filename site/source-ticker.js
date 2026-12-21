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
  // Agency landing pages on shared government, signup and data hosts.
  const homes = new Map();
  const publisherRoots = new Map(Object.entries({
    'member.everbridge.net':'https://vitema.vi.gov/',
    'api.bls.gov':'https://www.bls.gov/',
    'api.weather.gov':'https://www.weather.gov/okx/',
    'documents.dps.ny.gov':'https://dps.ny.gov/',
    'ops.fhwa.dot.gov':'https://highways.dot.gov/',
    'www.dco.uscg.mil':'https://www.uscg.mil/',
    'dirt.commongroundalliance.com':'https://commongroundalliance.com/',
    'www.ny.gov':'https://www.dot.ny.gov/',
    'www.cdc.gov':'https://www.cdc.gov/niosh/',
  }));
  function homepage(value) {
    if (!URL.canParse(value)) return;
    const url = new URL(value);
    if (url.protocol !== 'https:' || url.username || url.password) return;
    const path = url.pathname;
    if (url.hostname === 'www.nyc.gov') {
      const agency = path.match(/^\/site\/(buildings|fdny|nypd)\//);
      if (agency) return url.origin + '/site/' + agency[1] + '/index.page';
      if (path.startsWith('/html/dot/')) return 'https://www.nyc.gov/html/dot/html/home/home.shtml';
    }
    if (['www.nj.gov','portal.ct.gov','www.maine.gov','www.mass.gov',
         'www.nassaucountyny.gov','www.suffolkcountyny.gov','www.weather.gov'].includes(url.hostname)
         || url.pathname === '/state-register') return url.origin + path;
    return publisherRoots.get(url.hostname) || url.origin + '/';
  }
  function add(name, contentTime, website) {
    if (!name) return;
    const home = homepage(website);
    if (home) homes.set(name,home);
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
  for (const [name,url] of data.referenceSources || []) add(name,null,url);
  for (const source of Object.values(data.priorityChecks || {})) add(source.name,source.lastContentAt,source.website || source.url);
  for (const source of data.manualChecks || []) add(source.name,source.lastContentAt,source.website || source.url);
  for (const source of data.sources || []) add(source.name,source.lastContentAt,source.website || source.url);
  for (const source of Object.values(data.dobNotices?.checks || {})) add(source.name,source.lastContentAt,source.website || source.url);
  for (const source of data.statistics?.sources || []) {
    add(source.agency + ' · ' + source.method,data.statistics.checks?.[source.id]?.lastContentAt,
      source.agency === 'NYC DOB' ? 'https://www.nyc.gov/site/buildings/' : source.endpoint);
  }
  for (const [name,source] of Object.entries(data.trafficSourceChecks || {})) {
    add('NY traffic · ' + name,source.lastChanged,
      name === 'roadwork' ? 'https://www.nyc.gov/html/dot/' : source.source);
  }

  // Forecast checks live in the existing forecast snapshot, alongside the individual presets.
  try {
    const response = await fetch('weather-forecast.json',{signal:AbortSignal.timeout(5000)});
    if (response.ok) {
      const weather = await response.json();
      for (const source of Object.values(weather._checks || {})) add(source.name,source.lastContentAt,'https://www.weather.gov/');
    }
  } catch { /* The main source snapshot remains available. */ }

  list.replaceChildren();
  for (const [source,contentTime] of sources) {
    const item = document.createElement('li');
    const name = document.createElement('strong');
    const link = document.createElement('a');
    link.textContent = source;
    if (homes.has(source)) {
      link.href = homes.get(source);
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      name.append(link);
    } else name.textContent = source;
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
  duplicate.querySelectorAll('a').forEach(link => link.tabIndex = -1);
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
