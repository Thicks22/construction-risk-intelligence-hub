'use strict';
(async () => {
  const status = document.getElementById('alert-status');
  const record = document.getElementById('alert-record');
  const source = window.hubNwsAlertUrl(new URLSearchParams(location.search).get('notice'));
  if (!source) { status.textContent = 'No valid National Weather Service notice was supplied.'; return; }
  const raw = document.getElementById('alert-raw');
  raw.href = source;
  raw.hidden = false;
  function add(tag, value) {
    if (typeof value !== 'string' || !value.trim()) return;
    const el = document.createElement(tag);
    el.textContent = value;
    record.append(el);
  }
  const fmt = v => Number.isFinite(Date.parse(v)) ? new Date(v).toLocaleString('en-US',{dateStyle:'medium',timeStyle:'short'}) : 'Not specified';
  try {
    const response = await fetch(source, {headers:{Accept:'application/geo+json'},signal:AbortSignal.timeout(12000),cache:'no-store'});
    if (!response.ok) throw Error('HTTP '+response.status);
    const data = await response.json();
    const p = data.properties;
    if (typeof p?.event !== 'string' || typeof p?.description !== 'string') throw Error('Invalid NWS alert');
    const expired = Date.parse(p.expires) <= Date.now();
    const ended = Date.parse(p.ends || p.expires) <= Date.now();
    status.textContent = ended ? 'This official notice has ended. Check current NWS alerts.' :
      expired ? 'The message update deadline has passed. Check current NWS alerts.' : 'Received from the National Weather Service.';
    if (p.messageType === 'Cancel') status.textContent = 'This notice was cancelled. Check current NWS alerts.';
    add('h2',p.headline || p.event);
    add('p',p.senderName);
    add('p',p.areaDesc);
    add('p','Issued: '+fmt(p.sent)+' · Begins: '+fmt(p.onset || p.effective)+' · Expected through: '+fmt(p.ends || p.expires)+' · Message update due: '+fmt(p.expires)+' (your local time)');
    add('h3','Official notice'); add('p',p.description);
    if (p.instruction) { add('h3','NWS instructions'); add('p',p.instruction); }
  } catch {
    status.textContent = 'This specific notice is no longer available or could not be reached. Do not assume this means conditions are safe. Check current official NWS alerts.';
  }
})();
