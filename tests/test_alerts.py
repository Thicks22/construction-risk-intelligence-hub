import io
import json
from contextlib import redirect_stdout
from datetime import date
import os
from pathlib import Path
import re
import subprocess
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from xml.etree import ElementTree as ET

import alerts

STAMP = '2026-01-15T15:00:00+00:00'


def example(agency='OSHA'):
    slug = next(s for s,a in alerts.CFG['agencies'].items() if a == agency)
    return dict(agencies=[dict(slug=slug)], title='Example construction standard',
                type='Proposed Rule', publication_date='2026-01-14', abstract=None,
                comments_close_on='2026-02-14', document_number='2026-00001',
                html_url='https://www.federalregister.gov/documents/2026/01/14/2026-00001/example')


class AlertChecks(unittest.TestCase):
    def test_types(self):
        for agency in ('DOL', 'OSHA', 'MSHA'):
            record = alerts.classify(example(agency))
            self.assertEqual((record['agency'],record['type']), (agency,'Proposed rule'))
            self.assertEqual(record['deadlines']['comment'],'2026-02-14')
            self.assertNotIn('summary',record)
        self.assertEqual(record['tag'],'Mines & Quarries')
        final = alerts.classify(dict(example(),type='Rule',effective_on='2026-02-20',
                                     abstract='Compliance is required by March 1, 2026.'))
        self.assertEqual(final['type'],'Final rule')
        self.assertEqual(final['deadlines']['compliance'],'2026-03-01')
        self.assertEqual(final['deadlines']['effective'],'2026-02-20')
        self.assertIsNone(alerts.classify(dict(example(),agencies=[dict(slug='other')])))
        self.assertIsNone(alerts.classify(dict(example('DOL'),title='Museum opening')))
        with self.assertRaises(ValueError):
            alerts.classify(dict(example(),html_url='https://example.org/'))

    def test_empty_federal_register_window(self):
        with patch.object(alerts, "read", return_value=json.dumps({"count": 0})):
            self.assertEqual(list(alerts.register("mine-safety-and-health-administration", "2026-01-01")), [])

    def test_silent_seed_and_replays(self):
        one = alerts.classify(example())
        two = dict(one,id='second')
        sent = []
        state = alerts.notifications({},[one],True,sent.append)
        self.assertFalse(sent)
        state = alerts.notifications(state,[one,two,two],True,sent.append)
        alerts.notifications(state,[two],True,sent.append)
        self.assertEqual(sent,[two])

    def test_redaction_and_recovery(self):
        def fake(url):
            if 'osha.gov' in url:
                raise HTTPError(url+'?private=hidden',403,'private=hidden',{},None)
            if 'dol.gov' in url:
                return b'<rss><channel/></rss>'
            return json.dumps({'total_pages':1,'results':[example()]}).encode()
        log = io.StringIO()
        old = {'checks':{'OSHA news':{'lastSuccess':'2026-01-13T14:00:00Z'}}}
        with patch.dict(os.environ,{},clear=True), patch.object(alerts,'read',fake), redirect_stdout(log):
            data = alerts.collect(old,STAMP,date(2026,1,15))
        check = data['checks']['OSHA news']
        self.assertFalse(check['ok'])
        self.assertEqual(check['lastSuccess'],'2026-01-13T14:00:00Z')
        self.assertEqual(check['lastFailure'],STAMP)
        self.assertIn('403',check['error'])
        self.assertNotRegex(log.getvalue()+check['error'],r'http[s]?://|private|hidden|\?')
        self.assertTrue(data['checks']['DOL news']['ok'])
        self.assertEqual(data['checks']['OSHA enforcement']['error'],'not configured')
        self.assertEqual(len(data['alerts']),1)

    def test_published_atom(self):
        data = json.loads((alerts.SITE/'alerts.json').read_text())
        feed = ET.parse(alerts.SITE/'alerts.xml')
        ns = '{'+alerts.ATOM+'}'
        ids = [e.findtext(ns+'id') for e in feed.findall(ns+'entry')]
        self.assertTrue(ids)
        self.assertEqual(ids,[alerts.HOME+'alerts.xml#'+a['id'] for a in data['alerts']])
        self.assertEqual(len(ids),len(set(ids)))
        self.assertTrue(all(a['agency'] in ('DOL','MSHA','OSHA') for a in data['alerts']))
        self.assertEqual(alerts.atom(data),(alerts.SITE/'alerts.xml').read_bytes())

    def test_no_credential_pattern(self):
        paths = set(subprocess.check_output(['git','ls-files','-z'],cwd=alerts.ROOT).decode().split('\0'))
        paths.update(str(p.relative_to(alerts.ROOT)) for p in alerts.SITE.rglob('*'))
        for name in paths:
            path = alerts.ROOT / name
            if not path.is_file():
                continue
            content = path.read_bytes()
            if re.search(rb'(?i)[?&]x-api-key=[^\s&]+', content):
                self.fail('Credential query in '+name)
            for token in re.findall(rb'(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])', content):
                if all(re.search(pattern,token) for pattern in (b'[a-z]', b'[A-Z]', b'[0-9]')):
                    self.fail('Possible credential in '+name)
