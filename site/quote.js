'use strict';

(async () => {
  const dayLength = 86_400_000;
  const epoch = Date.UTC(2026, 11, 3) / dayLength;
  const eastern = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York', year: 'numeric', month: 'numeric', day: 'numeric'
  });
  function calendarDay(timestamp) {
    const {year, month, day} = Object.fromEntries(
      eastern.formatToParts(timestamp).map(({type, value}) => [type, Number(value)])
    );
    return Date.UTC(year, month - 1, day) / dayLength;
  }

  let quotes;
  try {
    const response = await fetch('quotes.json', {cache: 'no-cache'});
    if (!response.ok) return;
    const ids = new Set();
    const excerpts = new Set();
    quotes = (await response.json()).filter(quote => {
      if (!quote || !['id','text','author','theme','reference','rights'].every(
        field => typeof quote[field] === 'string' && quote[field].trim()
      )) return false;
      const excerpt = quote.text.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
      if (!excerpt || ids.has(quote.id) || excerpts.has(excerpt)) return false;
      ids.add(quote.id);
      excerpts.add(excerpt);
      return true;
    });
  } catch {
    return;
  }
  if (!quotes.length) return;

  const text = document.getElementById('quote-text');
  const author = document.getElementById('quote-author');
  const theme = document.getElementById('quote-theme');
  const source = document.getElementById('quote-source');
  const sourceLink = source.querySelector('a');
  let timer;
  let shownDay;
  function display() {
    const now = Date.now();
    const day = calendarDay(now);
    if (day !== shownDay) {
      const index = ((day - epoch) % quotes.length + quotes.length) % quotes.length;
      const quote = quotes[index];
      text.textContent = quote.text;
      author.textContent = quote.author;
      theme.textContent = ' · ' + quote.theme;
      source.hidden = false;
      sourceLink.textContent = quote.reference;
      sourceLink.removeAttribute('href');
      if (typeof quote.sourceUrl === 'string' && /^https:\/\//i.test(quote.sourceUrl)) {
        sourceLink.href = quote.sourceUrl;
      }
      shownDay = day;
    }
    // Find the next Eastern calendar-day boundary, including 23- and 25-hour days.
    let earliest = now;
    let latest = now + 26 * 60 * 60 * 1000;
    while (latest - earliest > 1) {
      const middle = Math.floor((earliest + latest) / 2);
      if (calendarDay(middle) === day) earliest = middle;
      else latest = middle;
    }
    clearTimeout(timer);
    timer = setTimeout(display, Math.max(0, latest - Date.now()));
  }
  display();
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) display();
  });
})();
