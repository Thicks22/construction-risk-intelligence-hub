const assert = require('node:assert/strict');
const fs = require('node:fs');
const health = require('node:vm').runInNewContext(fs.readFileSync('site/zone-health.js','utf8')+';zoneHealth');
const day = '2026-12-14';
const stamp = day+'T16:00:00Z';
const now = Date.parse(stamp);
const row = {start:day,end:'2026-12-19',route:'NY 27',direction:'Eastbound',county:'Suffolk'};
const event = {roads:[row.route],direction:row.direction,county:row.county,begins:stamp,
  plannedEnd:row.end+'T16:00:00Z',confirmed:true};
const feed = {metadata:{status:'verified',lastSuccess:stamp,dataAsOf:stamp},features:[{properties:event}]};
assert.equal(health.crossCheck(row,feed,day,now),'Corroborated by active NYSDOT work zone');
assert.match(health.crossCheck({...row,direction:'Westbound'},feed,day,now),/^No matching/);
assert.equal(health.crossCheck({...row,direction:null},feed,day,now),'Not checked');
assert.equal(health.crossCheck(row,feed,day,now+3600001),'Not checked');
const schedule={firstDate:day,lastDate:row.end,status:'verified'};
assert.equal(health.ended(schedule,row.end,String),'');
assert.match(health.ended(schedule,'2026-12-20',String),/has ended. NYSDOT has not posted a newer one/);
assert.doesNotMatch(health.ended({...schedule,status:'unavailable'},'2026-12-20',String),/has not posted/);
