'use strict';
// Link human readers to an accessible rendering of the exact official NWS alert.
// The underlying machine-readable URL remains available on that page.
window.hubNwsAlertUrl = value => {
  try {
    const url = new URL(value);
    return url.origin === 'https://api.weather.gov' && !url.username && !url.password &&
      !url.search && !url.hash && /^\/alerts\/urn:oid:[0-9A-Za-z.\-]+$/.test(url.pathname) ? url.href : null;
  } catch { return null; }
};
window.hubPublicLink = value => {
  const alert = window.hubNwsAlertUrl(value);
  return alert ? 'weather-alert.html?notice=' + encodeURIComponent(alert) : value;
};
