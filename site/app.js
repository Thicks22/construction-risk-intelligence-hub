'use strict';
const data = window.HUB_DATA;
window.renderSourceTicker?.(data);
const detached = new Map();
const selectIds = new Set(['region','insurance-topic','tracker-status','trade-filter','activity-filter',
  'role-filter','year','category','source-filter','subcontractor-jurisdiction','subcontractor-issue','subcontractor-status']);
function stub(id) {
  if (!detached.has(id)) {
    const tag = selectIds.has(id) ? 'select' : ['query','regulation-search'].includes(id) ? 'input' : 'div';
    const control = document.createElement(tag);
    if (tag === 'select' && id !== 'region') control.add(new Option('',''));
    detached.set(id,control);
  }
  return detached.get(id);
}
const find = id => document.getElementById(id) ?? stub(id);
const node = (tag, content, className) => {
  const element = document.createElement(tag);
  element.textContent = content;
  if (className) element.className = className;
  return element;
};
const dateText = (date, options = {dateStyle:'medium'}) =>
  new Intl.DateTimeFormat('en-US', {...options,timeZone:'UTC'}).format(new Date(date));
const articleDate = article => article.datePrecision === 'month'
  ? dateText(article.date,{year:'numeric',month:'long'}) : dateText(article.date);
const stamp = date => new Intl.DateTimeFormat('en-US', {
  dateStyle:'medium', timeStyle:'short', timeZone:'America/New_York'
}).format(new Date(date)) + ' ET';
const link = (label, url) => {
  const anchor = node('a', label);
  anchor.href = window.hubPublicLink(url);
  return anchor;
};
function briefLink(article) {
  if (article.linkOnly) return link(article.title,article.url);
  const anchor = link(article.title,'#article-brief');
  anchor.addEventListener('click', event => {
    event.preventDefault();
    const heading = node('h2',article.title);
    heading.id = 'brief-title';
    const details = articleDetails(article);
    details.open = true;
    find('brief-content').replaceChildren(node('p',article.kind + ' · ' + article.category,'kicker'),
      heading,metadata(article),node('p',article.summary),details,
      link('Original publication · ' + article.source,article.url));
    find('article-brief').showModal();
  });
  return anchor;
}
const jurisdiction = article => article.regions?.map(code => data.regions?.[code]).filter(Boolean).join(", ") || article.jurisdiction || (article.source === 'Construction Dive' ? 'See original reporting' : 'U.S. federal');
const metadata = article => node('p', [article.source,article.author,articleDate(article),jurisdiction(article)].filter(Boolean).join(' · '), 'meta');
const laborCategory = 'Union & Labor Intelligence';
const laborLinks = (window.LABORPRESS_LINKS || []).map(article => ({
  ...article, source:'LaborPress', kind:'Trade reporting · curated link', linkOnly:true,
  relevance:{areas:['Union & Labor']},
}));
const normalizeTitle = title => title.toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
const normalizeUrl = url => new URL(url).origin + new URL(url).pathname.replace(/\/$/,'');
const archivedUrls = new Set(data.articles.map(article => normalizeUrl(article.url)));
const archivedTitles = new Set(data.articles.map(article => normalizeTitle(article.title)));
// Legacy curated links may overlap items explicitly removed for editorial
// review. Never let the fallback restore a held or declined article.
const reviewUrl = url => typeof url === 'string' && /^https?:\/\//i.test(url) ? normalizeUrl(url) : null;
const heldArchiveUrls = new Set([
  ...Object.keys(data.editorialBackfill || {}).map(reviewUrl),
  ...(data.sourceReviews?.pending || []).map(review => reviewUrl(review.inspectUrl)),
].filter(Boolean));
const latestLinkReviews = new Map();
for (const review of data.sourceReviews?.history || []) {
  const url = reviewUrl(review.inspectUrl);
  if (!url) continue;
  const prior = latestLinkReviews.get(url);
  if (!prior || (review.reviewedAt || '') > (prior.reviewedAt || '')) latestLinkReviews.set(url,review);
}
for (const [url,review] of latestLinkReviews) if (review.decision === 'decline') heldArchiveUrls.add(url);
const laborArticles = laborLinks.filter(article => {
  const url = normalizeUrl(article.url);
  const title = normalizeTitle(article.title);
  if (heldArchiveUrls.has(url) || archivedUrls.has(url) || archivedTitles.has(title)) return false;
  archivedUrls.add(url);
  archivedTitles.add(title);
  return true;
});
const weatherActive = article => !article.weatherAlert ||
  (Date.parse(article.expires) > Date.now() && data.activeWeather?.includes(article.url));
const dobNotices = (data.dobNotices?.records || []).filter(item => !item.superseded);
const lessonUrls = new Set(dobNotices.filter(item => item.lesson).map(item => normalizeUrl(item.url)));
const articles = [...data.articles,...laborArticles].filter(weatherActive).sort((a,b) => b.date.localeCompare(a.date));
const inCategory = (article, category) => article.category === category ||
  article.extraCategories?.includes(category) || (article.linkOnly && category === laborCategory);
