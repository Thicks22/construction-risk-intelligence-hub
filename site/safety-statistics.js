'use strict';

(() => {
  const data = window.HUB_DATA.statistics;
  const find = id => document.getElementById(id);
  const element = (tag, text, className) => {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const link = (label, url) => {
    const node = element('a', label);
    node.href = url;
    return node;
  };
  const dateText = date => new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium', timeZone: 'UTC'
  }).format(new Date(date));
  const timestamp = value => value ? new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/New_York'
  }).format(new Date(value)) + ' ET' : 'No check recorded';
  const releaseDate = record => {
    if (!record.releaseDate) return 'Not stated by publisher';
    if (record.releasePrecision === 'month') return new Intl.DateTimeFormat('en-US', {
      month: 'long', year: 'numeric', timeZone: 'UTC'
    }).format(new Date(record.releaseDate));
    return dateText(record.releaseDate);
  };
  const comparePeriod = (a,b) => a.localeCompare(b,'en',{numeric:true});
  if (!data) {
    find('status').textContent = 'Safety Statistics is awaiting its first published refresh.';
    return;
  }

  find('status').textContent = 'Last checked · ' + timestamp(data.lastChecked) +
    ' | Last updated · ' + timestamp(data.lastUpdated);

  const latestPerPeriod = new Map();
  for (const record of data.records) latestPerPeriod.set(record.metric + ':' + record.period, record);
  const records = [...latestPerPeriod.values()];
  const latestByMetric = new Map();
  for (const record of records) {
    const previous = latestByMetric.get(record.metric);
    if (!previous || comparePeriod(record.period,previous.period) >= 0) latestByMetric.set(record.metric,record);
  }

  // Compare the same SOII period across four private-construction industries.
  // Never mix reporting periods or substitute missing rates with zero.
  function renderConstructionBenchmarks() {
    const industries = [
      ['Construction (23)', 'private-construction'],
      ['Heavy and civil engineering (237)', 'private-heavy-civil'],
      ['Utility system construction (2371)', 'private-utility-system'],
      ['Highway, street and bridge (2373)', 'private-highway-street-bridge']
    ];
    const expectedMetrics = industries.flatMap(([,prefix]) => [prefix + '-recordable-rate', prefix + '-dart-rate']);
    const period = [...new Set(records.map(record => record.period))].sort(comparePeriod).reverse()
      .find(year => expectedMetrics.every(metric => latestPerPeriod.has(metric + ':' + year)));
    if (!period) return;
    const section = find('construction-benchmarks');
    const wrapper = element('div','','benchmark-table');
    const table = element('table','');
    table.append(element('caption',period + ' BLS national private-industry rates · Cases per 100 full-time equivalent workers','meta'));
    const head = table.createTHead().insertRow();
    for (const title of ['Industry (NAICS)','Total recordable (TRC / TCIR)','DART']) {
      const th = element('th',title); th.scope = 'col'; head.append(th);
    }
    const body = table.createTBody();
    for (const [label,prefix] of industries) {
      const row = body.insertRow();
      const name = element('th',label); name.scope = 'row'; row.append(name);
      for (const kind of ['recordable','dart']) {
        const record = latestPerPeriod.get(prefix + '-' + kind + '-rate:' + period);
        row.append(element('td',record.value.toFixed(1)));
      }
    }
    wrapper.append(table);
    const original = latestPerPeriod.get('private-construction-dart-rate:' + period);
    section.append(element('h3','Construction industry injury and illness benchmarks'),wrapper,
      element('p','TRC counts all recordable cases; DART counts the subset involving days away from work, restricted work, or job transfer. Rates normalize cases by employee hours: (cases × 200,000) / total hours worked. These are industry comparison rates, not Haugland incident or workers’ compensation claim counts.'),
      link('Original BLS national Table 1',original.url));
    section.hidden = false;
  }
  renderConstructionBenchmarks();

  function renderRecord(record, includeDetails) {
    const publisher = data.sources.find(source => source.metrics.includes(record.metric));
    const unit = record.value === 1 ? ({fatalities:'fatality', injuries:'injury', incidents:'incident'}[record.unit] || record.unit) : record.unit;
    const card = element('article','','stat-card');
    card.append(element('h3',record.measure),element('p',record.value.toLocaleString('en-US') + ' ' + unit,'stat-value'),
      element('p',[record.period,record.geography,record.agency].join(' · '),'meta'),
      element('p','Release or source snapshot · ' + releaseDate(record),'meta'),
      element('p',record.population),element('p',record.status,'meta'),element('p',record.takeaway),
      link('Original agency source',publisher?.url || record.url));
    if (!includeDetails) return card;

    const versions = data.records.filter(other => other.metric === record.metric &&
      other.period === record.period && other.version < record.version).reverse();
    if (versions.length) {
      const history = element('details','');
      history.append(element('summary','Prior versions'));
      for (const prior of versions) history.append(element('p',prior.value.toLocaleString('en-US') + ' ' +
        prior.unit + ' · Published ' + releaseDate(prior) + ' · Verified ' + timestamp(prior.verifiedAt)));
      card.append(history);
    }
    const comparable = records.filter(other => other.metric === record.metric && other.unit === record.unit &&
      other.population === record.population && other.geography === record.geography && other.agency === record.agency &&
      comparePeriod(other.period,record.period) <= 0)
      .sort((a,b) => comparePeriod(a.period,b.period)).slice(-4);
    if (comparable.length > 1) {
      const chart = element('details','');
      chart.append(element('summary','Comparable reporting periods'));
      const max = Math.max(...comparable.map(item => item.value),1);
      for (const item of comparable) {
        const label = element('p',item.period + ' · ' + item.value.toLocaleString('en-US') + ' ' + item.unit);
        const bar = document.createElement('meter');
        bar.min = 0;
        bar.max = max;
        bar.value = item.value;
        bar.setAttribute('aria-label',label.textContent);
        chart.append(label,bar);
      }
      card.append(chart);
    }
    return card;
  }

  const recent = records.filter(record => record.releaseDate)
    .sort((a,b) => b.releaseDate.localeCompare(a.releaseDate) || comparePeriod(b.period,a.period));
  const releaseKeys = new Set();
  for (const record of recent) {
    const key = record.url + '|' + record.releaseDate;
    if (releaseKeys.has(key)) continue;
    releaseKeys.add(key);
    find('latest-statistics').append(renderRecord(record,false));
    if (releaseKeys.size === 4) break;
  }
  if (!releaseKeys.size) find('latest-statistics').append(element('p','No dated releases are available.'));

  const fields = ['geography','topic','agency','period'];
  for (const field of fields) {
    const select = find('stat-' + field);
    select.add(new Option('All',''));
    const values = [...new Set(records.map(record => record[field]))].sort(comparePeriod);
    for (const value of (field === 'period' ? values.reverse() : values)) select.add(new Option(value,value));
    select.addEventListener('change',renderTopics);
  }
  function renderTopics() {
    const period = find('stat-period').value;
    const pool = period ? records : [...latestByMetric.values()];
    const filtered = pool.filter(record => fields.every(field => {
      const value = find('stat-' + field).value;
      return !value || value === record[field];
    }));
    const topics = find('stat-topics');
    topics.replaceChildren();
    find('stat-count').textContent = filtered.length + (filtered.length === 1 ? ' statistic' : ' statistics') +
      (period ? '' : ' · latest period per measure');
    for (const topic of [...new Set(filtered.map(record => record.topic))].sort()) {
      const section = element('section','');
      const grid = element('div','','stat-grid');
      for (const record of filtered.filter(item => item.topic === topic)) grid.append(renderRecord(record,true));
      section.append(element('h3',topic),grid);
      topics.append(section);
    }
    if (!filtered.length) topics.append(element('p','No statistics match these filters.'));
  }
  renderTopics();

  for (const source of data.sources) {
    const status = data.checks[source.id];
    const item = element('li','');
    item.append(link(source.agency,source.endpoint),' · ' + source.method);
    if (status) {
      item.append(' · ' + status.outcome + ' · Last checked ' + timestamp(status.lastChecked));
      if (status.lastSuccess && !['Updated','No change'].includes(status.outcome)) {
        item.append(' · Last successful check ' + timestamp(status.lastSuccess));
      }
    }
    find('stat-sources').append(item);
  }
})();
