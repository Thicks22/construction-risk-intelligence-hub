'use strict';

(async () => {
  const find = id => document.getElementById('weather-' + id);
  const status = find('status');
  const picker = find('preset');
  const locate = find('device');
  const source = find('source');
  const storageKey = 'hub-weather-preset';
  const api = 'https://api.weather.gov';
  const gridPattern = /^https:\/\/api\.weather\.gov\/gridpoints\/[A-Z]+\/-?\d+,-?\d+$/;
  let selection = 0;
  let displayed;
  let preset;
  let displayedDay;
  const sessionCache = new Map();

  async function json(url, options) {
    const response = await fetch(url, {...options,signal: AbortSignal.timeout(8000)});
    if (!response.ok) throw new Error('Forecast request failed');
    return response.json();
  }

  const coordinates = point => [point.lat.toFixed(4), point.lon.toFixed(4)];
  const forecastLink = point => {
    const [lat, lon] = point.point ? coordinates(point) : [point.lat.toFixed(2),point.lon.toFixed(2)];
    return 'https://forecast.weather.gov/MapClick.php?' + new URLSearchParams({lat, lon});
  };
  const localDay = (value, zone) => {
    const parts = Object.fromEntries(new Intl.DateTimeFormat('en-US', {
      timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit',
    }).formatToParts(new Date(value)).map(({type, value}) => [type, value]));
    return parts.year + '-' + parts.month + '-' + parts.day;
  };

  async function officialForecast(point) {
    const info = (await json(api + '/points/' + coordinates(point).join(','), point.label ? {} : {cache:'no-store',referrerPolicy:'no-referrer'})).properties;
    const grid = info.forecastGridData;
    if (!gridPattern.test(grid)) throw new Error('Unexpected NWS forecast endpoint');
    const [daily, raw] = await Promise.all([
      json(grid + '/forecast'),
      json(grid).catch(() => null),
    ]);
    const city = info.relativeLocation?.properties;
    const location = point.label ? point : {
      ...point, label: city?.city && city?.state ? city.city + ', ' + city.state : 'Your location',
      zone: info.timeZone,
    };
    return {location, forecast: daily.properties, temperatures: raw?.properties};
  }

  function daySlots(result) {
    const {zone} = result.location;
    const start = localDay(Date.now(), zone);
    const days = new Map();
    for (let offset = 0; offset < 7; offset++) {
      const date = new Date(Date.parse(start) + offset * 86_400_000);
      const key = date.toISOString().slice(0,10);
      const label = offset ? new Intl.DateTimeFormat('en-US', {timeZone:'UTC',weekday:'short'}).format(date) : 'Today';
      days.set(key, {key, label});
    }
    for (const period of result.forecast.periods) {
      const day = days.get(localDay(period.startTime, zone));
      if (!day) continue;
      const field = period.isDaytime ? 'high' : 'low';
      if (Number.isFinite(period.temperature) && day[field] == null) {
        day[field] = period.temperatureUnit === 'C' ? Math.round(period.temperature * 9/5 + 32) : period.temperature;
      }
      const precipitation = period.probabilityOfPrecipitation?.value;
      if (Number.isFinite(precipitation)) day.rain = Math.max(day.rain ?? 0, precipitation);
      if (!day.condition || period.isDaytime) day.condition = period.shortForecast;
    }
    for (const [field, grid] of [['high','maxTemperature'],['low','minTemperature']]) {
      const reading = result.temperatures?.[grid];
      if (reading?.uom !== 'wmoUnit:degC') continue;
      for (const entry of reading.values) {
        if (!Number.isFinite(entry.value)) continue;
        const day = days.get(localDay(entry.validTime.split('/')[0], zone));
        if (day && day[field] == null) day[field] = Math.round(entry.value * 9/5 + 32);
      }
    }
    return [...days.values()];
  }

  const weatherIcon = condition => {
    if (/thunder/i.test(condition)) return '⛈';
    if (/snow|sleet|ice|flurr/i.test(condition)) return '❄';
    if (/rain|shower|drizzle/i.test(condition)) return '🌧';
    if (/fog|haze|smoke/i.test(condition)) return '🌫';
    if (/partly|mostly sunny/i.test(condition)) return '⛅';
    if (/cloud|overcast/i.test(condition)) return '☁';
    if (/clear/i.test(condition)) return '☀';
    if (/sunny/i.test(condition)) return '☀';
    return '–';
  };

  function showLocation(location) {
    find('location').textContent = [location.label, location.point].filter(Boolean).join(' · ');
    source.href = forecastLink(location);
  }

  function draw(result, cached = false) {
    const days = daySlots(result);
    const updated = new Date(result.forecast.updateTime ?? result.forecast.updated);
    if (!Number.isFinite(updated.valueOf()) || !days.some(day => day.condition || day.high != null || day.low != null)) {
      throw new Error('No current forecast periods');
    }
    const items = days.map(day => {
      const item = document.createElement('li');
      const label = document.createElement('strong');
      label.textContent = day.label;
      const readings = document.createElement('span');
      readings.className = 'weather-day-reading';
      const icon = document.createElement('span');
      icon.textContent = weatherIcon(day.condition || '');
      icon.setAttribute('role','img');
      icon.setAttribute('aria-label',day.condition || 'Conditions unavailable');
      icon.title = day.condition || 'Conditions unavailable';
      const temp = document.createElement('span');
      const temperature = value => value == null ? '—' : value + '°';
      temp.textContent = temperature(day.high) + (day.low == null && day.high != null ? 'F' : '') +
        ' / ' + temperature(day.low) + (day.low == null ? '' : 'F');
      temp.setAttribute('aria-label', 'High ' + (day.high == null ? 'unavailable' : day.high + ' degrees Fahrenheit') +
        ', low ' + (day.low == null ? 'unavailable' : day.low + ' degrees Fahrenheit'));
      readings.append(icon,temp);
      item.append(label,readings);
      if (day.rain != null) {
        const rain = document.createElement('span');
        rain.className = 'weather-rain';
        rain.textContent = day.rain + '% precip.';
        rain.setAttribute('aria-label','Chance of precipitation: ' + day.rain + '%');
        item.append(rain);
      }
      return item;
    });
    showLocation(result.location);
    find('days').replaceChildren(...items);
    find('scroll').hidden = false;
    const updateText = new Intl.DateTimeFormat('en-US', {
      timeZone: result.location.zone, month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short',
    }).format(updated);
    const stale = cached || Date.now() - updated > 24 * 60 * 60 * 1000;
    status.textContent = (stale ? 'Stale · cached forecast · ' : '') + 'NWS updated ' + updateText;
    displayed = {result, cached};
    displayedDay = days[0].key;
  }

  async function choose(key) {
    const id = ++selection;
    preset = key;
    const point = presets[key];
    picker.value = key;
    locate.disabled = false;
    status.textContent = 'Loading ' + point.label + ' forecast…';
    try {
      const result = await officialForecast(point);
      if (id !== selection) return;
      draw(result);
      sessionCache.set(key,result);
    } catch {
      if (id !== selection) return;
      try {
        let issued = sessionCache.get(key);
        if (!issued) {
          const snapshot = (await json('./weather-forecast.json'))[key];
          if (snapshot?.coordinates !== coordinates(point).join(',')) throw new Error('No forecast for this point');
          issued = {...snapshot, location: point};
        }
        if (id === selection) draw(issued,true);
      } catch {
        if (id !== selection) return;
        showLocation(point);
        find('scroll').hidden = true;
        displayed = null;
        status.textContent = 'Forecast unavailable';
      }
    }
  }

  let presets;
  try {
    presets = await json('./weather-locations.json?v=2');
  } catch {
    status.textContent = 'Forecast unavailable';
    locate.disabled = picker.disabled = true;
    return;
  }

  picker.addEventListener('change', () => {
    try { localStorage.setItem(storageKey,picker.value); } catch { /* Browser storage is optional. */ }
    choose(picker.value);
  });
  locate.addEventListener('click', () => {
    if (!navigator.geolocation) {
      status.textContent = 'Location is unavailable. Showing the current selection.';
      return;
    }
    const id = ++selection;
    locate.disabled = true;
    status.textContent = 'Looking up your forecast…';
    const failed = message => {
      if (id !== selection) return;
      locate.disabled = false;
      if (!displayed) {
        choose(preset).then(() => { if (selection === id + 1) status.textContent += ' · ' + message; });
        return;
      }
      draw(displayed.result,displayed.cached);
      status.textContent += ' · ' + message;
    };
    navigator.geolocation.getCurrentPosition(async ({coords}) => {
      if (id !== selection) return;
      try {
        const result = await officialForecast({lat:coords.latitude,lon:coords.longitude});
        if (id !== selection) return;
        draw(result);
        picker.selectedIndex = -1;
        locate.disabled = false;
      } catch {
        failed('Could not load your local forecast.');
      }
    }, error => failed(error.code === 1 ? 'Location permission denied.' : 'Could not determine your location.'),
    {enableHighAccuracy:false,maximumAge:0,timeout:8000});
  });

  function updateDay() {
    if (!displayed || localDay(Date.now(),displayed.result.location.zone) === displayedDay) return;
    try {
      draw(displayed.result,displayed.cached);
    } catch {
      find('scroll').hidden = true;
      displayed = null;
      status.textContent = 'Forecast unavailable';
    }
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) updateDay(); });
  window.setInterval(updateDay,60_000);
  let saved;
  try { saved = localStorage.getItem(storageKey); } catch { /* Browser storage is optional. */ }
  choose(Object.hasOwn(presets,saved) ? saved : 'long-island');
})();