const todayFormatter = new Intl.DateTimeFormat('en-US',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit'});
const parts = Object.fromEntries(todayFormatter.formatToParts(new Date()).map(({type,value}) => [type,value]));
const today = [parts.year,parts.month,parts.day].join('-');
find('edition-date').dateTime = today;
find('edition-date').textContent = dateText(today,{dateStyle:'full'});
// The regular archive records the previous/last successful refresh and a
// first retrieval time per collected article. Do not confuse edits, newly
// discovered weather alerts, or undated curated links with new archive news.
const previousRefresh = Date.parse(data.previousSuccess);
const latestRefresh = Date.parse(data.lastSuccess);
const hasRefreshComparison = Number.isFinite(previousRefresh) && Number.isFinite(latestRefresh)
  && previousRefresh < latestRefresh;
const newArchiveArticles = new Set(hasRefreshComparison ? articles.filter(article => {
  const retrieved = Date.parse(article.retrievedAt);
  return !article.weatherAlert && !article.linkOnly && article.date <= today
    && retrieved > previousRefresh && retrieved <= latestRefresh;
}) : []);
const completedCheck = data.lastCompleted || data.lastAttempt;
find('status').textContent = completedCheck
  ? 'Last completed source check · ' + stamp(completedCheck) : 'No completed source check recorded';
function easternClock(timestamp) {
  const formatter = new Intl.DateTimeFormat('en-US',{
    timeZone:'America/New_York', year:'numeric', month:'numeric', day:'numeric',
    hour:'numeric', minute:'numeric', hourCycle:'h23'
  });
  const {year,month,day,hour,minute} = Object.fromEntries(
    formatter.formatToParts(new Date(timestamp)).map(({type,value}) => [type,Number(value)]));
  return Date.UTC(year,month-1,day,hour,minute);
}
function briefingIsStale() {
  const clock = easternClock(Date.now());
  const due = new Date(clock);
  if (due.getUTCHours() < 6) due.setUTCDate(due.getUTCDate()-1);
  due.setUTCHours(6,0,0,0);
  return !completedCheck || easternClock(completedCheck) < +due;
}
function renderFeatured(featured) {
  if (!featured) return;
  const hero = node('article', '', 'hero');
  const title = node('h2','');
  title.append(briefLink(featured));
  hero.append(node('p','Lead story · ' + featured.kind,'kicker'),title,
    metadata(featured),node('p',featured.summary),articleDetails(featured),
    link('Original publication',featured.url));
  find('featured').append(hero);
}
function periodStart(days) {
  const first = new Date(today + 'T00:00:00Z');
  first.setUTCDate(first.getUTCDate() - days + 1);
  return first.toISOString().slice(0,10);
}
function headlines(id, entries, tag = 'div') {
  const target = find(id);
  target.replaceChildren();
  for (const article of entries) {
    const item = node(tag,'','headline');
    item.append(briefLink(article),node('p',[article.kind,article.source,articleDate(article),jurisdiction(article)].filter(Boolean).join(' · '),'meta'));
    target.append(item);
  }
  if (!entries.length) target.append(node('p','No matching articles in this edition.','meta'));
}
const riskPriority = article => article.priority || (article.risk || '').split(' · ').at(-1) ||
  (['Final rule','Enforcement action','Lawsuits filed · allegations','Appeal ruling'].includes(article.kind)
    ? 'High' : ['Proposed rule','Regulatory notice','Official bulletin','Agency guidance'].includes(article.kind) ? 'Moderate' : 'Informational');
function regulatoryStatus(article) {
  return article.regulatoryStatus || ({'Proposed rule':'Proposed rule','Final rule':'Final rule','Agency guidance':'Guidance',
    'Guidance':'Guidance','Enforcement action':'Enforcement action',
    'Regulatory notice':'Official notice','Official bulletin':'Official notice',
    'Industry consensus standard':'Industry consensus standard'}[article.kind] || '');
}
const significance = article => article.significance || (
  ['Final rule','Effective requirement'].includes(regulatoryStatus(article)) ? 'Action Required' :
  article.regulatoryWatch || ['Proposed rule','Enforcement action','Official notice'].includes(regulatoryStatus(article)) ||
  article.kind.includes('allegations') || article.status === 'Investigation reporting' ? 'Monitor' : 'Industry Intelligence');
const priorityScore = {High: 2, Moderate: 1, Informational: 0};
function rankedBriefs(entries) {
  const queue = [...entries].sort((a,b) => priorityScore[riskPriority(b)] - priorityScore[riskPriority(a)] ||
    (b.relevance?.score || 0) - (a.relevance?.score || 0) || b.date.localeCompare(a.date));
  const seen = new Set();
  return [...queue.filter(article => {
    if (seen.has(article.category)) return false;
    seen.add(article.category);
    return true;
  }), ...queue.filter((article,index) => queue.findIndex(item => item.category === article.category) !== index)];
}
const trackedRegulations = articles.filter(article => article.regulatoryWatch || regulatoryStatus(article));
const trackerStatus = article => regulatoryStatus(article) || 'Regulatory reporting';
for (const status of [...new Set(trackedRegulations.map(trackerStatus))].sort()) {
  find('tracker-status').add(new Option(status,status));
}
function renderWatch(select) {
  const terms = find('regulation-search').value.trim().toLowerCase().split(/\s+/);
  const status = find('tracker-status').value;
  const results = rankedBriefs(trackedRegulations.filter(article =>
    (!status || trackerStatus(article) === status) &&
    terms.every(term => searchableText(article).includes(term))));
  const shown = select(results);
  const target = find('watch-stories');
  target.replaceChildren();
  for (const article of shown) {
    const item = node('article','','headline');
    const facts = [trackerStatus(article),article.source,jurisdiction(article),dateText(article.date)];
    if (article.effective) facts.push('Effective ' + dateText(article.effective));
    if (article.comment) facts.push('Comments close ' + dateText(article.comment));
    item.append(briefLink(article),node('p',facts.join(' · '),'meta'));
    if (article.standard) item.append(node('p',article.standard,'meta'));
    target.append(item);
  }
  find('tracker-count').textContent = results.length
    ? 'Showing ' + shown.length + ' of ' + results.length + ' tracked developments'
    : 'No tracked developments match these filters.';
}
const insurancePatterns = {
  'Workers’ compensation': /workers.? compensation|compensation board|work injury/i,
  'Commercial auto': /commercial auto|fleet|truck/i,
  'General liability': /liability|negligence|scaffold.law/i,
  'Builders risk': /builder.?s risk|course of construction/i,
  'Risk transfer': /indemnity|additional insured|risk transfer|subcontractor/i,
  'Claims': /claim|lawsuit|loss/i,
  'Market conditions': /market|premium|capacity|renewal|rate/i,
};
const insuranceStory = article => inCategory(article,data.categories[5]) ||
  (article.kind === 'Appeal ruling' && /liability|insur|compensation|scaffold.law/i.test(searchableText(article)));
const desks = {
  utility: article => inCategory(article,data.categories[2]),
  electrical: article => inCategory(article,data.categories[3]),
  traffic: article => article.traffic || inCategory(article,data.categories[4]),
  environment: article => article.desk === 'environment' ||
    /stormwater|wildfire smoke|silica exposure|heat (?:stress|illness|exposure)|flood resilien|air quality/i.test(article.title),
  marine: article => article.desk === 'marine' || /dredg|marine construction|waterfront construction|crane barge|pile driving|work barge/i.test(article.title),
  market: article => article.desk === 'market' ||
    /construction spending|construction backlogs?|labor shortage|construction costs?|construction input prices?|contractor bankruptc|construction outlook/i.test(article.title),
  'equipment-recalls': article => article.desk === 'equipment-recalls',
  tech: article => article.desk === 'cyber' || inCategory(article,data.categories[8]) ||
    /ransomware|cybersecurity|cyberattack/i.test(article.title),
};
const safetyCategories = [0,1,2,3,8].map(index => data.categories[index]);
const safetyStory = article => article.safetyTrend || article.source === 'Safety+Health' ||
  safetyCategories.some(category => inCategory(article,category));
const publicPlans = {LI:"ny",NYC:"ny",NY:"ny",MA:'ma',CT:'ct',NJ:'nj',ME:'me',VI:'vi',STT:'vi',STX:'vi'};
const compensation = {LI:"https://www.wcb.ny.gov/",NYC:"https://www.wcb.ny.gov/",NY:"https://www.wcb.ny.gov/",
  FL:'https://www.myfloridacfo.com/division/wc', PA:'https://www.pa.gov/agencies/dli/programs-services/workers-compensation.html',
  VI:'https://www.vidol.gov/', STT:'https://www.vidol.gov/', STX:'https://www.vidol.gov/', US:'https://www.dol.gov/agencies/owcp', MA:'https://www.mass.gov/orgs/department-of-industrial-accidents',
  CT:'https://portal.ct.gov/wcc', OH:'https://info.bwc.ohio.gov/',
  GA:'https://sbwc.georgia.gov/', NJ:'https://www.nj.gov/labor/workerscompensation/',
  ME:'https://www.maine.gov/wcb/'
};
for (const [code,name] of Object.entries(data.regions)) find('region').add(new Option(name,code));
const requestedRegion = new URLSearchParams(location.search).get('region');
if (Object.hasOwn(data.regions,requestedRegion)) find('region').value = requestedRegion;
const longIslandRegions = new Set(['LI','NASSAU','SUFFOLK']);
function showRegion() {
  const code = find('region').value;
  const resources = find('region-resources');
  const plan = publicPlans[code];
  const scope = plan
    ? 'Federal OSHA covers most private-sector workers. The approved plan covers state or territorial and local government workers.'
    : 'Federal OSHA covers most private-sector workers.';
  const links = node('p','','meta');
  links.append(link(plan ? 'Public-sector OSHA plan' : 'Federal OSHA offices',
    plan ? 'https://www.osha.gov/stateplans/' + plan : 'https://www.osha.gov/contactus/bystate'),
    document.createTextNode(' · '),link('Workers’ compensation',compensation[code] || 'https://www.dol.gov/agencies/owcp'));
  const localResources = {
    LI:['New York Department of Labor','https://dol.ny.gov/'],
    NYC:['NYC Buildings','https://www.nyc.gov/site/buildings/'],
    NY:['New York Department of Labor','https://dol.ny.gov/'],
    VI:['Construction permits','https://dpnr.vi.gov/division-of-permits/what-we-do/'],
    STT:['USVI construction permits','https://dpnr.vi.gov/division-of-permits/what-we-do/'],
    STX:['USVI construction permits','https://dpnr.vi.gov/division-of-permits/what-we-do/'],
    NJ:['New Jersey Department of Labor','https://www.nj.gov/labor/'],
    CT:['Connecticut Department of Labor','https://portal.ct.gov/dol'],
    OH:['Ohio BWC safety grants','https://info.bwc.ohio.gov/for-employers/safety-services/safety-grants'],
    ME:['Maine SafetyWorks! training and consultation','https://www.maine.gov/labor/workplace_safety/index.shtml']
  };
  if (localResources[code]) links.append(document.createTextNode(' · '), link(...localResources[code]));
  resources.replaceChildren(node('p',scope,'meta'),links);
  if (longIslandRegions.has(code)) {
    const weather = data.sources.find(source => source.name === 'NWS New York/Upton');
    const notes = node('p',weather?.checkedAt ? 'Daily weather check · ' + stamp(weather.checkedAt) +
      (weather.ok ? '' : ' · Check failed') + '. ' : 'Daily weather check unavailable. ','meta');
    notes.append(link('Current NWS alerts','https://www.weather.gov/okx/'),
      document.createTextNode(' · '),link('Long Island field references','resources.html#library'));
    resources.append(notes);
  }
  const viewAll = document.querySelector('#regional .view-all');
  if (viewAll) viewAll.href = './?topic=regional&region=' + encodeURIComponent(code) + '#latest';
}
const week = periodStart(7);
const weeklyStory = article => !article.weatherAlert && article.datePrecision !== 'month' && article.date >= week && article.date <= today;
find('digest-dates').textContent = dateText(week) + ' to ' + dateText(today);
const dobLessons = dobNotices.filter(item => item.lesson).map(item => ({
  ...item, source:'NYC Department of Buildings', category:data.categories[1], jurisdiction:item.scope,
  regions:['NYC'], summary:item.action, impact:item.action, dobLesson:true,
}));
const weeklyArticles = [
  ...dobLessons.filter(weeklyStory),
  ...rankedBriefs(articles.filter(item => weeklyStory(item) && !lessonUrls.has(normalizeUrl(item.url)))),
].slice(0,12);
const fieldWatch = window.FIELD_WATCH || {statistics: [], dates: [], updates: []};
const calendarDayMs = 86_400_000;
// Pin the metric, period and version of each curated fact; the full statistics page tracks new releases.
const statisticRecords = new Map((data.statistics?.records || []).map(record => [
  JSON.stringify([record.metric,record.period,record.version]),record,
]));
const stats = (data.statistics?.rotation || []).map(fact => statisticRecords.get(JSON.stringify(fact))).filter(Boolean);
let statisticTimer;
let displayedStatisticDay;

function statisticDay(timestamp) {
  const {year,month,day} = Object.fromEntries(todayFormatter.formatToParts(timestamp).map(({type,value}) => [type,Number(value)]));
  return Date.UTC(year,month-1,day);
}

function renderDailyStatistic() {
  const now = Date.now();
  const day = statisticDay(now);
  if (displayedStatisticDay !== day) {
    if (stats.length) {
      const dayIndex = (day - Date.UTC(2026,11,15)) / calendarDayMs;
      const replacement = day === Date.UTC(2026,11,15) && statisticRecords.get(JSON.stringify(['ny-construction-fatal','2024',1]));
      const stat = replacement || stats[((dayIndex % stats.length) + stats.length) % stats.length];
      find('weekly-statistic').replaceChildren(
        node('p',stat.value.toLocaleString('en-US'),'weekly-stat-value'), node('p',stat.measure + (stat.unit.includes(' per ') ? ' · ' + stat.unit : '')),
        node('p',stat.period + ' · ' + stat.geography,'meta'), node('p',stat.takeaway),
        link('Original data or report',stat.url)
      );
    }
    displayedStatisticDay = day;
  }

  // Find the next Eastern midnight without assuming every day is 24 hours long.
  let before = now;
  let after = now + 26 * 60 * 60 * 1000;
  while (after - before > 1) {
    const middle = Math.floor((before + after) / 2);
    if (statisticDay(middle) === day) before = middle;
    else after = middle;
  }
  clearTimeout(statisticTimer);
  statisticTimer = setTimeout(renderDailyStatistic,Math.max(0,after - Date.now()));
}
renderDailyStatistic();
document.addEventListener('visibilitychange',() => {
  if (!document.hidden) renderDailyStatistic();
});

const [currentYear, currentMonth, currentDay] = today.split('-').map(Number);
const lastDayNextYear = new Date(Date.UTC(currentYear + 1,currentMonth,0)).getUTCDate();
const calendarEnd = new Date(Date.UTC(currentYear + 1,currentMonth - 1,
  Math.min(currentDay,lastDayNextYear))).toISOString().slice(0,10);
function dobNoticeRow(notice) {
  const row = node('article','','headline');
  row.append(node('p',[notice.kind,notice.scope,dateText(notice.date)].join(' · '),'meta'),
    link(notice.title,notice.url),node('p',notice.work.join(' · '),'meta'),node('p',notice.action));
  if (notice.complianceDate) {
    row.append(node('p',notice.dateKind + ' · ' + dateText(notice.complianceDate),'meta'));
  }
  if (notice.activeThrough) {
    row.append(node('p','Advisory window ends ' + dateText(notice.activeThrough) + ' ET','meta'));
  }
  return row;
}
let dobRenderedDay;
function renderDobNotices() {
  dobRenderedDay = todayFormatter.format(new Date());
  const easternDay = Object.fromEntries(todayFormatter.formatToParts(new Date()).map(({type,value}) => [type,value]));
  const day = [easternDay.year,easternDay.month,easternDay.day].join('-');
  const urgent = dobNotices.filter(item => item.activeFrom && item.activeFrom <= day && item.activeThrough >= day);
  const current = dobNotices.filter(item => !urgent.includes(item));
  find('dob-urgent').replaceChildren(...(urgent.length
    ? [node('h3','Active time-limited advisories'),...urgent.map(dobNoticeRow)] : []));
  find('dob-current').replaceChildren(...current.slice(0,6).map(dobNoticeRow));
  if (current.length > 6) {
    const older = node('details','');
    older.append(node('summary','More NYC DOB notices'),...current.slice(6).map(dobNoticeRow));
    find('dob-current').append(older);
  }
  if (!dobNotices.length) find('dob-current').append(node('p','No verified public DOB notices available.','meta'));
}
renderDobNotices();
window.setInterval(() => {
  if (todayFormatter.format(new Date()) !== dobRenderedDay) renderDobNotices();
},60_000);
document.addEventListener('visibilitychange',() => {
  if (!document.hidden) renderDobNotices();
});

const dobDates = dobNotices.filter(item => item.complianceDate).map(item => ({
  title:item.title,url:item.url,action:item.action,date:item.complianceDate,type:item.dateKind,jurisdiction:item.scope,
}));
const priorityDates = articles.filter(item => item.priorityRegulation).flatMap(item =>
  [['effective','Effective date'],['comment','Comment deadline']].filter(([field]) => item[field]).map(([field,type]) => ({
    title:item.title, url:item.url, date:item[field], type, jurisdiction:item.jurisdiction,
    action:item.impact, article:item,
  })));
const deadlines = [...fieldWatch.dates,...fieldWatch.updates.filter(entry => entry.date),...dobDates,...priorityDates]
  .map(entry => {
    const year = currentYear + (today.slice(5) > entry.monthDay ? 1 : 0);
    return {...entry, date:entry.date || year + '-' + entry.monthDay,
      article:entry.article || {title:entry.title,url:entry.url,linkOnly:true}};
  })
  .filter(entry => entry.date >= today && entry.date <= calendarEnd)
  .filter((entry,index,all) => all.findIndex(other => other.date === entry.date && other.url === entry.url && other.type === entry.type) === index)
  .sort((a,b) => a.date.localeCompare(b.date) || a.title.localeCompare(b.title));

const compactHomeCalendar = document.body.classList.contains('dashboard-home');
for (const [index,entry] of deadlines.entries()) {
  const row = node('div','','deadline');
  const time = node('time',dateText(entry.date,{month:'short',day:'numeric'}));
  time.dateTime = entry.date;
  const body = node('div','');
  body.append(node('p', [entry.type,entry.jurisdiction,entry.date.slice(0,4)].join(' · '),'meta'),
    link(entry.title,entry.url));
  if (entry.id) {
    body.append(node('p',entry.calendarAction),
      link('Read the regulatory update','#regulatory-' + entry.id));
  } else {
    body.append(node('p',entry.action));
  }
  row.append(time,body);
  if (compactHomeCalendar) {
    // A narrow homepage column contains only the next three dates. Keep every
    // date and its full action in the expanded panel spanning the whole page.
    find('calendar').append(row);
    if (index < 3) {
      const preview = node('div','','deadline compact-deadline');
      const previewTime = time.cloneNode(true);
      const previewBody = node('div','');
      previewBody.append(node('p',entry.type + ' · ' + entry.jurisdiction,'meta'),link(entry.title,entry.url));
      preview.append(previewTime,previewBody);
      find('calendar-preview').append(preview);
    }
  } else {
    find(index < 3 ? 'calendar-preview' : 'calendar').append(row);
  }
}
// The red alert strip is for required actions, not opportunities to comment.
// Keep the full chronological calendar and its three-date preview unchanged.
// Only explicit obligation types qualify. A rule’s effective date is not
// necessarily a compliance deadline; those dates stay in the full calendar
// and the existing rules/rulings and urgent-risk displays.
const mandatoryDateTypes = new Set([
  'Filing deadline','Posting deadline','Permit expiration','Registration deadline',
  'Payment deadline','Renewal deadline','Mandatory compliance date',
]);
const isMandatoryDate = entry => mandatoryDateTypes.has(entry.type)
  || (typeof entry.type === 'string' && entry.type.startsWith('Mandatory ') && !/comment/i.test(entry.type));
// Keep the summary count and red priority slot on the same obligation classifier.
const glanceThrough = new Date(today + 'T00:00:00Z');
glanceThrough.setUTCDate(glanceThrough.getUTCDate() + 90);
const glanceEnd = glanceThrough.toISOString().slice(0,10);
const dateInGlance = value => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)
  && value >= today && value <= glanceEnd;
