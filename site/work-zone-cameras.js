'use strict';

(() => {
  const find = id => document.getElementById(id);
  const dateInput = find('camera-date');
  const search = find('camera-search');
  const results = find('camera-results');
  const mapStatus = find('camera-map-status');
  const controls = [...document.querySelectorAll('[data-camera-region]')];
  const counties = {
    li: ['nassau', 'suffolk'],
    nyc: ['bronx', 'kings', 'new york', 'queens', 'richmond']
  };
  const dateFormatter = new Intl.DateTimeFormat('en-US', {dateStyle:'medium', timeZone:'UTC'});
  const clockFormatter = new Intl.DateTimeFormat('en-US', {
    dateStyle:'medium', timeStyle:'short', timeZone:'America/New_York'
  });
  const easternDay = new Intl.DateTimeFormat('en-CA', {
    year:'numeric', month:'2-digit', day:'2-digit', timeZone:'America/New_York'
  });
  const today = () => {
    const parts = Object.fromEntries(easternDay.formatToParts(new Date()).map(({type,value}) => [type,value]));
    return [parts.year,parts.month,parts.day].join('-');
  };
  const formattedDate = value => dateFormatter.format(new Date(value));
  const timestamp = value => value ? clockFormatter.format(new Date(value)) + ' ET' : 'Not recorded';
  const normalize = value => value.toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
  const create = (tag,text,className) => {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
  };

  let mode = 'today';
  let region = 'all';
  let snapshot;
  let selected;
  let map;
  let shapes;
  let loading = false;
  let tileFailure = false;
  let mapsUnavailable = false;
  const layers = new Map();
  const cards = new Map();

  if (window.L) {
    map = L.map('camera-map',{scrollWheelZoom:false}).setView([42.9,-75.4],6);
    const tiles = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{
      maxZoom:19,
      attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
    }).addTo(map);
    shapes = L.featureGroup().addTo(map);
    tiles.on('tileerror',() => {
      tileFailure = true;
      mapStatus.textContent = 'Some base map tiles are unavailable. Schedule markers and the directory still work.';
    });
  } else {
    mapsUnavailable = true;
    find('camera-map').hidden = true;
    mapStatus.textContent = 'Map unavailable. Use the schedule directory.';
  }

  function select(id, fromMap) {
    selected = id;
    for (const [key,layer] of layers) {
      layer.setStyle({color:key === id ? '#973426' : '#234f73', weight:key === id ? 5 : 3});
      if (key === id) layer.bringToFront();
    }
    for (const [key,button] of cards) button.setAttribute('aria-pressed',String(key === id));
    const layer = layers.get(id);
    if (fromMap) {
      const button = cards.get(id);
      if (button) {
        button.focus({preventScroll:true});
        button.scrollIntoView({block:'center'});
      }
    } else if (layer && map) {
      if (layer.getBounds) map.fitBounds(layer.getBounds(),{maxZoom:14,padding:[24,24]});
      else map.setView(layer.getLatLng(),13);
      if (matchMedia('(max-width: 800px)').matches) {
        find('camera-map-section').scrollIntoView({block:'start'});
      }
    }
  }

  function render() {
    if (!snapshot) return;
    const date = mode === 'today' ? today() : dateInput.value;
    if (mode === 'today') dateInput.value = date;
    const searchWords = normalize(search.value).split(' ').filter(Boolean);
    const dateMatches = snapshot.features.filter(({properties:p}) => mode === 'upcoming'
      ? p.end > today() : p.start <= date && p.end >= date);
    const matches = dateMatches.filter(({properties:p}) => {
      const route = p.route || '';
      const alternate = route.replace(/^I-/, 'Interstate ').replace(/^NY /,'State Route ');
      const text = normalize([p.county,route,alternate,p.location].join(' '));
      return (region === 'all' || counties[region].includes(p.county.toLowerCase())) &&
        searchWords.every(word => text.includes(word));
    });
    results.replaceChildren();
    cards.clear();
    layers.clear();
    shapes?.clearLayers();
    for (const feature of matches) {
      const p = feature.properties;
      const item = create('article','','headline camera-entry');
      const title = create('h4',p.route + ' · ' + p.county);
      item.append(title,create('p',p.location),create('p',
        formattedDate(p.start) + (p.end === p.start ? '' : ' – ' + formattedDate(p.end)),'meta'));
      if (feature.geometry && map) {
        const button = create('button','Highlight on map');
        button.type = 'button';
        button.setAttribute('aria-label','Highlight on map: ' + p.route + ' · ' + p.location);
        button.setAttribute('aria-pressed','false');
        button.addEventListener('click',() => select(feature.id,false));
        cards.set(feature.id,button);
        item.append(create('p',p.precision,'meta'),button);
        L.geoJSON(feature,{
          style:{color:'#234f73',weight:3},
          pointToLayer:(_,latlng) => L.circleMarker(latlng,{radius:8,color:'#234f73',fillOpacity:.65,weight:3}),
          onEachFeature:(_,layer) => {
            layers.set(feature.id,layer);
            layer.on('click',() => select(feature.id,true));
          }
        }).eachLayer(layer => shapes.addLayer(layer));
      } else if (!feature.geometry) item.append(create('p','Location not verified for mapping','meta'));
      results.append(item);
    }
    if (map && !mapsUnavailable) {
      if (!tileFailure) mapStatus.textContent = layers.size + ' mapped of ' + matches.length + ' matching entries';
      if (layers.size) map.fitBounds(shapes.getBounds(),{maxZoom:12,padding:[26,26]});
      if (layers.has(selected)) {
        const layer = layers.get(selected);
        layer.setStyle({color:'#973426',weight:5});
        layer.bringToFront();
        cards.get(selected).setAttribute('aria-pressed','true');
      }
    }
    const checked = snapshot.schedule.status === 'verified';
    const message = matches.length ? matches.length + (matches.length === 1 ? ' schedule entry' : ' schedule entries') :
      dateMatches.length ? 'No entries match the selected region or search.' :
      mode === 'upcoming'
        ? (checked ? 'The latest official posting lists no upcoming schedule entries.' : 'The last verified posting has no upcoming entries.')
        : (checked ? 'The official posting has no schedule for ' : 'The last verified posting has no schedule for ') + formattedDate(date) + '.';
    find('camera-results-status').textContent = message;
  }

  function changeMode(next) {
    mode = next;
    find('camera-today').setAttribute('aria-pressed',String(mode === 'today'));
    find('camera-upcoming').setAttribute('aria-pressed',String(mode === 'upcoming'));
    render();
  }
  dateInput.value = today();
  find('camera-today').addEventListener('click',() => changeMode('today'));
  find('camera-upcoming').addEventListener('click',() => changeMode('upcoming'));
  dateInput.addEventListener('change',() => changeMode(dateInput.value ? 'date' : 'today'));
  search.addEventListener('input',render);
  for (const control of controls) control.addEventListener('click',() => {
    region = control.dataset.cameraRegion;
    for (const button of controls) button.setAttribute('aria-pressed',String(button === control));
    render();
  });

  async function load() {
    if (loading) return;
    loading = true;
    try {
      const response = await fetch('work-zone-cameras.geojson',{cache:'no-cache'});
      if (!response.ok) throw new Error('Schedule snapshot unavailable');
      const next = await response.json();
      if (next.type !== 'FeatureCollection' || !Array.isArray(next.features) || !next.schedule) throw new Error('Invalid snapshot');
      const previousDay = dateInput.value;
      const changed = !snapshot || JSON.stringify(next.features) !== JSON.stringify(snapshot.features) ||
        next.schedule.status !== snapshot.schedule.status || (mode === 'today' && previousDay !== today());
      snapshot = next;
      const meta = next.schedule;
      find('camera-pdf').replaceChildren();
      if (meta.pdf) {
        const link = create('a','Read posted schedule PDF');
        link.href = meta.pdf;
        find('camera-pdf').append(' · ', link);
      }
      find('camera-schedule-status').textContent = [
        meta.firstDate ? 'Posted dates ' + formattedDate(meta.firstDate) + ' – ' + formattedDate(meta.lastDate) : 'No schedule verified yet',
        'Last checked · ' + timestamp(meta.lastChecked),
        'Schedule last changed · ' + timestamp(meta.lastChanged),
        meta.status === 'unavailable' ? 'Official posting could not be verified. Showing the last verified schedule when available.' : ''
      ].filter(Boolean).join(' | ');
      if (changed) render();
    } catch {
      find('camera-schedule-status').textContent = snapshot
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
