import copy
import io
import json
import os
import subprocess
import unittest
from pathlib import Path
from contextlib import redirect_stdout
from datetime import timedelta
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError

import camera_schedule as cameras
import work_zones_live as live

ROOT = Path(__file__).resolve().parents[1]
CACHE = json.loads(cameras.LOCATIONS.read_text())
SEGMENT = next(r for r in CACHE if r['route']=='NY 27')
# Use dates from the archived deployment as a fixed test clock only.
START = live.instant('2026-12-14T05:00:00Z')
END = live.instant('2026-12-19T05:00:00Z')


def fixture():
    return dict(type='Feature',id='fixture',geometry=copy.deepcopy(SEGMENT['geometry']),
        properties=dict(core_details=dict(event_type='work-zone',road_names=[SEGMENT['route']],
            direction='eastbound',description=SEGMENT['county']+' County',update_date=START.isoformat()),
            start_date=START.isoformat(),end_date=END.isoformat(),vehicle_impact='unknown'))


def feed(features):
    return dict(type='FeatureCollection',feed_info=dict(version='4.1',update_date=START.isoformat()),
                features=features)


class WorkZones(unittest.TestCase):
    def test_wzdx_and_event(self):
        a=fixture()
        self.assertEqual(live.event(a,START)['properties']['county'],SEGMENT['county'])
        b=fixture()
        b['properties']['core_details']['event_type']='detour'
        self.assertEqual(len(live.parse(feed([a,a,b]),START)[1]),1)
        self.assertIsNone(live.event(a,END+timedelta(days=2)))
        a['properties']['core_details']['update_date']=(START-live.MAX_AGE-timedelta(hours=1)).isoformat()
        self.assertIsNone(live.event(a,START))

    def test_invalid(self):
        row=fixture()
        row['geometry']['coordinates'][0].reverse()
        self.assertFalse(live.parse(feed([row]),START)[1])
        row=fixture()
        row['properties']['end_date']='invalid'
        self.assertFalse(live.parse(feed([row]),START)[1])
        row['properties']['end_date']=(START-timedelta(seconds=1)).isoformat()
        self.assertIsNone(live.event(row,START))

    def test_no_secret(self):
        with patch.dict(os.environ,{},clear=True),patch.object(live,'request_feed') as get:
            result=live.snapshot({},START)
            self.assertEqual(result['metadata']['status'],'not configured')
            get.assert_not_called()
            self.assertEqual(live.digest(result),live.digest(dict(result,generatedAt=END.isoformat())))

    def test_scrub_failure(self):
        stream=io.StringIO()
        with patch.dict(os.environ,NY511_CARS_APPROVED='true'),patch.object(live,'build_opener') as opener,redirect_stdout(stream):
            opener.return_value.open.side_effect=HTTPError('https://example.invalid/?private',403,'private',{},None)
            # Mock transport and authentication. No credential values.
            with patch.object(live.base64,'b64encode',return_value=b''):
                result,error=live.request_feed(MagicMock())
        self.assertIsNone(result)
        self.assertEqual(error,'511NY · HTTP 403 request failed')
        self.assertEqual(stream.getvalue(),'')

    def test_preserve(self):
        prior=dict(metadata=dict(lastSuccess=START.isoformat()),features=[live.event(fixture(),START)])
        for response in [(None,'511NY · HTTP 403 request failed'),(feed([]),None)]:
            with patch.object(live.os,'environ'),patch.object(live,'request_feed',return_value=response):
                checked=live.snapshot(prior,START+timedelta(minutes=15))
                self.assertEqual(checked['features'],prior['features'])
                self.assertEqual(checked['metadata']['lastSuccess'],START.isoformat())
                self.assertTrue(checked['metadata']['stale'])

    def test_backoff(self):
        with patch.object(live.os,'environ'),patch.object(live,'request_feed',return_value=(None,'511NY · HTTP 429 request failed')) as get:
            first=live.snapshot({},START)
            second=live.snapshot(first,START+timedelta(minutes=15))
            self.assertEqual(live.digest(first),live.digest(second))
            get.assert_called_once()

    def test_secret_scan(self):
        credential=os.environ.get('NY511_API_KEY')
        paths=set(subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0'))
        paths.update(str(p.relative_to(ROOT)) for p in (ROOT/'site').rglob('*'))
        for name in paths:
            if not (ROOT/name).is_file():
                continue
            content=(ROOT/name).read_bytes()
            if credential and credential.encode() in content:
                self.fail('Credential found in output')
            if (live.ENDPOINT+'?').encode() in content:
                self.fail('Unexpected query URL')

    def test_unmapped(self):
        item={k:SEGMENT[k] for k in ('route','county','location')}
        rows=[dict(item,start=START.date().isoformat(),end=END.date().isoformat())]
        feature=cameras.make_snapshot({},rows,cameras.SOURCE,[],START.isoformat())['features'][0]
        self.assertIsNone(feature['geometry'])
        self.assertEqual(feature['properties']['precision'],'Not mapped')