const glanceDates = deadlines.filter(entry => isMandatoryDate(entry) && dateInGlance(entry.date));
// Count a published final rule with a future/current effective date, or a
// published proposed rule with an open comment deadline. A proposed effective
// date alone is not an established change, and an undated/historical item does
// not belong in this time-limited summary. Deduplicate by regulatory event.
const glanceRuleKeys = new Set();
const glanceRules = new Set(trackedRegulations.filter(article => {
  const status = regulatoryStatus(article);
  const dated = article.date <= today && (
    (['Final rule','Effective requirement'].includes(status) && dateInGlance(article.effective)) ||
    (status === 'Proposed rule' && dateInGlance(article.comment)));
  if (!dated) return false;
  const key = briefingEvent(article);
  if (glanceRuleKeys.has(key)) return false;
  glanceRuleKeys.add(key);
  return true;
}));
if (compactHomeCalendar) {
  find('glance-new').textContent = hasRefreshComparison ? String(newArchiveArticles.size) : '–';
  find('glance-mandatory').textContent = String(glanceDates.length);
  find('glance-regulatory').textContent = String(glanceRules.size);
  const comparison = hasRefreshComparison
    ? 'Archive comparison: ' + stamp(data.previousSuccess) + ' to ' + stamp(data.lastSuccess) + '. '
    : 'New-article comparison not available. ';
  find('glance-status').replaceChildren(document.createTextNode(
    comparison + 'Dated items through ' + dateText(glanceEnd) + '. Published snapshot only; verify applicability and coverage. '),
    link('Source Monitoring','sources.html#monitor'));
  const next = deadlines.find(isMandatoryDate);
  if (next) {
    const summary = node('article','','priority-item');
    summary.append(node('p',[next.type,dateText(next.date),next.jurisdiction].filter(Boolean).join(' · '),'meta'),
      link(next.title,next.url));
    find('priority-dates').append(summary);
  } else {
    find('priority-dates').append(node('p','No upcoming mandatory deadline verified in the published snapshot. Other dates are in the full calendar.','meta'));
  }
}
if (compactHomeCalendar ? !deadlines.length : deadlines.length <= 3) find('calendar').append(
  node('p','No additional verified dates through ' + dateText(calendarEnd) + '.','meta'));
