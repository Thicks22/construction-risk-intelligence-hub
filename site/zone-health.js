'use strict';
const zoneHealth = (() => {
  const names = {live:'Live NYSDOT work zones',workzone:'NYSDOT speed enforcement schedule',
    school:'NYC published school zones',roadwork:'NYC DOT closure permits'};
  const stale = (meta,now=Date.now()) => meta.status !== 'verified' || meta.stale ||
    ![meta.lastSuccess,meta.dataAsOf].every(t=>Math.abs(now-Date.parse(t))<=3600000);
  function status(key,m,stamp) {
    const success=m.lastSuccess || (m.status==='verified' ? m.lastChecked : null);
    const parts=['Last checked · '+stamp(m.lastChecked),'Last success · '+stamp(success),
      'Data as of · '+stamp(m.dataAsOf || m.lastChanged)];
    if (m.status==='not configured') parts.unshift('Not configured');
    else if (m.status!=='verified') parts.unshift(m.error || 'Latest check failed');
    if (key==='live' && stale(m) && m.status!=='not configured') parts.unshift('Data may be out of date');
    return parts.join(' | ');
  }
  function ended(m,today,format) {
    if (!m.lastDate || m.lastDate>=today) return '';
    const dates=format(m.firstDate)+' – '+format(m.lastDate);
    return 'The latest NYSDOT schedule covers '+dates+' and has ended. '+
      (m.status==='verified' ? 'NYSDOT has not posted a newer one.' : 'A newer posting could not be verified.');
  }
  function route(text) {
    const match=text.toUpperCase().match(/^(INTERSTATE|I|NY|STATE ROUTE|SR|US)[ -]*(\d+[A-Z]?)$/);
    if (!match) return '';
    return ({INTERSTATE:'I',SR:'NY','STATE ROUTE':'NY'}[match[1]] || match[1])+match[2];
  }
  function crossCheck(row,feed,today,now=Date.now()) {
    const unavailable='Not checked';
    if (!feed || stale(feed.metadata,now) || !route(row.route) || !row.county ||
        !row.direction || row.start>today || row.end<today) return unavailable;
    const candidates=feed.features.map(f=>f.properties).filter(p=>
      Date.parse(p.begins)<=now && now<Date.parse(p.plannedEnd) &&
      p.roads.some(r=>route(r)===route(row.route)));
    const matches=candidates.filter(p=>p.direction===row.direction &&
      p.county.toLowerCase()===row.county.toLowerCase());
    if (matches.some(p=>p.confirmed)) return 'Corroborated by active NYSDOT work zone';
    if (matches.length || candidates.some(p=>!p.county || ['Unknown','Undefined'].includes(p.direction))) return unavailable;
    return 'No matching active work zone found · this can be normal';
  }
  return {names,stale,status,ended,crossCheck};
})();
