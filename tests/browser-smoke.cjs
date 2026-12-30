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
        '#top','#calendar-preview','#weekly-statistic','#daily-brief','#weekly-brief','#priority-dates','#osha-preview-status','#osha-updates','#safety-stories']) {
        await nonempty(page, selector);
      }
      await page.waitForFunction(() => document.querySelectorAll('#weather-days li').length === 7);
      assert.ok(await page.locator('#osha-preview > article:visible').count() <= 1, 'At most one final rule or ruling at the top');
      assert.ok(await page.locator('#priority-dates > article:visible').count() <= 1, 'At most one upcoming date in the homepage preview');
      assert.ok(!(await page.locator('#priority-dates').innerText()).match(/comment deadline/i),
        'The priority date must not present an optional comment deadline as mandatory');
      assert.equal(await page.getByRole('heading',{name:'Next mandatory compliance deadline'}).count(),1);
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
        const safety = await page.locator('#safety').boundingBox();
        assert.ok(Math.abs(safety.width-overview.mainWidth)<2, 'Lower OSHA section spans all three columns');
        const row = await page.evaluate(() => {
          const b=s=>document.querySelector(s).getBoundingClientRect();
          const left=b('.dashboard-overview-left'),right=b('.dashboard-overview-right'),art=b('.dashboard-banner'),safety=b('#safety');
          return {bottomError:Math.max(Math.abs(left.bottom-art.bottom),Math.abs(right.bottom-art.bottom)),gap:safety.top-art.bottom};
        });
        assert.ok(row.bottomError<2 && row.gap>=0 && row.gap<=20,'No blank desktop strip left or right of the artwork or OSHA desk');
      }
      const priority = await page.locator('#osha-priority').boundingBox();
      const ticker = await page.locator('#source-intelligence').boundingBox();
      assert.ok(priority.y < ticker.y, 'Regulatory alerts must appear before the ticker');
      assert.equal(await page.locator('#osha-priority #alert-options').count(),0,'Notification controls should not bulk up the top alert strip');
      assert.equal(await page.locator('#safety #alert-options').count(),1);
      assert.ok(await page.locator('#osha-priority').evaluate(e=>getComputedStyle(e).backgroundColor==='rgb(252, 240, 239)'));
      const labels = await page.locator('#osha-preview .meta strong').allTextContents();
      assert.ok(labels.every(label => /^(Final rule|Court ruling)/.test(label)),'Only final rules and rulings at the top');
      assert.equal(await page.locator('#safety .safety-quick-links a').count(),6);
      assert.equal(await page.locator('#safety a[href="osha.html#quickcards"]').isVisible(),true);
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
          const titles = await page.locator('.quickcard-entry h3 a').allTextContents();
          assert.equal(titles.length,75);
          assert.deepEqual(titles,[...titles].sort((a,b)=>a.localeCompare(b,'en',{sensitivity:'base'})));
          const direct = await page.locator('.quickcard-languages a').evaluateAll(as=>as.map(a=>a.href));
          assert.equal(direct.length,153);
          assert.ok(direct.every(u=>new URL(u).hostname==='www.osha.gov' && new URL(u).pathname.toLowerCase().endsWith('.pdf')));
          await page.locator('#quickcard-search').fill('ladder');
          assert.ok(await page.locator('.quickcard-entry:visible').count()>0 && await page.locator('.quickcard-entry:visible').count()<75);
          assert.ok((await page.locator('.quickcard-entry:visible').allTextContents()).every(t=>/ladder/i.test(t)));
          await page.locator('#quickcard-search').fill('not an existing pamphlet');
          assert.equal(await page.locator('.quickcard-entry:visible').count(),0);
          await page.locator('#quickcard-search').fill('');
          assert.equal(await page.locator('.quickcard-entry:visible').count(),75);
          assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth-document.documentElement.clientWidth<=2));
        }
        if (file === 'sources.html') await nonempty(page, '#source-health-overview');
      }
      if (viewport.width === 1440) {
        const alertDay = new Intl.DateTimeFormat('sv-SE',{timeZone:'America/New_York'}).format(snapshotTime);
        const priorDay = new Intl.DateTimeFormat('sv-SE',{timeZone:'America/New_York'}).format(new Date(snapshotTime.getTime()-86400000));
        const alertFixture = {updated:snapshotTime.toISOString(),checks:{fixture:{ok:true}},alerts:[
          {id:'notice',date:alertDay,agency:'OSHA',type:'Notice',title:'Paperwork notice fixture',url:'https://example.invalid/notice',deadlines:{comment:'2030-01-01'}},
          {id:'proposal',date:alertDay,agency:'OSHA',type:'Proposed rule',title:'Proposed rule fixture',url:'https://example.invalid/proposal',deadlines:{}},
          {id:'court',date:priorDay,agency:'OSHA',type:'Official news release',title:'OSHA court decision on rule fixture',url:'https://example.invalid/court',deadlines:{}},
        ]};
        await context.route('**/alerts.json',route=>route.fulfill({json:alertFixture}));
        await page.goto(base);
        await page.getByText('OSHA court decision on rule fixture',{exact:true}).first().waitFor();
        assert.equal(await page.locator('#osha-preview article').count(),1);
        assert.match(await page.locator('#osha-preview').innerText(),/Court ruling · agency release/);
        assert.match(await page.locator('#osha-updates').innerText(),/Proposed rule fixture/);
        assert.match(await page.locator('#osha-updates').innerText(),/Paperwork notice fixture/);
        assert.equal(await page.locator('#osha-priority').getByText('Proposed rule fixture',{exact:true}).count(),0);
        await context.unroute('**/alerts.json');

        const data = JSON.parse(fs.readFileSync('site/data.js','utf8').replace(/^window\.HUB_DATA = /,'').replace(/;\s*$/,''));
        // Replay a calendar with an earlier comment opportunity, later required
        // action, and another later obligation. The visible top slot must pick
        // the required action while the earlier comment stays in the calendar.
        const datePlus = days => new Intl.DateTimeFormat('sv-SE',{timeZone:'America/New_York'})
          .format(new Date(snapshotTime.getTime()+days*86400000));
        const isolatedData = {...data,
          articles:data.articles.map(a=>({...a,effective:null,comment:null})),
          dobNotices:{...data.dobNotices,records:[]}};
        const model = data.articles.find(a=>a.priorityRegulation && a.kind==='Final rule') || data.articles[0];
        const proposalDate = {...model,title:'Unfinalized effective date fixture',url:'https://example.invalid/proposed-date',
          date:alertDay,kind:'Proposed rule',regulatoryStatus:'Proposed rule',priorityRegulation:true,
          effective:datePlus(2),comment:null};
        const finalDate = {...model,title:'Confirmed effective date fixture',url:'https://example.invalid/final-date',
          date:alertDay,kind:'Final rule',regulatoryStatus:'Final rule',priorityRegulation:true,
          effective:datePlus(3),comment:null};
        isolatedData.articles.push(proposalDate,finalDate);
        const fieldRoute = '**/field-watch.js?*';
        const fixtureRoute = '**/data.js?*';
        let includeObligations = true;
        const comment = {date:datePlus(1),type:'Public comment deadline',jurisdiction:'Fixture',
          title:'Optional comment fixture',url:'https://example.invalid/comment',action:'Optional'};
        const posting = {date:datePlus(4),type:'Posting deadline',jurisdiction:'Covered establishments',
          title:'Required posting fixture',url:'https://example.invalid/posting',action:'Required'};
        const filing = {date:datePlus(8),type:'Filing deadline',jurisdiction:'Covered establishments',
          title:'Later filing fixture',url:'https://example.invalid/filing',action:'Required'};
        await context.route(fixtureRoute,route=>route.fulfill({contentType:'application/javascript',body:'window.HUB_DATA = '+JSON.stringify(isolatedData)+';'}));
        await context.route(fieldRoute,route=>route.fulfill({contentType:'application/javascript',
          body:'window.FIELD_WATCH = '+JSON.stringify({dates:includeObligations?[filing,comment,posting]:[comment],updates:[]})+';'}));
        await page.goto(base);
        await nonempty(page,'#priority-dates');
        assert.match(await page.locator('#priority-dates').innerText(),/Required posting fixture/);
        assert.match(await page.locator('#priority-dates').innerText(),/Covered establishments/);
        assert.equal(await page.locator('#priority-dates article').count(),1);
        assert.match(await page.locator('#calendar-preview').innerText(),/Optional comment fixture/);
        await page.locator('#calendar-more > summary').click();
        assert.ok(await page.locator('#calendar').getByText('Optional comment fixture',{exact:true}).isVisible());
        assert.ok(await page.locator('#calendar').getByText('Required posting fixture',{exact:true}).isVisible());
        includeObligations = false;
        await page.goto(base);
        await nonempty(page,'#priority-dates');
        assert.match(await page.locator('#priority-dates').innerText(),/No upcoming mandatory deadline verified/);
        assert.equal(await page.locator('#priority-dates article').count(),0);
        assert.match(await page.locator('#calendar-preview').innerText(),/Optional comment fixture/);
        assert.ok(await page.locator('#calendar').getByText('Confirmed effective date fixture',{exact:true}).count());
        await context.unroute(fieldRoute);
        await context.unroute(fixtureRoute);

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