if (!deadlines.length) {
  find('calendar-preview').append(node('p','No major upcoming compliance dates verified.','muted'));
}

const dobWatch = dobNotices.filter(item => item.watch && !item.complianceDate).map(item => ({
  id:'dob-' + item.id,title:item.title,url:item.url,action:item.action,jurisdiction:item.scope,status:item.watchStatus || item.kind,
}));
for (const update of [...fieldWatch.updates,...dobWatch]) {
  const item = node('article','','headline');
  item.id = 'regulatory-' + update.id;
  item.append(node('p',update.status + ' · ' + update.jurisdiction,'meta'),
    link(update.title,update.url),node('p',update.action));
  if (update.date >= today && update.date <= calendarEnd) {
    const date = node('time',dateText(update.date));
    date.dateTime = update.date;
    const caption = node('p',update.type + ' · ','meta');
    caption.append(date);
    item.append(caption);
  }
  find('regulatory-updates').append(item);
}
const calendarDisclosure = find('calendar-more');
calendarDisclosure.addEventListener('toggle', () => {
  if (!calendarDisclosure.querySelector('summary')) return;
  calendarDisclosure.querySelector('summary').textContent = calendarDisclosure.open
    ? 'Hide full calendar' : 'View full calendar';
});
function revealCalendarLink() {
  if (location.hash === '#deadlines' || location.hash === '#calendar-more' || location.hash.startsWith('#regulatory-')) {
    calendarDisclosure.open = true;
  }
}
revealCalendarLink();
window.addEventListener('hashchange',revealCalendarLink);
for (const anchor of document.querySelectorAll('a[href="#deadlines"], a[href="#calendar-more"]')) {
  anchor.addEventListener('click',() => { calendarDisclosure.open = true; });
}
const reviewGuidance = {
  0: ['Safety and Compliance','Check which crews, sites, and written procedures the publication covers.'],
  1: ['Safety and Field Operations','Review affected tasks and the controls described by the source.'],
  2: ['Utility Operations and Safety','Check utility markings, permit responsibilities, and work plans for applicable projects.'],
  3: ['Electrical Operations and Safety','Review applicable clearances, isolation procedures, and work plans.'],
  4: ['Fleet and Dispatch','Check affected routes, vehicles, and drivers before dispatch.'],
  5: ['Risk Management and Claims','Review policy terms, reporting deadlines, and open claims for applicability.'],
  6: ['Legal and Risk Management','Check whether the case affects contract terms, documentation, or active projects in the jurisdiction.'],
  7: ['Compliance and Project Management','Check the jurisdiction and which contracts, permits, or sites are affected.'],
  8: ['Safety, Equipment, and IT','Confirm whether the equipment or technology is in use and review the source instructions.'],
};
function reviewFor(article) {
  if (article.desk === 'equipment-recalls') return [
    'Safety, Equipment, and Procurement','Compare model details against inventory. If equipment matches, follow the recall instructions.'];
  if (article.desk === 'environment' || article.desk === 'marine') return [
    'Project Management and Safety','Review site permits and work plans for projects within the scope of the publication.'];
  if (article.linkOnly) return ['Labor Relations and Human Resources','Check whether the reported development applies to active agreements or sites.'];
  return reviewGuidance[data.categories.indexOf(article.category)] ||
    ['Project Management and Safety','Review the source for applicability to the work underway.'];
}
function briefingEligible(article) {
  const title = article.title;
  const subject = title + ' ' + article.summary;
  const field = Boolean(article.fieldApplicability?.length);
  if (article.linkOnly || /\b(?:awarded? (?:a |the )?contract|wins? (?:a |the )?contract|project award|appoints|hires|acquires)\b/i.test(title)) return false;
  if (article.category === data.categories[5] || article.kind === 'Broker analysis') {
    return /construction|contractor|builder.?s risk|work.?zone/i.test(subject)
      && /coverage|casualty|commercial auto|builder.?s risk|renewal|claim|workers.? comp|verdict/i.test(subject);
  }
  return Boolean(regulatoryStatus(article) || article.regulatoryWatch || article.caseStudy ||
    (field && /safety|hazard|strike|recall|injur|fatal|enforcement|compliance|violat/i.test(subject)) ||
    (article.category === data.categories[6] && /contractor|construction|worksite/i.test(subject)));
}
function briefingEvent(article) {
  return article.eventId || (article.document && 'document:' + article.document)
    || article.date + ':' + normalizeTitle(article.title.replace(/\b(?:centre|centres)\b/gi, word => word.replace(/re/i,'er')));
}
function groupBriefing(entries) {
  const groups = new Map();
  for (const article of entries) {
    const key = briefingEvent(article);
    if (!groups.has(key)) groups.set(key,[]);
    groups.get(key).push(article);
  }
  return [...groups.values()].map(items => {
    const [lead,...other] = [...items].sort((a,b) =>
      (b.relevance?.components?.authority || 0) - (a.relevance?.components?.authority || 0));
    const related = new Map();
    for (const article of [lead,...other]) {
      if (article !== lead && article.url !== lead.url) related.set(article.url,article.source + ' · ' + article.title);
      for (const [label,url] of article.relatedSources || []) {
        if (url !== lead.url && !related.has(url)) related.set(url,label);
      }
    }
    return {...lead,relatedSources:[...related].map(([url,label]) => [label,url])};
  });
}
const freshBriefing = data.previousSuccess && data.lastSuccess ? articles.filter(article =>
  (article.updatedAt || article.retrievedAt) > data.previousSuccess
    && (article.updatedAt || article.retrievedAt) <= data.lastSuccess
    && article.date <= today && (article.updatedAt || article.date >= periodStart(7))
    && briefingEligible(article)) : [];
