'use strict';
(() => {
  const byId = id => document.getElementById(id);
  const select = byId('storm-place');
  function add(parent, tag, text, cls='') {
    const el = document.createElement(tag);
    el.className = cls;
    el.textContent = text;
    parent.append(el);
    return el;
  }
  function link(parent, label, url, technical=false) {
    if (!url.startsWith('https://')) return;
    // Older snapshots can contain collection URLs instead of an individual notice.
    const fallback = !technical && (url === 'https://www.weather.gov/alerts' ||
      /^https:\/\/api\.weather\.gov\/alerts\/active(?:[?]|$)/.test(url));
    if (fallback) {
      add(parent,'a',label+' (current NWS alerts)').href = 'https://www.weather.gov/alerts';
    } else add(parent,'a',label).href = technical ? url : window.hubPublicLink(url);
  }
  const labels = {windGust:'Gust',windSpeed:'Wind',iceAccumulation:'Ice',snowfallAmount:'Snow',
    quantitativePrecipitation:'Precipitation',probabilityOfThunder:'Thunder probability'};
  const picker = byId('weather-preset');
  let snapshot, selectedDate, lastToday, map, points, region, lastExpiredMessages, refreshing = false;
  const localDate = zone => new Intl.DateTimeFormat('sv-SE',{timeZone:zone}).format(new Date());
  function choose(key) {
    if (!snapshot?.locations[key]) return;
    const changed = region !== snapshot.locations[key].zone;
    select.value = key;
    if (changed) selectedDate = null;
    if (picker.value !== key) {
      picker.value = key;
      picker.dispatchEvent(new Event('change'));
    }
    render(snapshot);
  }
  function mapView(data, loc, stale) {
    const today = localDate(loc.zone);
    const dates = Array.from({length:7},(_,i)=>new Date(Date.parse(today)+i*86400000).toISOString().slice(0,10));
    if (today!==lastToday || !dates.includes(selectedDate)) selectedDate = today;
    lastToday = today;
    const controls = byId('storm-dates');
    controls.replaceChildren();
    dates.forEach((date,i)=>{
      const d = new Date(date+'T12:00Z');
      const button = add(controls,'button',(i ? d.toLocaleDateString('en-US',{weekday:'short',timeZone:'UTC'}) : 'Today')+
        '\n'+d.toLocaleDateString('en-US',{month:'short',day:'numeric',timeZone:'UTC'}));
      button.setAttribute('aria-pressed',date===selectedDate);
      button.onclick=()=>{selectedDate=date; render(data); controls.children[i].focus({preventScroll:true});};
    });
    const area = Object.entries(data.locations).filter(([,p])=>p.zone===loc.zone);
    if (!window.L) {
      byId('storm-map').hidden=true;
      byId('map-health').textContent='Map unavailable. Use the forecast points below.';
    } else if (!map) {
      map=L.map('storm-map',{scrollWheelZoom:false,zoomSnap:0.1}).setView([loc.lat,loc.lon],8);
      points=L.layerGroup().addTo(map);
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{
        maxZoom:19,attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
      }).on('tileerror',()=>{byId('map-health').textContent='Some map tiles unavailable. Point forecasts remain accessible.';}).addTo(map);
    }
    if (map && region!==loc.zone) {
      map.fitBounds(area.map(([,p])=>[p.lat,p.lon]),{padding:[57,68],maxZoom:11,animate:false});
      region=loc.zone;
    }
    points?.clearLayers();
    byId('point-list').replaceChildren();
    for (const [key,p] of area) {
      const day = p.days.find(d=>d.date===selectedDate);
      const level = stale ? 'Stale' : day?.level || 'Insufficient data';
      const wind = !stale && Number.isFinite(day?.peakGustMph) ? day.peakGustMph+' mph' : 'Gust unavailable';
      const label = p.label+' · '+level+'\n'+wind;
      const button=add(byId('point-list'),'button',label);
      button.setAttribute('aria-pressed',select.value===key);
      button.onclick=()=>choose(key);
      if (map) {
        const pin=document.createElement('span');
        pin.textContent=p.label+'\n'+level+'\n'+wind;
        const icon=L.divIcon({html:pin,className:'storm-pin',iconSize:[108,60],iconAnchor:[54,65]});
        L.marker([p.lat,p.lon],{icon,title:label}).addTo(points).on('click',()=>choose(key));
      }
    }
    if (!loc.days.some(d=>d.date===selectedDate)) add(byId('point-list'),'p','Waiting for the next official forecast window.','meta');
  }
  const expiredMessages = loc => loc.days.flatMap(day => day.alerts)
    .filter(alert => alert.expires && Date.parse(alert.expires) <= Date.now() && Date.parse(alert.end) > Date.now()).length;
  function render(data) {
    const loc = data.locations[select.value];
    const clock = d => new Date(d).toLocaleString('en-US',{timeZone:loc.zone,dateStyle:'medium',timeStyle:'short'});
    const missing = loc.checks.filter(key => !data.checks[key].ok);
    const stale = Date.now()-Date.parse(data.generatedAt)>3*3600000;
    mapView(data,loc,stale);
    const status = byId('storm-status');
    status.textContent = (stale?'Stale snapshot · ':'')+'Generated '+clock(data.generatedAt)+' local time · ';
    const health = add(status,'a',missing.length+' unavailable checks');
    health.href = '#health';
    if (loc.missing.length) status.append(' · Missing grid fields: '+loc.missing.map(k=>labels[k]).join(', '));
    lastExpiredMessages = expiredMessages(loc);
    if (lastExpiredMessages) status.append(' · NWS alert message refresh due; verify current official warnings.');
    for (const id of ['timeline','outlooks','excerpts','storm-checks','rules']) byId(id).replaceChildren();
    const rules = data.rules;
    const panel = byId('rules');
    add(panel,'strong',rules.notice);
    add(panel,'p','The highest triggered level wins. Normal means no listed trigger in available data. Missing core fields or alert checks without another trigger show as insufficient data. Grid thresholds use the highest individual NWS interval touching the local day, not a daily total.');
    for (const [field,limits] of Object.entries(rules.grid)) {
      add(panel,'p',labels[field]+' · '+Object.entries(limits).map(([level,v])=>level+' ≥ '+v+' '+rules.units[field]).join(' · '));
    }
    add(panel,'p',Object.entries(rules.alerts).map(([kind,level])=>'NWS '+kind+' → '+level).join(' · ')+'. Warning hazards: '+rules.warningHazards.split('|').join(', ')+'. USVI tropical storm or hurricane watches and warnings via NWS → '+rules.usviLevel+'.');
    add(panel,'p','SPC Days 1–3 · '+Object.entries(rules.spc).map(([level,n])=>rules.spcNames[n]+' or higher → '+level).join(' · ')+'. WPC rainfall Marginal or higher and CPC hazards → Watch. Other outlooks provide context only.');
    link(panel,'Screening configuration', 'https://thicks22.github.io/construction-risk-intelligence-hub/storm-thresholds.json');
    for (const day of loc.days) {
      if (day.date < lastToday) continue;
      const box = add(byId('timeline'),'details','','headline');
      const title = new Date(day.date+'T12:00Z').toLocaleDateString('en-US',{weekday:'long',month:'short',day:'numeric',timeZone:loc.zone});
      const summary = add(box,'summary',title);
      const level = stale ? 'Stale' : day.level;
      add(summary,'span',level || 'Insufficient data').dataset.level = stale?'':level||'';
      add(summary,'small',' · '+day.confidence,'meta');
      if (day.date===selectedDate) box.open=true;
      for (const reason of day.reasons) {
        link(add(box,'p',''),reason.level+' · '+reason.reason,reason.url);
      }
      for (const alert of day.alerts) {
        const expired = alert.expires && Date.parse(alert.expires) <= Date.now();
        const timing = alert.expires ? ' · expected through '+clock(alert.end) : ' · through '+clock(alert.end);
        const freshness = expired ? ' · message refresh due; verify latest NWS warning' :
          alert.expires ? ' · message update due by '+clock(alert.expires) : '';
        link(add(box,'p',''),(alert.headline || alert.event)+timing+freshness,alert.url);
      }
      for (const item of day.outlooks) link(add(box,'p',''),item.source+' · '+item.value,item.url);
      if (Object.keys(day.values).length) {
        const raw = add(box,'details','');
        add(raw,'summary','NWS grid intervals');
        link(raw,'Official grid',loc.gridUrl);
        for (const [name,rows] of Object.entries(day.values)) {
          for (const r of rows) add(raw,'p',labels[name]+' · '+r.value+' '+r.unit.split(':').pop()+' · '+r.validTime,'meta');
        }
      }
      if (day.hourly.length) {
        const hourly = add(box,'details','');
        add(hourly,'summary','Hourly forecast');
        link(hourly,'NWS hourly',loc.gridUrl+'/forecast/hourly');
        for (const r of day.hourly) add(hourly,'p',[clock(r.startTime),r.shortForecast,r.windDirection,r.windSpeed].filter(Boolean).join(' · '),'meta');
      }
    }
    for (const item of loc.outlooks) {
      if (item.source==='NHC active systems') continue;
      const row = add(byId('outlooks'),'div','','headline');
      link(row,item.source+' · '+item.value,item.url);
      if (item.source.startsWith('CPC')) {
        add(row,'p',item.valid.slice(0,10)+' through '+new Date(Date.parse(item.end)-86400000).toISOString().slice(0,10),'meta');
      } else add(row,'p',clock(item.valid)+(item.end?' to '+clock(item.end):' · basin-wide context'),'meta');
    }
    if (!loc.outlooks.some(o=>o.source!=='NHC active systems')) add(byId('outlooks'),'p','No matching outlooks returned by available sources.');
    for (const [name,id] of [['NHC active systems','Active systems'],['NHC 7-day development','Seven-day tropical outlook']]) {
      const check = data.checks[name];
      link(add(byId('outlooks'),'p',''),'NHC · '+id+(check.ok?'':' · unavailable'),check.url);
    }
    for (const r of loc.excerpts) {
      link(byId('excerpts'),r.office+' · '+r.type+' · '+clock(r.date),r.url);
      add(byId('excerpts'),'pre',r.text);
    }
    if (!loc.excerpts.length) add(byId('excerpts'),'p','Office products unavailable.');
    for (const key of [...missing,...loc.checks.filter(k=>data.checks[k].ok)]) {
      const c=data.checks[key];
      const line=add(byId('storm-checks'),'div','','headline');
      link(line,key,c.url,true);
      line.append(' · '+(c.ok?'Checked':'Unavailable · '+c.error)+' · '+clock(c.checkedAt));
    }
  }
  select.onchange=()=>choose(select.value);
  picker.addEventListener('change',()=>choose(picker.value));
  async function refresh() {
    if (refreshing) return;
    refreshing=true;
    try {
      const response=await fetch('storm-watch.json',{cache:'no-cache'});
      if (!response.ok) throw Error();
      const next=await response.json();
      const initial = !snapshot;
      if (initial) {
        for (const [id,p] of Object.entries(next.locations)) select.add(new Option(p.label+' · '+p.point,id));
        let key=picker.value;
        try { key=localStorage.getItem('hub-weather-preset') || key; } catch {}
        if (next.locations[key]) select.value=key;
      }
      if (next.generatedAt!==snapshot?.generatedAt) {
        snapshot=next;
        render(snapshot);
        if (!initial) picker.dispatchEvent(new Event('change'));
      }
    } catch {
      byId('storm-status').textContent=snapshot ? 'Refresh unavailable. Last snapshot: '+snapshot.generatedAt : 'Storm Watch unavailable. Check official warnings before planning.';
    } finally { refreshing=false; }
  }
  function rollover() {
    if (!snapshot) return;
    if (localDate(snapshot.locations[select.value].zone)!==lastToday) {
      render(snapshot);
      picker.dispatchEvent(new Event('change'));
      refresh();
    } else if (expiredMessages(snapshot.locations[select.value]) !== lastExpiredMessages ||
      (Date.now()-Date.parse(snapshot.generatedAt)>10800000 && !byId('storm-status').textContent.startsWith('Stale'))) render(snapshot);
  }
  refresh();
  setInterval(refresh,300000);
  setInterval(rollover,15000);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden){rollover();refresh();}});
})();
