'use strict';
(() => {
  const button = document.getElementById('enable-alerts');
  const test = document.getElementById('test-alert');
  const message = document.getElementById('notification-status');
  const key = 'hg.official-alerts.v1';
  const supported = window.isSecureContext && 'Notification' in window;
  const blocked = 'Notifications blocked. In Edge, open site permissions beside the address bar and allow Notifications. Your organization may restrict this.';
  const unavailable = 'Browser notifications unavailable. Try desktop Edge or use the DOL email signup.';
  const destination = 'regulatory.html#official-alerts';
  let busy = false;

  function saved() {
    try { return JSON.parse(localStorage.getItem(key)); } catch { return null; }
  }
  function show(text) {
    button.textContent = saved() ? 'Turn off browser alerts' : 'Enable browser alerts';
    message.textContent = text;
  }
  function notify(title, body, tag) {
    const notice = new Notification(title, {body, tag});
    notice.onclick = () => { window.focus(); location.href = destination; notice.close(); };
    notice.onerror = () => show('Delivery failed. Check system notification settings or use DOL email signup.');
  }
  async function records() {
    const response = await fetch('alerts.json', {cache:'no-cache'});
    if (!response.ok) throw Error();
    const {alerts} = await response.json();
    if (!Array.isArray(alerts) || !alerts.every(a => a.id && a.title)) throw Error();
    return alerts;
  }
  async function requestPermission() {
    if (!supported) { show(unavailable); return false; }
    const permission = await Notification.requestPermission();
    if (permission === 'granted') return true;
    show(permission === 'denied' ? blocked : 'Permission dismissed. Click again to retry.');
    return false;
  }
  async function action(testOnly) {
    if (busy) return;
    busy = true;
    try {
      if (!testOnly && saved()) {
        localStorage.removeItem(key);
        show('Browser alerts off.');
        return;
      }
      if (!await requestPermission()) return;
      if (!testOnly) {
        const alerts = await records();
        localStorage.setItem(key, JSON.stringify(alerts.map(a => a.id)));
      }
      notify('HG · OSHA & DOL test alert', 'This is a test. No action needed.', 'hg-test');
      show((saved() ? 'Browser alerts on. ' : 'Test only. ') +
        'Test requested. If no banner appears, check your system notification center.');
    } catch {
      show('Could not complete setup or test. Check the connection, browser storage and notification permissions.');
    } finally { busy = false; }
  }
  async function check() {
    if (busy || !saved()) return;
    if (!supported || Notification.permission !== 'granted') {
      localStorage.removeItem(key);
      show(supported ? blocked : unavailable);
      return;
    }
    busy = true;
    try {
      const alerts = await records();
      const seen = saved();
      if (!seen) return;
      const fresh = alerts.filter(a => !seen.includes(a.id));
      if (fresh.length) {
        notify('HG · OSHA & DOL Alerts', fresh.length === 1 ? fresh[0].title :
          fresh.length + ' new alerts · ' + fresh[0].title, 'hg-' + fresh[0].id);
        localStorage.setItem(key, JSON.stringify(alerts.map(a => a.id)));
      }
      show('Browser alerts on. Last checked ' + new Date().toLocaleTimeString());
    } catch { show('Alert check failed. Will retry in five minutes.'); }
    finally { busy = false; }
  }
  button.onclick = () => action(false);
  test.onclick = () => action(true);
  window.addEventListener('storage', e => { if (e.key === key) show(saved() ? 'Browser alerts on.' : 'Browser alerts off.'); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) check(); });
  show(!supported ? unavailable : Notification.permission === 'denied' ? blocked : '');
  check();
  setInterval(check, 300000);
})();
