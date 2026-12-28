// Browser-only regression check. Playwright is installed in the PR test job,
// not in the website or its hourly refresh environment.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const base = 'http://127.0.0.1:8765/';
const files = fs.readdirSync('site').filter(name => name.endsWith('.html'));
const weather = JSON.parse(fs.readFileSync('site/weather-forecast.json', 'utf8'));
const snapshotTime = new Date(weather['long-island'].forecast.generatedAt || weather['long-island'].forecast.updateTime);

async function nonempty(page, selector) {
  await page.waitForFunction(sel => Boolean(document.querySelector(sel)?.textContent.trim()), selector);
}

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    for (const viewport of [{width: 1440,height: 1000}, {width: 1180,height: 800}, {width: 390,height: 844}]) {
      const context = await browser.newContext({ viewport, timezoneId: 'America/New_York' });
      // Exercise the published forecast fallback rather than depend on live NWS
      // availability; no production request or configuration is altered.
      await context.route('https://api.weather.gov/**', route => route.abort());
      const page = await context.newPage();
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.clock.setFixedTime(snapshotTime);
      await page.goto(base, {waitUntil:'load'});
      for (const selector of ['#last-updated','#quote-author','#quarter-remaining','#featured',
        '#top','#calendar-preview','#weekly-statistic','#daily-brief','#weekly-brief','#priority-dates','#osha-preview-status']) {
        await nonempty(page, selector);
      }
      await page.waitForFunction(() => document.querySelectorAll('#weather-days li').length === 7);
      assert.ok(await page.locator('#osha-preview > article:visible').count() <= 2, 'At most two regulatory alert headlines in the homepage preview');
      assert.ok(await page.locator('#priority-dates > article:visible').count() <= 1, 'At most one upcoming date in the homepage preview');
      assert.equal(await page.locator('#osha-priority a[href="regulatory.html#official-alerts"]').first().isVisible(), true);
      assert.equal(await page.locator('#osha-priority a[href="#deadlines"]').isVisible(), true);
      const art = page.locator('.dashboard-banner img');
      await art.waitFor({state:'visible'});
      await page.waitForFunction(() => document.querySelector('.dashboard-banner img').naturalWidth > 0);
      const banner = await art.evaluate(img => {
        const box = img.getBoundingClientRect();
        const main = document.querySelector('#main').getBoundingClientRect();
        return {centerError:Math.abs((box.left+box.right-main.left-main.right)/2),
          aspectError:Math.abs(box.width/box.height-img.naturalWidth/img.naturalHeight),
          width:box.width, containerWidth:main.width};
      });
      assert.ok(banner.centerError < 1, 'Homepage graphic must center across the main content');
      assert.ok(banner.aspectError < .01, 'Homepage graphic must preserve its native aspect ratio');
      assert.ok(banner.width <= banner.containerWidth, 'Homepage graphic must fit viewport');
      assert.equal(await page.locator('#featured img').count(),0,'Do not duplicate the identity artwork in the featured story');
      const overview = await page.evaluate(() => {
        const box = s => document.querySelector(s).getBoundingClientRect();
        const left=box('.dashboard-overview-left'), art=box('.dashboard-banner'), right=box('.dashboard-overview-right');
        const whole=box('.dashboard-overview'), main=box('#main'), calendar=box('#calendar-more');
        return {leftGap:art.left-left.right,rightGap:right.left-art.right,topError:Math.max(Math.abs(left.top-art.top),Math.abs(right.top-art.top)),
          width:whole.width,mainWidth:main.width,calendarWidth:calendar.width,calendarTop:calendar.top,overviewBottom:whole.bottom};
      });
      assert.ok(Math.abs(overview.width-overview.mainWidth)<2, 'Overview spans the full page');
      assert.ok(Math.abs(overview.calendarWidth-overview.mainWidth)<2 && overview.calendarTop>=overview.overviewBottom-1,
        'Calendar disclosure is a full-width row below the overview, not inside a sidebar');
      if(viewport.width>1000) {
        assert.ok(overview.leftGap>=0 && overview.leftGap<=20 && overview.rightGap>=0 && overview.rightGap<=20 && overview.topError<2,
          'Desktop image must be flanked by useful aligned content, without white gutters');
        const heads = await page.locator('#osha-preview > article:visible').all();
        if(heads.length===2) {
          const boxes = await Promise.all(heads.map(h=>h.boundingBox()));
          assert.ok(Math.abs(boxes[0].y-boxes[1].y)<2 && boxes[1].x>boxes[0].x,
            'Desktop alert headlines occupy adjacent columns');
        }
      }
      const priority = await page.locator('#osha-priority').boundingBox();
      const ticker = await page.locator('#source-intelligence').boundingBox();
      assert.ok(priority.y < ticker.y, 'Regulatory alerts must appear before the ticker');
      const cards = await page.locator('.quick-access-grid a').allTextContents();
      assert.deepEqual(cards, [...cards].sort((a,b) => a.localeCompare(b,'en',{sensitivity:'base'})));
      await page.locator('.priority-notifications > summary').click();
      assert.equal(await page.locator('#enable-alerts').isVisible(),true);
      await page.locator('.priority-notifications > summary').click();
      assert.equal(await page.locator('#weather-device').count(), 1);
      await page.locator('#weather-preset').selectOption('nyc');
      await page.waitForFunction(() => /NYC|New York/i.test(document.querySelector('#weather-location').textContent));
      assert.equal(await page.locator('.site-nav .nav-group').count(), 7);
      for (const group of await page.locator('.site-nav .nav-group').all()) {
        await group.locator('summary').click();
        assert.equal(await group.getAttribute('open'), '');
        assert.ok(await group.locator('a').count());
        await page.keyboard.press('Escape');
        assert.equal(await group.getAttribute('open'), null);
      }
      await page.locator('#calendar-more > summary').click();
      assert.equal(await page.locator('#calendar-more').getAttribute('open'), '');
      const expanded = await page.evaluate(() => {
        const box=s=>document.querySelector(s).getBoundingClientRect();
        const main=box('#main'), calendar=box('#calendar-more'), dates=box('#calendar'), watch=box('#regulatory-updates'), news=box('.dashboard-grid');
        const compact=[...document.querySelectorAll('#calendar-preview .deadline a')].map(a=>a.href);
        const all=[...document.querySelectorAll('#calendar .deadline a')].map(a=>a.href);
        const cells=[...document.querySelectorAll('#calendar .deadline')].slice(0,2).map(e=>e.getBoundingClientRect());
        return {main:main.width,calendar:calendar.width,dates:dates.width,watch:watch.width,calendarBottom:calendar.bottom,newsTop:news.top,
          compactKept:compact.every(url=>all.includes(url)),cells:cells.map(r=>({x:r.x,y:r.y,width:r.width}))};
      });
      assert.ok(Math.abs(expanded.calendar-expanded.main)<2 && expanded.dates>expanded.main-42 && expanded.watch>expanded.main-42,
        'Expanded calendar and regulatory updates must use both sides of the page');
      assert.ok(expanded.newsTop>=expanded.calendarBottom-1,'News cannot leave a white column beside the expanded calendar');
      assert.ok(expanded.compactKept,'All preview dates must retain their detailed entries in the full calendar');
      if(viewport.width>1000 && expanded.cells.length===2) {
        assert.ok(Math.abs(expanded.cells[0].y-expanded.cells[1].y)<2 && expanded.cells[1].x>expanded.cells[0].x,
          'Calendar dates use two columns on desktop');
      }
      await page.locator('#calendar-more > summary').click();
      assert.equal(await page.locator('#calendar-more').getAttribute('open'), null);
      await page.goto(base + '#deadlines');
      await page.waitForFunction(() => document.querySelector('#calendar-more').open);
      await page.locator('#calendar-more > summary').click();
      assert.equal(await page.locator('#calendar-more').getAttribute('open'), null);
      await page.locator('.calendar-jump').click();
      await page.waitForFunction(() => location.hash==='#calendar-more' && document.querySelector('#calendar-more').open);
      await page.locator('#calendar-more > summary').click();
      await page.locator('#region').selectOption({index:1});
      assert.equal(await page.locator('.regional-results').getAttribute('open'), '');
      await page.goto(base + '#case-studies');
      await page.waitForFunction(() => document.querySelector('#case-studies').closest('details').open);
      await page.goto(base + '#latest');
      await page.waitForFunction(() => document.querySelector('#archive-results').open);
      await nonempty(page, '#count');
      assert.equal(await page.locator('#print-button').count(), 1);
      assert.equal(await page.locator('#print-weekly').count(), 1);
      await page.emulateMedia({media:'print'});
      assert.equal(await page.locator('#daily-brief').isVisible(), true);
      assert.equal(await page.locator('.dashboard-grid').isVisible(), false);
      assert.equal(await page.locator('.dashboard-overview').isVisible(), false);
      assert.equal(await page.locator('#calendar-more').isVisible(), false);
      await page.emulateMedia({media:'screen'});
      await page.goto(base);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      assert.ok(overflow <= 2, 'Homepage horizontal overflow: ' + overflow + 'px');
      console.log('Homepage controls and responsive width pass at ' + viewport.width + 'px');
      for (const file of files) {
        const response = await page.goto(base + file, {waitUntil:'load'});
        assert.equal(response.status(), 200, file);
        // Allow locally fetched generated snapshots to render.
        await page.waitForLoadState('domcontentloaded');
        if (file === 'safety-statistics.html') await nonempty(page, '#latest-statistics');
        if (file === 'osha.html') {
          await page.waitForFunction(() => document.querySelector('#alert-status').textContent.startsWith('Showing'));
          assert.equal(await page.locator('#alert-agency').inputValue(),'OSHA');
          await page.locator('#alert-type').selectOption('Final rule');
          await page.waitForFunction(() => [...document.querySelectorAll('#alert-list .meta')].every(n => /Final rule|Effective date|Comment deadline/.test(n.textContent)));
          await nonempty(page,'#osha-center-dates');
        }
        if (file === 'sources.html') await nonempty(page, '#source-health-overview');
      }
      if (viewport.width === 1440) {
        const data = JSON.parse(fs.readFileSync('site/data.js','utf8').replace(/^window\.HUB_DATA = /,'').replace(/;\s*$/,''));
        data.sources.push({name:'Partial coverage fixture',url:'https://example.invalid/',ok:true,
          discovered:4,added:1,unverifiedLinks:2,rejections:{unverifiedLink:2},checkedAt:snapshotTime.toISOString()});
        data.sources.push({name:'Empty index fixture',url:'https://example.invalid/',ok:true,
          discovered:0,added:0,rejections:{},checkedAt:snapshotTime.toISOString()});
        const routeData = '**/data.js?*';
        await context.route(routeData,route=>route.fulfill({contentType:'application/javascript',body:'window.HUB_DATA = '+JSON.stringify(data)+';'}));
        await page.goto(base+'sources.html');
        await page.getByRole('heading',{name:'Partial coverage fixture'}).waitFor();
        const partial = page.locator('article').filter({has:page.getByRole('heading',{name:'Partial coverage fixture'})});
        const empty = page.locator('article').filter({has:page.getByRole('heading',{name:'Empty index fixture'})});
        assert.match(await partial.innerText(),/Partial coverage · candidate links unverified/);
        assert.match(await empty.innerText(),/Checked · no records detected/);
        await page.getByLabel('Filter Industry, regional and daily specialist checks').selectOption('failed');
        assert.ok(await partial.isVisible(),'Partial detection remains in incomplete-check filter even when some articles added');
        assert.equal(await empty.isVisible(),false);
        await context.unroute(routeData);

        const storm = JSON.parse(fs.readFileSync('site/storm-watch.json','utf8'));
        const day = new Intl.DateTimeFormat('sv-SE',{timeZone:'America/New_York'}).format(snapshotTime);
        const loc = storm.locations['long-island'];
        storm.generatedAt = snapshotTime.toISOString();
        loc.days = [{...loc.days[0],date:day,level:'High',reasons:[{level:'High',reason:'Legacy warning collection fixture',url:'https://api.weather.gov/alerts/active?point=40.79,-73.41'}],alerts:[{
          event:'High Wind Warning',headline:'High Wind Warning fixture',
          url:'https://api.weather.gov/alerts/urn:oid:2.49.0.1.840.0.fixture.001.1',
          start:snapshotTime.toISOString(),end:new Date(snapshotTime.getTime()+3600000).toISOString(),
          expires:new Date(snapshotTime.getTime()-1000).toISOString(),
        }]}];
        await context.route('**/storm-watch.json',route=>route.fulfill({json:storm}));
        await page.goto(base+'storm-watch.html');
        await page.locator('#storm-place').selectOption('long-island');
        await page.getByText(/High Wind Warning fixture · expected through/).waitFor();
        assert.match(await page.getByText(/High Wind Warning fixture · expected through/).innerText(),/message refresh due; verify latest NWS warning/);
        assert.match(await page.locator('#storm-status').innerText(),/NWS alert message refresh due/);
        assert.equal(await page.getByRole('link',{name:/Legacy warning collection fixture/}).getAttribute('href'),'https://www.weather.gov/alerts');
        const exactUrl = loc.days[0].alerts[0].url;
        const notice = page.getByRole('link',{name:/High Wind Warning fixture · expected through/});
        assert.match(await notice.getAttribute('href'),/^weather-alert\.html\?notice=/);
        await context.route(exactUrl,route=>route.fulfill({json:{properties:{
          event:'High Wind Warning',headline:'Fixture wind warning',description:'Official notice text',
          instruction:'Take precautions',senderName:'NWS fixture',areaDesc:'Fixture region',
          sent:snapshotTime.toISOString(),expires:new Date(snapshotTime.getTime()+3600000).toISOString(),
        }}}));
        await notice.click();
        await page.getByRole('heading',{name:'Fixture wind warning'}).waitFor();
        assert.match(await page.locator('#alert-record').innerText(),/Official notice text/);
        assert.equal(await page.locator('#alert-raw').getAttribute('href'),exactUrl);
        await context.unroute(exactUrl);
        await page.goto(base+'weather-alert.html?notice='+encodeURIComponent('https://example.invalid/alerts/urn:oid:test'));
        assert.match(await page.locator('#alert-status').innerText(),/No valid National Weather Service notice/);
        await page.goto(base+'weather-alert.html?notice='+encodeURIComponent(exactUrl));
        await page.getByText(/This specific notice is no longer available/).waitFor();
        await context.unroute('**/storm-watch.json');
      }
      assert.deepEqual(errors, [], 'Uncaught browser exceptions at ' + viewport.width + 'px');
      await context.close();
    }
    console.log('All ' + files.length + ' routes and desktop/mobile browser smoke checks passed.');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
