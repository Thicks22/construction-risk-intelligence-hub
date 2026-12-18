'use strict';

(() => {
  const data = window.HUB_DATA;
  const find = id => document.getElementById(id);
  const element = (tag,text = '',className = '') => Object.assign(document.createElement(tag), {textContent:text,className});
  const link = (label,url) => Object.assign(element('a',label),{href:url});
  const isPublicLink = url => typeof url === 'string' && /^https:\/\//i.test(url);
  const dateText = (date,options = {dateStyle:'medium'}) =>
    new Intl.DateTimeFormat('en-US',{...options,timeZone:'UTC'}).format(new Date(date));
  const operatingAreas = new Set(['LI','NYC','NY','CT','MA','ME','PA','GA','FL','VI','STT','STX','STJ']);
  const technology = /ground[- ]penetrating radar|\bGPR\b|electromagnetic locat|(?:hydro|vacuum)[- ]?excavat|hydrovac|subsurface utility engineering|digital utility map|utility locating (?:equipment|technology)/i;
  const subject = /excavat|trench|\b811\b|safe digging|utility (?:strike|damage|locat)|(?:buried|underground) (?:utilit|electri|power|gas|cable|infrastructure)|sewer[- ]line|pipeline (?:damage|safety|incident)/i;
  const utility = 'Utility infrastructure and excavation';
  const eligible = article => isPublicLink(article.url) &&
    (article.category === utility || article.extraCategories?.includes(utility) ||
      (article.relevance?.areas?.includes('Underground Utilities') &&
        subject.test([article.title,article.summary,article.incidentHazard].join(' '))) ||
      technology.test(article.title));
  const local = article => article.regions?.some(code => operatingAreas.has(code));
  // Give coverage in operating areas a modest recency boost while keeping national news in the same feed.
  const rankingDate = article => Date.parse(article.date) + (local(article) ? 3 * 86400000 : 0);
  const latest = data.articles.filter(eligible).sort((a,b) => rankingDate(b) - rankingDate(a) ||
    (b.relevance?.score || 0) - (a.relevance?.score || 0));


  function story(article) {
    const card = element('article','','story');
    const title = element('h3');
    const geography = (article.regions || []).map(code => data.regions?.[code] || code).join(', ');
    title.append(link(article.title,article.url));
    card.append(element('p',article.kind,'kicker'),
      element('p',[dateText(article.date,article.datePrecision === 'month' ? {year:'numeric',month:'long'} : undefined),
        article.source,geography].filter(Boolean).join(' · '),'meta'), title,element('p',article.summary));
    const details = element('details');
    details.append(element('summary','Why it matters'),element('p',article.impact));
    for (const [label,value] of [
      ['Status',article.status],['Regulation or standard',article.standard],
      ['Effective',article.effective && dateText(article.effective)],
      ['Comments close',article.comment && dateText(article.comment)],
    ]) {
      if (value) details.append(element('p',label + ' · ' + value));
    }
    card.append(details,link('Original publication',article.url));
    return card;
  }

  function populate(target, articles, emptyMessage) {
    find(target).replaceChildren(...(articles.length ? articles.map(story) : [element('p',emptyMessage)]));
  }

  populate('utility-news',latest.slice(0,12),'No qualifying utility stories in the published archive.');
  populate('utility-technology-news',latest.filter(article => technology.test(article.title)).slice(0,4),
    'No qualifying locating technology stories in the current archive.');
  const completed = data.lastCompleted || data.lastAttempt;
  find('source-completed').textContent = completed ? 'Hub source check completed ' +
    new Intl.DateTimeFormat('en-US',{dateStyle:'medium',timeStyle:'short',timeZone:'America/New_York'}).format(new Date(completed)) + ' ET' :
    'Showing the published Hub archive.';
  const metrics = new Map();
  for (const record of data.statistics?.records || []) {
    if (record.topic === 'Excavation and utilities' && isPublicLink(record.url)) {
      metrics.set(record.metric + ':' + record.period,record);
    }
  }
  for (const metric of [...metrics.values()].sort((a,b) => b.period.localeCompare(a.period,'en',{numeric:true}))) {
    const row = element('article','','headline');
    const title = element('h3');
    title.append(link(metric.measure,metric.url));
    const release = metric.releaseDate ? dateText(metric.releaseDate,metric.releasePrecision === 'month' ?
      {month:'long',year:'numeric'} : undefined) : 'Release date not supplied';
    row.append(title, element('p',new Intl.NumberFormat('en-US').format(metric.value) + ' ' + metric.unit),
      element('p',[metric.period,metric.geography,metric.agency,release].join(' · '),'meta'),
      element('p',metric.population),element('p',metric.takeaway));
    find('utility-figures').append(row);
  }
})();