const priorityBriefs = articles.filter(item => item.priorityRegulation && weeklyStory(item) &&
  Date.parse(item.updatedAt || item.retrievedAt) >= Date.now() - 86400000);
const recentEvents = new Set([...freshBriefing,...priorityBriefs].map(briefingEvent));
const dailyArticles = rankedBriefs(groupBriefing(articles.filter(article =>
  recentEvents.has(briefingEvent(article)) && briefingEligible(article))));
const dailyEmpty = data.previousSuccess
  ? 'No qualifying development was found in the sources checked successfully.'
  : 'A comparison will be available after two successful source updates.';
const upcomingLimit = new Date(today + 'T00:00:00Z');
upcomingLimit.setUTCDate(upcomingLimit.getUTCDate() + 14);
const urgentDates = deadlines.filter(entry => entry.date <= upcomingLimit.toISOString().slice(0,10) &&
  (entry.type.startsWith('Mandatory') ||
   (entry.type === 'Effective date' && regulatoryStatus(entry.article) === 'Final rule')));
const alerts = dailyArticles.filter(article => significance(article) === 'Action Required' && riskPriority(article) === 'High');
const criticalSection = find('critical-alerts');
criticalSection.hidden = !alerts.length && !urgentDates.length;
find('critical-status').textContent = criticalSection.hidden ?
  'No new critical developments or urgent effective dates identified in the published snapshot.' : '';
find('critical-status').hidden = !criticalSection.hidden;
const placed = new Set();
function primaryStories(entries, limit, seen = placed) {
  const selected = [];
  for (const article of entries) {
    if (selected.length >= limit) break;
    const keys = [normalizeUrl(article.url),briefingEvent(article)];
    if (keys.some(key => seen.has(key))) continue;
    keys.forEach(key => seen.add(key));
    selected.push(article);
  }
  return selected;
}
if (!criticalSection.hidden) {
  const active = primaryStories(alerts,Infinity);
  if (active.length) headlines('critical-stories',active);
  for (const entry of urgentDates) {
    if (!primaryStories([entry.article],1).length) continue;
    const item = node('div','','headline');
    item.append(briefLink(entry.article),node('p',entry.type + ' · ' + dateText(entry.date),'meta'));
    find('critical-stories').append(item);
  }
}
const morningStories = [...priorityBriefs,...primaryStories(dailyArticles.filter(article => !article.priorityRegulation),Infinity)];
function renderDaily(target, entries = dailyArticles, compact = false) {
  if (briefingIsStale()) target.append(node('p',
    'Stale briefing · the 6:00 a.m. Eastern source check is overdue. ' +
    (completedCheck ? 'Last confirmed check · ' + stamp(completedCheck) : 'No confirmed check has been published.'),
    'meta'));
  if (!compact && data.previousSuccess && data.lastSuccess) target.append(node('p',
    'Latest update window · ' + stamp(data.previousSuccess) + ' to ' + stamp(data.lastSuccess),'meta'));
  if (!entries.length) target.append(node('p',dailyArticles.length ? 'See Critical Developments above.' :
    data.sources.some(source => source.ok) ? dailyEmpty : 'No automated source could be checked on the last attempt.',
    compact ? 'briefing-quiet' : ''));
  const unavailable = [...data.sources,...Object.values(data.priorityChecks || {}).map(source =>
    ({...source,coverage:'Priority regulatory check'}))].filter(source => !source.ok);
  if (unavailable.length) {
    const affected = node('ul','','meta');
    for (const source of unavailable) affected.append(node('li',
      source.name + ' · ' + source.coverage + ' · Last successful check ' +
      (source.lastSuccess ? stamp(source.lastSuccess) : 'not recorded')));
    if (compact) {
      const coverage = node('details','','meta');
      coverage.append(node('summary',unavailable.length + ' source checks could not be completed'),affected);
      target.append(coverage);
    } else {
      target.append(node('p','Some coverage could not be checked. Previously verified articles remain in the archive.','meta'),affected);
    }
  }
  const manual = data.manualChecks || [];
  if (manual.length) {
    const gaps = node('p',manual.length + ' sources require manual verification. ','meta');
    gaps.append(link('See coverage gaps','sources.html#manual-checks'));
    target.append(gaps);
  }
  for (const article of entries) {
    const item = story(article);
    item.querySelector('details').open = true;
    const [department,nextStep] = reviewFor(article);
    item.append(node('p','Suggested review · ' + department + '. ' + nextStep));
    target.append(item);
  }
}
renderDaily(find('daily-stories'),morningStories,true);

