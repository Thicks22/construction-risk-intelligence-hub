"""Local links, page anchors and generated layout boundaries."""
from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import unquote, urlsplit
from unittest.mock import patch

import refresh

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids = []
        self.links = []
        self.feed(path.read_text())
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        for key in ("href","src","data-view"):
            if key in attrs:
                self.links.append((attrs[key],self.getpos()[0]))


class SiteStructure(unittest.TestCase):
    def test_links_and_anchors(self):
        pages = {p.name:Page(p) for p in SITE.glob("*.html")}
        dynamic = {"toolbox-talks.html":{r["id"] for r in json.loads((SITE/"toolbox-talks.json").read_text())},
                   "sources.html":{"manual-checks","dob-source-checks"}}
        for name,page in pages.items():
            self.assertFalse([i for i,n in Counter(page.ids).items() if n>1],name)
            for url,line in page.links:
                u=urlsplit(url)
                if u.scheme or u.netloc:
                    continue
                target=(SITE/unquote(u.path)).resolve() if u.path else SITE/name
                if target.is_dir():
                    target=target/"index.html"
                self.assertTrue(target.is_file(),f"{name}:{line}: missing {url}")
                if target.suffix==".html" and u.fragment:
                    ids=set(pages[target.name].ids)|dynamic.get(target.name,set())
                    self.assertIn(unquote(u.fragment),ids,f"{name}:{line}: {url}")

    def test_traffic_generated_regions_only(self):
        original=(SITE/"traffic.html").read_text()
        def outside(text):
            for label in ("traffic","traffic:lead"):
                begin,end=f"<!-- {label}:begin -->",f"<!-- {label}:end -->"
                before,rest=text.split(begin,1)
                _,after=rest.split(end,1)
                text=before+begin+end+after
            return text
        with TemporaryDirectory() as tmp:
            traffic=Path(tmp)/"traffic.html"
            traffic.write_text(original)
            with patch.object(refresh,"DATA",Path(tmp)/"data.js"):
                refresh.render_traffic_page([])
            self.assertEqual(outside(traffic.read_text()),outside(original))
