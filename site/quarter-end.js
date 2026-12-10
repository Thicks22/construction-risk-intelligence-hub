'use strict';

(() => {
  const dayLength = 86_400_000;
  const eastern = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York', year: 'numeric', month: 'numeric', day: 'numeric'
  });
  const endLabel = new Intl.DateTimeFormat('en-US', {
    timeZone: 'UTC', year: 'numeric', month: 'long', day: 'numeric'
  });
  const section = document.getElementById('quarter-end');
  const remaining = document.getElementById('quarter-remaining');
  const label = document.getElementById('quarter-label');
  const date = document.getElementById('quarter-date');
  let timer;
  let shownDay;

  function easternDay(timestamp) {
    const {year, month, day} = Object.fromEntries(
      eastern.formatToParts(timestamp).map(({type, value}) => [type, Number(value)])
    );
    return Date.UTC(year, month - 1, day);
  }

  function display() {
    const now = Date.now();
    const day = easternDay(now);
    if (day !== shownDay) {
      // UTC is a neutral representation of the Eastern calendar date for date arithmetic.
      const current = new Date(day);
      const year = current.getUTCFullYear();
      const quarter = Math.floor(current.getUTCMonth() / 3) + 1;
      const end = new Date(Date.UTC(year, quarter * 3, 0));
      const days = (end.getTime() - day) / dayLength;
      remaining.textContent = days === 0 ? 'Quarter ends today' :
        days === 1 ? '1 day remaining' : days + ' days remaining';
      label.textContent = 'Q' + quarter + ' ' + year;
      date.dateTime = end.toISOString().slice(0, 10);
      date.textContent = endLabel.format(end);
      section.hidden = false;
      shownDay = day;
    }

    // Locate Eastern midnight even when the current day is 23 or 25 hours long.
    let before = now;
    let after = now + 26 * 60 * 60 * 1000;
    while (after - before > 1) {
      const middle = Math.floor((before + after) / 2);
      if (easternDay(middle) === day) before = middle;
      else after = middle;
    }
    clearTimeout(timer);
    timer = setTimeout(display, Math.max(0, after - Date.now()));
  }

  display();
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) display();
  });
})();