const leadCandidates = articles.filter(article => article.featured && article.date >= periodStart(30));
const [featured] = primaryStories([...leadCandidates,...articles.filter(article => !article.weatherAlert)],1);
renderFeatured(featured);
const topCandidates = articles.filter(article => !article.weatherAlert && article.date >= periodStart(30) && article.date <= today);
const recentIncidents = topCandidates.filter(article => article.incidentSevere &&
  article.incidentDate >= periodStart(7) && article.incidentDate <= today)
  .sort((a,b) => b.incidentDate.localeCompare(a.incidentDate) ||
    Number(/fatal|died/i.test(b.incidentOutcome)) - Number(/fatal|died/i.test(a.incidentOutcome)));
const pinnedIncidents = primaryStories(recentIncidents,5,
  new Set(featured ? [normalizeUrl(featured.url),briefingEvent(featured)] : []));
for (const article of pinnedIncidents) {
  placed.add(normalizeUrl(article.url));
  placed.add(briefingEvent(article));
}
headlines('top',[...pinnedIncidents,...primaryStories(rankedBriefs(topCandidates),5-pinnedIncidents.length)],'li');

const subcontractors = data.subcontractors || [];
const subcontractorFilters = [
  [find('subcontractor-jurisdiction'),'jurisdiction'],
  [find('subcontractor-issue'),'issue'],
  [find('subcontractor-status'),'status'],
];
for (const [select,field] of subcontractorFilters) {
  const values = [...new Set(subcontractors.map(entry => entry[field]))];
  for (const value of values) select.add(new Option(field === 'jurisdiction' ? data.regions[value] || value : value,value));
  select.addEventListener('change',renderSubcontractors);
}
function renderSubcontractors() {
  const selected = subcontractors.filter(entry => subcontractorFilters.every(([control,field]) =>
    !control.value || control.value === entry[field]));
  find('subcontractor-count').textContent = selected.length ? selected.length + ' verified ' + (selected.length === 1 ? 'matter' : 'matters')
    : subcontractors.length ? 'No verified matters match these filters.' : 'No approved subcontractor matters published yet.';
  find('subcontractor-results').replaceChildren(...selected.map(entry => {
    const item = node('article','','headline');
    item.append(node('h4',entry.company),
      node('p',[entry.trade,entry.location,entry.issue,entry.status,dateText(entry.publicationDate)].filter(Boolean).join(' · '),'meta'),
      node('p',entry.summary), node('p','Review recommended · ' + entry.step),
      node('p','Verified ' + dateText(entry.verifiedDate) + ' · ' + entry.publisher + ' · Publication record ' + entry.recordId,'meta'),
      link(entry.title,entry.url));
    return item;
  }));
}
renderSubcontractors();

