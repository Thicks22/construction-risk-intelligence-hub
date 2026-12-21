'use strict';

(() => {
  const find = id => document.getElementById(id);
  const dateInput = find('camera-date');
  const search = find('camera-search');
  const results = find('camera-results');
  const mapStatus = find('camera-map-status');
  const controls = [...document.querySelectorAll('[data-camera-region]')];
  const layerInputs = [...document.querySelectorAll('.camera-layers input')];
  const countyGroups = {
    li: ['nassau','suffolk'],
    nyc: ['bronx','kings','new york','queens','richmond']
  };
  const labels = zoneHealth.names;
  const colors = {live:'#a33d17',workzone:'#234f73',school:'#446e3c',roadwork:'#714d18'};
  const dateFormatter = new Intl.DateTimeFormat('en-US',{dateStyle:'medium',timeZone:'UTC'});
  const clockFormatter = new Intl.DateTimeFormat('en-US',{dateStyle:'medium',timeStyle:'short',timeZone:'America/New_York'});
  const easternDay = new Intl.DateTimeFormat('en-CA',{
    year:'numeric',month:'2-digit',day:'2-digit',timeZone:'America/New_York'
  });
  const today = () => {
    const parts = Object.fromEntries(easternDay.formatToParts(new Date()).map(({type,value}) => [type,value]));
    return [parts.year,parts.month,parts.day].join('-');
  };
  const dateText = value => dateFormatter.format(new Date(value));
  const timestamp = value => value ? clockFormatter.format(new Date(value)) + ' ET' : 'Not recorded';
  const normalize = value => value.toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
  const create = (tag,text,className) => {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const link = (text,address) => {
    const node = create('a',text);
    node.href = address;
    return node;
  };

  let mode = 'today';
  let region = 'all';
  let snapshot, live;
  let selected;
  let limit = 30;
  let matches = [];
  let map;
  let shapes;
  let loading = false;
  let tileFailure = false;
  const layers = new Map();
  const cards = new Map();
  const more = find('camera-more');

  if (window.L) {
    map = L.map('camera-map',{scrollWheelZoom:false}).setView([42.9,-75.4],6);
    const tiles = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{
      maxZoom:19,
      attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
    }).addTo(map);
    shapes = L.featureGroup().addTo(map);
    tiles.on('tileerror',() => {
      tileFailure = true;
      mapStatus.textContent = 'Some base map tiles are unavailable. Mapped locations and the directory still work.';
    });
  } else {
    find('camera-map').hidden = true;
    mapStatus.textContent = 'Map unavailable. Use the schedule directory.';
  }

  function select(id, fromMap) {
    selected = id;
    if (fromMap && !cards.has(id)) {
      limit = Math.max(limit,matches.findIndex(feature => feature.id === id)+1);
      renderDirectory();
    }
    for (const [key,{layer,p}] of layers) {
      layer.setStyle({color:key === id ? '#973426' : colors[p.layer],weight:key === id ? 6 : 3});
      if (key === id) layer.bringToFront();
    }
    for (const [key,button] of cards) button.setAttribute('aria-pressed',String(key === id));
    const mapped = layers.get(id)?.layer;
    if (fromMap) {
      const button = cards.get(id);
      if (button) {
        button.focus({preventScroll:true});
        button.scrollIntoView({block:'center'});
      }
    } else if (mapped && map) {
      if (mapped.getBounds) map.fitBounds(mapped.getBounds(),{maxZoom:15,padding:[24,24]});
      else map.setView(mapped.getLatLng(),13);
      if (matchMedia('(max-width:800px)').matches) find('camera-map-section').scrollIntoView({block:'start'});
    }
  }

  function renderDirectory() {
    results.replaceChildren();
    cards.clear();
    for (const feature of matches.slice(0,limit)) {
      const p = feature.properties;
      const item = create('article','','headline camera-entry');
      item.append(create('h4',[p.route,p.county].filter(Boolean).join(' · ')),
        create('p',[p.status,p.municipality,p.direction].filter(Boolean).join(' · '),'meta'),
        create('p',p.location));
      if (p.layer==='workzone') {
        item.append(create('p',zoneHealth.crossCheck(p,live,today()),'meta'));
        if (feature.geometry) item.append(create('p',/^(Approximate|Verified)/.test(p.precision) ?
          p.precision : 'Verified · '+p.precision,'meta'));
      }
      if (p.layer==='live') item.append(liveDetails(p));
      else if (p.start) item.append(create('p',dateText(p.start) +
        (p.end === p.start ? '' : ' – ' + dateText(p.end)),'meta'));
      if (p.note) item.append(create('p',p.note,'meta'));
      item.append(link('Official source',p.source));
      if (feature.geometry) {
        if (p.layer!=='workzone' && p.precision) item.append(create('p',p.precision,'meta'));
        if (map) {
          const button = create('button','Highlight on map');
          button.type = 'button';
          button.setAttribute('aria-label','Highlight on map: ' + p.route + ' · ' + p.location);
          button.setAttribute('aria-pressed',String(feature.id === selected));
          button.addEventListener('click',() => select(feature.id,false));
          cards.set(feature.id,button);
          item.append(button);
        }
      } else item.append(create('p','Not mapped · no verified geometry','meta'));
      results.append(item);
    }
    more.hidden = matches.length <= limit;
  }

  function liveDetails(p) {
    const block=create('div','','meta');
    block.append(create('p','Start '+timestamp(p.begins)+' · Planned end '+timestamp(p.plannedEnd)),
      create('p',[p.impact,...p.lanes].filter(Boolean).join(' · ')),
      create('p','Last updated · '+timestamp(p.lastUpdated)));
    if (zoneHealth.stale(live.metadata)) block.append('Data may be out of date');
    return block;
  }

  function showMapEntry(feature, point) {
    const p=feature.properties;
    if (p.layer==='live') {
      const popup=create('div','');
      popup.append(create('strong',[p.route,p.direction,p.county].filter(Boolean).join(' · ')),
        create('p',p.location),liveDetails(p),link('Official source',p.source));
      const open=create('button','Show directory entry');
      open.onclick=()=>select(feature.id,true);
      popup.append(open);
      L.popup().setLatLng(point).setContent(popup).openOn(map);
      return;
    }
    const group = feature.properties.mapGroup;
    const peers = group ? matches.filter(item => item.properties.mapGroup === group) : [];
    if (peers.length < 2) {
      select(feature.id,true);
      return;
    }
    const choices = create('div','');
    for (const peer of peers) {
      const button = create('button',peer.properties.direction || peer.properties.location);
      button.type = 'button';
      button.addEventListener('click',() => {
        map.closePopup();
        select(peer.id,true);
      });
      choices.append(button);
    }
    L.popup().setLatLng(point).setContent(choices).openOn(map);
  }

  function render() {
    if (!snapshot) return;
    const day = today();
    const date = mode === 'today' ? day : dateInput.value;
    if (mode === 'today') dateInput.value = date;
    const enabled = new Set(layerInputs.filter(input => input.checked).map(input => input.value));
    const words = normalize(search.value).split(' ').filter(Boolean);
    const all = [...snapshot.features,...(live?.features || []),...Object.values(snapshot.layers || {}).flatMap(layer => layer.features)];
    const dated = all.filter(({properties:p}) => enabled.has(p.layer) &&
      (p.layer!=='live' || mode!=='today' || (Date.parse(p.begins)<=Date.now() && Date.now()<Date.parse(p.plannedEnd))) &&
      (!p.start || (mode === 'upcoming' ? p.end > day : p.start <= date && p.end >= date)));
    const area = dated.filter(({properties:p}) => region === 'all' || countyGroups[region].includes(p.county.toLowerCase()));
    matches = area.filter(({properties:p}) => {
      const alternate = p.route.replace(/^I-/, 'Interstate ').replace(/^NY /,'State Route ');
      const text = normalize([p.county,p.municipality,p.route,alternate,p.location,p.direction].join(' '));
      return words.every(word => text.includes(word));
    });

    layers.clear();
    shapes?.clearLayers();
    if (map) {
      for (const feature of matches.filter(item => item.geometry)) {
        const color = colors[feature.properties.layer];
        L.geoJSON(feature,{
          style:{color,weight:3},
          pointToLayer:(_,latlng) => L.circleMarker(latlng,{radius:8,color,fillOpacity:.65,weight:3}),
          onEachFeature:(_,layer) => {
            layers.set(feature.id,{layer,p:feature.properties});
            layer.on('click',event => showMapEntry(feature,event.latlng));
          }
        }).eachLayer(layer => shapes.addLayer(layer));
      }
      if (layers.size) map.fitBounds(shapes.getBounds(),{maxZoom:13,padding:[26,26]});
      const active = layers.get(selected);
      if (active) {
        active.layer.setStyle({color:'#973426',weight:6});
        active.layer.bringToFront();
      }
      if (!tileFailure) mapStatus.textContent = layers.size + ' mapped of ' + matches.length + ' matching entries';
    }
    renderDirectory();
    const inSchedule = mode === 'upcoming'
      ? snapshot.schedule.lastDate > day
      : snapshot.schedule.firstDate <= date && date <= snapshot.schedule.lastDate;
    const message = [];
    find('live-status').textContent=enabled.has('live') ? 'Live NYSDOT work zones · '+
      (live ? zoneHealth.status('live',live.metadata,timestamp) : 'Unavailable') : '';
    if (enabled.has('workzone') && !inSchedule) message.push(snapshot.schedule.status === 'verified'
      ? (mode === 'upcoming' ? 'No published upcoming NYSDOT schedule is available.' : 'No published schedule available for this date.')
      : 'The last verified NYSDOT posting has no schedule for this selection.');
    if (!enabled.size) message.push('Select at least one layer.');
    else if (!area.length || (enabled.has('school') && !area.some(item => item.properties.layer === 'school'))) {
      if (enabled.has('school') && area.length) message.push('School zones: No verified location data for this area.');
      else message.push('No verified location data for this area.');
    }
    if (area.length && !matches.length) message.push('No entries match your search.');
    if (matches.length) message.push(matches.length + (matches.length === 1 ? ' matching entry.' : ' matching entries.'));
    find('camera-results-status').textContent = message.join(' ');
  }

  function resetSelection() {
    selected = null;
    limit = 30;
    render();
  }
  function changeMode(next) {
    mode = next;
    find('camera-today').setAttribute('aria-pressed',String(mode === 'today'));
    find('camera-upcoming').setAttribute('aria-pressed',String(mode === 'upcoming'));
    resetSelection();
  }
  dateInput.value = today();
  find('camera-today').addEventListener('click',() => changeMode('today'));
  find('camera-upcoming').addEventListener('click',() => changeMode('upcoming'));
  dateInput.addEventListener('change',() => changeMode(dateInput.value ? 'date' : 'today'));
  search.addEventListener('input',resetSelection);
  for (const input of layerInputs) input.addEventListener('change',resetSelection);
  for (const control of controls) control.addEventListener('click',() => {
    region = control.dataset.cameraRegion;
    for (const button of controls) button.setAttribute('aria-pressed',String(button === control));
    resetSelection();
  });
  more.addEventListener('click',() => {
    limit += 30;
    renderDirectory();
  });

  function sourceStatus(next) {
    const meta = next.schedule;
    find('camera-pdf').replaceChildren();
    if (meta.pdf) find('camera-pdf').append(' · ',link('Read posted schedule PDF',meta.pdf));
    find('camera-schedule-status').textContent = [
      meta.firstDate ? 'NYSDOT posted dates ' + dateText(meta.firstDate) + ' – ' + dateText(meta.lastDate) : 'No schedule verified yet',
      zoneHealth.status('workzone',meta,timestamp),
      meta.status === 'unavailable' ? 'Official posting unavailable; showing the last verified schedule.' : '',
      zoneHealth.ended(meta,today(),dateText)
    ].filter(Boolean).join(' | ');
    const list = find('camera-layer-sources');
    list.replaceChildren();
    for (const [key,metadata] of [['workzone',meta],...(live ? [['live',live.metadata]] : []),...Object.entries(next.layers || {}).map(([key,value]) => [key,value.metadata])]) {
      const item = create('li','');
      item.append(link(labels[key],metadata.source),' · '+zoneHealth.status(key,metadata,timestamp));
      if (key === 'roadwork' && metadata.lastChecked && easternDay.format(new Date(metadata.lastChecked)) !== easternDay.format(new Date())) {
        item.append(' · Last checked before today');
      }
      list.append(item);
    }
  }

  async function load() {
    if (loading) return;
    loading = true;
    try {
      const r=await fetch('work-zones-live.json',{cache:'no-cache'});
      if (!r.ok) throw Error();
      const feed=await r.json();
      if (!feed.metadata || !Array.isArray(feed.features)) throw Error();
      live=feed;
    } catch {
      if (live) Object.assign(live.metadata,{status:'unavailable',stale:true,error:'Snapshot unavailable'});
    }
    try {
      const response = await fetch('work-zone-cameras.geojson',{cache:'no-cache'});
      if (!response.ok) throw new Error('Schedule snapshot unavailable');
      const next = await response.json();
      if (next.type !== 'FeatureCollection' || !Array.isArray(next.features) || !next.schedule) throw new Error('Invalid snapshot');
      const changed = !snapshot || JSON.stringify(next.features) !== JSON.stringify(snapshot.features) ||
        next.schedule.status !== snapshot.schedule.status || (mode === 'today' && dateInput.value !== today()) ||
        ['school','roadwork'].some(key => next.layers?.[key]?.metadata.signature !== snapshot.layers?.[key]?.metadata.signature);
      snapshot = next;
      sourceStatus(next);
      const bounds=map?.getBounds();
      render();
      if (!changed && bounds?.isValid()) map.fitBounds(bounds,{animate:false});
    } catch {
      if (!snapshot && live) snapshot={features:[],schedule:{status:'unavailable'}};
      if (snapshot) render();
      find('camera-schedule-status').textContent = snapshot?.schedule.lastDate
        ? 'Could not refresh the published snapshot. The previously loaded directory is still shown.'
        : 'The published schedule could not be loaded. Check the official NYSDOT page.';
    } finally {
      loading = false;
    }
  }
  load();
  setInterval(load,300_000);
  document.addEventListener('visibilitychange',() => { if (!document.hidden) load(); });
})();
