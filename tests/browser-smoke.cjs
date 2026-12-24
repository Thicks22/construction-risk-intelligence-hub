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
    for (const viewport of [{width: 1440,height: 1000}, {width: 390,height: 844}]) {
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
      const groups = await page.evaluate(() => {
        const box = s => document.querySelector(s).getBoundingClientRect();
        const lead = box('.dashboard-lead'), rail = box('.dashboard-rail');
        const signals = box('.dashboard-signals'), main = box('#main');
        return {leadBottom:lead.bottom, railBottom:rail.bottom, signalsTop:signals.top,
          signalsWidth:signals.width, mainWidth:main.width, statTop:box('#one-number').top,
          safetyTop:box('#safety').top, operationsTop:box('.dashboard-operational').top};
      });
      assert.ok(groups.signalsTop >= Math.max(groups.leadBottom, groups.railBottom)-1,
        'Safety and operations row must start below both upper columns');
      assert.ok(groups.signalsTop - Math.max(groups.leadBottom, groups.railBottom) < 32,
        'Safety row should not leave a blank spacer');
      assert.ok(Math.abs(groups.signalsWidth-groups.mainWidth)<2,'Signals span the full dashboard');
      if(viewport.width>1000) {
        assert.ok(Math.abs(groups.statTop-groups.safetyTop)<2 && Math.abs(groups.statTop-groups.operationsTop)<2,
          'Desktop compliance and safety cards must align in one row');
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
      await page.locator('#calendar-more > summary').click();
      assert.equal(await page.locator('#calendar-more').getAttribute('open'), null);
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
      assert.deepEqual(errors, [], 'Uncaught browser exceptions at ' + viewport.width + 'px');
      await context.close();
    }
    console.log('All ' + files.length + ' routes and desktop/mobile browser smoke checks passed.');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