const topicStories = {
  safety: safetyStory,
  traffic: desks.traffic,
  insurance: insuranceStory,
  regional: article => article.regions?.length > 0,
  'union-labor': article => inCategory(article,laborCategory) || article.relevance?.areas?.includes('Union & Labor'),
  legal: article => inCategory(article,data.categories[6]),
  utility: desks.utility,
  electrical: desks.electrical,
  environment: desks.environment,
  marine: desks.marine,
  'case-studies': article => article.caseStudy || article.kind === 'Case study',
  technology: desks.tech,
  market: desks.market,
  'equipment-recalls': desks['equipment-recalls'],
  watch: article => article.regulatoryWatch || regulatoryStatus(article),
  digest: weeklyStory
};
// An always-visible desk preview is independent of the expandable directory
// and briefing placement. All stories come from the accepted public archive;
// separate desk links lead to the dedicated pages, with View all opening the
// corresponding unabridged archive filter.
if (compactHomeCalendar) {
  const editorialSeen = new Set();
  for (const topic of ['insurance','legal','traffic','utility']) {
    const entries = articles.filter(article => topicStories[topic](article) && !article.weatherAlert && !article.linkOnly
      && article.date <= today && (!article.trafficUntil || article.trafficUntil >= today)
      && !/\b(?:acquires|appoints|hires)\b/i.test(article.title));
    // The archive's fleet category is broad. Give road-specific safety and
    // compliance reporting precedence without removing other archived stories.
    if (topic === 'traffic') {
      const roadSpecific = article => Boolean(article.traffic) || /FMCSA|NHTSA/i.test(article.source)
        || /\b(?:fleet|traffic|driver|truck|trucking|road|roadway|highway|vehicle|work zone|work-zone|commercial motor vehicles?)\b/i.test(article.title);
      entries.sort((a,b) => Number(roadSpecific(b)) - Number(roadSpecific(a)) || b.date.localeCompare(a.date));
    }
    headlines('editorial-' + topic,primaryStories(entries,2,editorialSeen));
  }
}
function renderTopics() {
  const seen = new Set(placed);
  const select = entries => {
    const priority = entries.filter(item => item.priorityRegulation && weeklyStory(item)).slice(0,3);
    return [...priority,...primaryStories(entries.filter(item => !priority.includes(item)),3 - priority.length,seen)];
  };
  showRegion();
  const insurancePattern = insurancePatterns[find('insurance-topic').value];
  const region = find('region').value;
  for (const [topic,matches] of Object.entries(topicStories)) {
    if (topic === 'watch') {
      renderWatch(select);
      continue;
    }
    const target = ({regional:'region','union-labor':'workforce','case-studies':'case-study',technology:'tech'})[topic] || topic;
    const matchesControls = article => weatherActive(article) && (!article.weatherAlert || topic === 'regional') && (topic !== 'regional' || article.regions?.includes(region)) &&
      (topic !== 'insurance' || !insurancePattern || insurancePattern.test(searchableText(article)));
    const entries = topic === 'digest' ? weeklyArticles : articles.filter(article => matches(article) && matchesControls(article));
    if (topic === 'regional') entries.sort((a,b) => Number(Boolean(b.weatherAlert)) - Number(Boolean(a.weatherAlert)));
    if (topic === 'case-studies') {
      headlines(target + '-stories',primaryStories(entries,3,new Set()));
      continue;
    }
    headlines(target + '-stories',select(entries));
  }
}
for (const id of ['region','insurance-topic','tracker-status','regulation-search']) {
  find(id).addEventListener('input',renderTopics);
}
renderTopics();
for (const category of [...data.categories,laborCategory]) find('category').add(new Option(category,category));
const sourceNames = new Set([...articles.map(article => article.source),'LaborPress']);
for (const source of [...sourceNames].sort()) find('source-filter').add(new Option(source,source));
for (const year of new Set(articles.map(article => article.date.slice(0,4)))) find('year').add(new Option(year,year));
function searchableText(article) {
  return [...Object.values(article),jurisdiction(article)].join(' ').toLowerCase();
}
function articleDetails(article) {
  const details = node('details','');
  details.append(node('summary',article.linkOnly ? 'Why This Matters' : 'Why it matters'), node('p',article.impact));
  if (article.acceptance) {
    const audit = article.acceptance;
    details.append(node('p', 'Acceptance · ' + audit.decision + ' · Rules v' + audit.version + ' · Score ' + audit.score, 'meta'),
      node('p',audit.explanation,'meta'));
  }
  if (article.incidentDate) details.append(node('p','Incident date · ' + dateText(article.incidentDate)));
  if (article.incidentHazard) details.append(node('p','Hazard · ' + article.incidentHazard));
  if (article.incidentOutcome) details.append(node('p','Outcome · ' + article.incidentOutcome));
  for (const update of article.incidentUpdates || []) {
    const item = node('p',dateText(update.date) + ' · ' + update.kind + ' · ' + update.source + ' · ');
    item.append(link(update.title,update.url));
    details.append(item);
  }
  if (article.localPlaces?.length) details.append(node('p','Location · ' + article.localPlaces.join(', ')));
  if (article.expires) details.append(node('p','Expires · ' + stamp(article.expires)));
  if (article.status) details.append(node('p','Status · ' + article.status));
  if (article.officialText && article.officialText !== article.url) details.append(link("Official text on GovInfo",article.officialText));
  if (article.federalRegisterUrl) details.append(link("Federal Register listing",article.federalRegisterUrl));
  if (article.standard) details.append(node('p','Regulation or standard · ' + article.standard));
  if (article.effective) details.append(node('p','Effective · ' + dateText(article.effective)));
  if (regulatoryStatus(article)) details.append(node('p','Regulatory status · ' + regulatoryStatus(article)));
  if (article.relatedSources?.length) {
    const sources = node('ul','');
    for (const [title,url] of article.relatedSources) {
      const item = node('li','');
      item.append(link(title,url));
      sources.append(item);
    }
    details.append(sources);
  }
  if (article.comment) details.append(node('p','Comments close · ' + dateText(article.comment)));
  return details;
}
function story(article) {
  const card = node('article','','story');
  const title = node('h3','');
  title.append(briefLink(article));
  if (article.linkOnly) {
    card.append(node('p',[article.kind,article.risk].filter(Boolean).join(' · '),'kicker'),metadata(article),title,articleDetails(article),link('Read at LaborPress',article.url));
    return card;
  }
  card.append(node('span',article.kind,'kicker'), metadata(article), title, node('p',article.summary),
    node('p',article.category + ' · ' + significance(article) + ' · ' + riskPriority(article),'meta'), articleDetails(article), link('Original publication',article.url));
  return card;
}
const operationInputs = [];
for (const name of data.operations || []) {
  const label = node('label','');
  const input = node('input','');
  input.type = 'checkbox';
  input.value = name;
  label.append(input,document.createTextNode(' ' + name));
  find('operations').append(label);
  operationInputs.push(input);
  input.addEventListener('change',() => { limit = 12; render(); });
}
const fieldFilters = ['trade-filter','activity-filter','role-filter'].map(find);
const fieldLabels = ['All trades','All field activities','All field roles'];
function fieldValues(entry) {
  const [trade,activity] = entry.crew.split(' / ');
  return [trade,activity,entry.roles.map(role => role === 'Lineworker' ? ['Lineworker','Line Crew'] :
    role === 'Electrical Foreman' ? ['Foreman',role] : [role]).flat()];
}
const fieldEntries = new Map(articles.map(article => [article,(article.fieldApplicability || []).map(fieldValues)]));
const allFieldEntries = [...fieldEntries.values()].flat();
function matchesField(entry,selections) {
  return selections.every((value,index) => !value ||
    (index === 2 ? entry[index].includes(value) : entry[index] === value));
}
function updateFieldOptions() {
  for (const [index,input] of fieldFilters.entries()) {
    const prior = input.value;
    const parent = fieldFilters.slice(0,index).map(select => select.value);
    const choices = [...new Set(allFieldEntries.filter(entry => matchesField(entry,parent))
      .flatMap(entry => entry[index]).filter(Boolean))].sort();
    input.replaceChildren(new Option(fieldLabels[index],''),...choices.map(choice => new Option(choice,choice)));
    if (choices.includes(prior)) input.value = prior;
  }
}
updateFieldOptions();
for (const input of fieldFilters) input.addEventListener('change',() => {
  updateFieldOptions();
  limit = 12;
  render();
});
const archiveParams = new URLSearchParams(location.search);
const requestedTopic = archiveParams.get('topic');
const archiveTopic = Object.hasOwn(topicStories,requestedTopic) ? topicStories[requestedTopic] : null;
const archiveRefreshOnly = archiveParams.get('refresh') === 'latest';
const archiveUpcomingRulesOnly = requestedTopic === 'watch' && archiveParams.get('window') === 'upcoming';
if (archiveRefreshOnly || archiveUpcomingRulesOnly) {
  const filterNotice = find('archive-window');
  filterNotice.hidden = false;
  if (archiveRefreshOnly) {
    const note = hasRefreshComparison
      ? 'Articles first retrieved between ' + stamp(data.previousSuccess) + ' and ' + stamp(data.lastSuccess) + '. '
      : 'Comparison unavailable until two successful archive refreshes are recorded. ';
    filterNotice.append(document.createTextNode(note),link('Show all archive articles','./#latest'));
  } else {
    filterNotice.append(document.createTextNode('Final rules with effective dates or proposed rules with open comment deadlines through '
      + dateText(glanceEnd) + '. '),link('Show all tracked changes','?topic=watch#latest'),
      document.createTextNode(' · '),link('Regulatory Change Tracker','regulatory.html#watch'));
  }
}
let limit = 12;
find('all-operations').addEventListener('click',() => {
  operationInputs.forEach(input => { input.checked = false; });
  fieldFilters.forEach(input => { input.value = ''; });
  updateFieldOptions();
  limit = 12;
  render();
});
function render() {
  const terms = find('query').value.toLowerCase().trim().split(/\s+/);
  const category = find('category').value;
  const year = find('year').value;
  const source = find('source-filter').value;
  const operations = operationInputs.filter(input => input.checked).map(input => input.value);
  const fieldSelections = fieldFilters.map(input => input.value);
  const results = articles.filter(article => {
    const searchable = searchableText(article);
    return weatherActive(article) && (!archiveTopic || archiveTopic(article))
      && (!archiveRefreshOnly || newArchiveArticles.has(article))
      && (!archiveUpcomingRulesOnly || glanceRules.has(article))
      && (requestedTopic !== 'regional' || !Object.hasOwn(data.regions,requestedRegion) || article.regions?.includes(requestedRegion)) && (!fieldSelections.some(Boolean) || fieldEntries.get(article).some(entry => matchesField(entry,fieldSelections)))
      && (!operations.length || operations.some(area => article.relevance?.areas?.includes(area)))
      && (!category || inCategory(article,category)) && (!source || article.source === source) && (!year || article.date.startsWith(year))
      && terms.every(term => searchable.includes(term));
  });
  if (archiveTopic || archiveRefreshOnly || archiveUpcomingRulesOnly || terms[0] || category || source || year || operations.length || fieldSelections.some(Boolean)) {
    find('archive-results').open = true;
  }
  find('stories').replaceChildren(...results.slice(0,limit).map(story));
  find('count').textContent = results.length ? results.length + ' articles · Newest first' : 'No articles match these filters.';
  find('more').hidden = results.length <= limit;
}
for (const id of ['query','category','source-filter','year']) find(id).addEventListener('input', () => {limit = 12; render();});
find('more').addEventListener('click', () => {limit += 12; render();});
function showResults() {
  find('archive-results').open = true;
  find('latest-heading').focus();
  find('latest').scrollIntoView();
}
find('search-button').addEventListener('click',showResults);
find('query').addEventListener('keydown',event => {if (event.key === 'Enter') showResults();});
const brief = find('daily-brief');
brief.append(node('h1','HG Construction Risk Intelligence Hub'),node('h2','Daily Risk & Safety Briefing · ' + dateText(today)));
brief.append(node('p',find('status').textContent));
renderDaily(brief);
brief.append(node('h2','Upcoming deadlines'));
for (const entry of deadlines.slice(0,5)) brief.append(node('p',dateText(entry.date) + ' · ' + entry.type + ' · ' + entry.article.title));
const weekly = find('weekly-brief');
weekly.append(node('h1','HG Construction Risk Intelligence Hub'),node('h2','Weekly Risk & Safety Intelligence Brief'),
  node('p',dateText(week) + ' to ' + dateText(today)),node('h2','Executive summary'));
