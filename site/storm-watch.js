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
  function link(parent, label, url) {
    if (url.startsWith('https://')) add(parent,'a',label).href = url;
  }
  const labels = {windGust:'Gust',windSpeed:'Wind',iceAccumulation:'Ice',snowfallAmount:'Snow',
    quantitativePrecipitation:'Precipitation',probabilityOfThunder:'Thunder probability'};
  function render(data) {
    const loc = data.locations[select.value];
    const clock = d => new Date(d).toLocaleString('en-US',{timeZone:loc.zone,dateStyle:'medium',timeStyle:'short'});
    const missing = loc.checks.filter(key => !data.checks[key].ok);
    const stale = Date.now()-Date.parse(data.generatedAt)>3*3600000;
    const status = byId('storm-status');
    status.textContent = (stale?'Stale snapshot · ':'')+'Generated '+clock(data.generatedAt)+' local time · ';
    const health = add(status,'a',missing.length+' unavailable checks');
    health.href = '#health';
    if (loc.missing.length) status.append(' · Missing grid fields: '+loc.missing.map(k=>labels[k]).join(', '));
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
      const box = add(byId('timeline'),'details','','headline');
      const title = new Date(day.date+'T12:00Z').toLocaleDateString('en-US',{weekday:'long',month:'short',day:'numeric',timeZone:loc.zone});
      const summary = add(box,'summary',title);
      const level = stale ? 'Stale' : day.level;
      add(summary,'span',level || 'Insufficient data').dataset.level = stale?'':level||'';
      add(summary,'small',' · '+day.confidence,'meta');
      if (day.number===1) box.open=true;
      for (const reason of day.reasons) {
        link(add(box,'p',''),reason.level+' · '+reason.reason,reason.url);
      }
      for (const alert of day.alerts) {
        link(add(box,'p',''),(alert.headline || alert.event)+' · through '+clock(alert.end),alert.url);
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
      const row = add(byId('outlooks'),'div','','headline');
      link(row,item.source+' · '+item.value,item.url);
      if (item.source.startsWith('CPC')) {
        add(row,'p',item.valid.slice(0,10)+' through '+new Date(Date.parse(item.end)-86400000).toISOString().slice(0,10),'meta');
      } else add(row,'p',clock(item.valid)+(item.end?' to '+clock(item.end):' · basin-wide context'),'meta');
    }
    if (!loc.outlooks.length) add(byId('outlooks'),'p','No matching outlooks returned by available sources.');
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
      link(line,key,c.url);
      line.append(' · '+(c.ok?'Checked':'Unavailable · '+c.error)+' · '+clock(c.checkedAt));
    }
  }
  fetch('storm-watch.json',{cache:'no-cache'}).then(r=>r.json()).then(data=>{
    for (const [id,p] of Object.entries(data.locations)) select.add(new Option(p.label+' · '+p.point,id));
    select.onchange=()=>render(data);
    render(data);
    setInterval(()=>{if(Date.now()-Date.parse(data.generatedAt)>10800000 && !byId('storm-status').textContent.startsWith('Stale')) render(data);},60000);
  }).catch(()=>{byId('storm-status').textContent='Storm Watch unavailable. Check official warnings before planning.';});
})();