const executive = node('ul','');
for (const article of weeklyArticles.slice(0,3)) executive.append(node('li',article.title + ' · ' + significance(article)));
if (executive.children.length) weekly.append(executive);
else weekly.append(node('p','No qualifying developments in this period.'));
const groups = [
  ['NYC DOB enforcement lessons',a => a.dobLesson],
  ['Regional developments',a => a.regions?.some(code => code !== 'US')],
  ['Fleet and transportation',a => a.traffic || inCategory(a,data.categories[4])],
  ['OSHA and regulatory developments',a => regulatoryStatus(a) || inCategory(a,data.categories[0])],
  ['Union and labor developments',a => inCategory(a,laborCategory) || a.relevance?.areas?.includes('Union & Labor')],
  ['Insurance and liability',a => [5,6].some(i => inCategory(a,data.categories[i]))],
  ['Utility and excavation safety',a => [2,3].some(i => inCategory(a,data.categories[i]))],
  ['Emerging risks and technology',() => true],
];
const assigned = new Set();
for (const [heading,match] of groups) {
  const entries = weeklyArticles.filter(article => !assigned.has(article) && match(article));
  weekly.append(node('h2',heading));
  if (!entries.length) weekly.append(node('p','No qualifying developments in this period.'));
  for (const article of entries) {
    assigned.add(article);
    const entry = story(article);
    entry.querySelector('details').open = true;
    entry.append(node('p',article.url,'meta'));
    weekly.append(entry);
  }
}
weekly.append(node('h2','Upcoming compliance deadlines'));
for (const entry of deadlines.slice(0,6)) {
  const item = node('p',dateText(entry.date) + ' · ' + entry.type + ' · ');
  item.append(link(entry.article.title,entry.article.url));
  weekly.append(item);
}
find('print-button').addEventListener('click',() => {
  document.body.classList.remove('print-weekly');
  window.print();
});
find('print-weekly').addEventListener('click',() => {
  document.body.classList.add('print-weekly');
  window.print();
});
window.addEventListener('afterprint',() => document.body.classList.remove('print-weekly'));
find('last-updated').textContent = data.lastSuccess ? 'Last Updated · ' + stamp(data.lastSuccess)
  : 'No successful archive refresh recorded';
find('attempt').textContent = completedCheck ? 'Last completed source check · ' + stamp(completedCheck) : 'Source checks have not run.';
const successfulChecks = data.sources.filter(source => source.ok && !source.unverifiedLinks).length;
const unavailableChecks = data.sources.filter(source => !source.ok).length;
const partialChecks = data.sources.filter(source => source.ok && source.unverifiedLinks).length;
find('source-check-summary').textContent = data.sources.length
  ? successfulChecks + (successfulChecks === 1 ? ' source' : ' sources') +
    ' fully checked · ' + unavailableChecks + ' unavailable' + (partialChecks ? ' · ' + partialChecks + ' partial' : '')
  : 'No automated source results recorded.';
if (data.manualChecks?.length) find('source-check-summary').append(
  document.createTextNode(' · ' + data.manualChecks.length + ' manual verification'));
const sourceDisclosure = find('source-disclosure');
sourceDisclosure.addEventListener('toggle', () => {
  sourceDisclosure.querySelector('summary').textContent = sourceDisclosure.open ? 'Hide sources' : 'Show all sources';
});
for (const source of data.sources) {
  const line = node('li','');
  line.append(link(source.name,source.website || source.url), document.createTextNode(' · ' +
    (source.ok ? (source.unverifiedLinks ? 'Partial coverage · candidate links awaiting verification'
      : source.added || source.updated ? 'Checked · new or updated qualifying items'
      : source.discovered === 0 ? 'Checked · no records detected' : 'Checked · no qualifying updates')
      : source.outcome === 'parse-failed' ? 'Could not parse source response · ' + source.error
      : source.outcome === 'processing-failed' ? 'Source processing failed · ' + source.error : source.pendingVerification
      ? 'Automation candidate · verification incomplete · ' + source.error : 'Unavailable · ' + source.error) +
    (source.checkedAt ? ' · Last attempt ' + stamp(source.checkedAt) : '') +
    (source.lastSuccess ? ' · Last success ' + stamp(source.lastSuccess) : '')));
  if (source.method) line.append(document.createTextNode(' · ' + source.classification + ' · ' + source.coverage + ' · '), link(source.method,source.url));
  if (source.unverifiedLinks) line.append(document.createTextNode(' · ' + source.unverifiedLinks + ' unverified article links skipped'));
  find('source-list').append(line);
}
for (const source of data.manualChecks || []) {
  const line = node('li','');
  line.append(link(source.name,source.website),document.createTextNode(
    ' · Manual verification · ' + source.coverage + ' · ' + source.reason +
    (source.checkedAt ? ' · Last automated attempt ' + stamp(source.checkedAt) : '') +
    (source.lastSuccess ? ' · Last successful check ' + stamp(source.lastSuccess) : '')));
  find('source-list').append(line);
}
for (const [name,url,classification,coverage,status] of data.referenceSources || []) {
  const line = node('li','');
  line.append(link(name,url),document.createTextNode(' · ' + [classification,coverage,status].join(' · ')));
  find('source-list').append(line);
}
const laborSource = node('li','');
laborSource.append(link('LaborPress','https://www.laborpress.org/'),document.createTextNode(' · Curated links, reviewed Dec 2, 2026'));
if (!data.referenceSources) find('source-list').append(laborSource);
function revealArchive() {
  if (location.hash === '#latest') find('archive-results').open = true;
}
window.addEventListener('hashchange',revealArchive);
revealArchive();
render();

for (const article of articles.filter(item => item.weatherAlert)) {
  const remaining = Date.parse(article.expires) - Date.now();
  if (remaining > 0 && remaining <= 2_147_483_647) {
    setTimeout(() => { renderTopics(); render(); },remaining + 1);
  }
}
