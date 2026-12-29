"""Feature-preservation contract captured from the pre-dashboard layout."""
import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
BASELINE = json.loads((Path(__file__).with_name("layout_feature_baseline.json")).read_text())


class Inventory(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.ids = {}
        self.links = set()
        self.scripts = []
        self.summaries = []
        self.in_summary = False
        self.feed(markup)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids[attrs["id"]] = tag
        if "href" in attrs:
            self.links.add(attrs["href"])
        if tag == "script" and "src" in attrs:
            self.scripts.append([attrs["src"], attrs.get("data-view")])
        if tag == "summary":
            self.in_summary = True

    def handle_endtag(self, tag):
        if tag == "summary":
            self.in_summary = False

    def handle_data(self, value):
        if self.in_summary:
            self.summaries.append(value.strip())


class DashboardLayout(unittest.TestCase):
    def test_preserve_routes_content_links_ids_and_scripts(self):
        for name, baseline in BASELINE["pages"].items():
            with self.subTest(page=name):
                markup = (SITE / name).read_text()
                # Generated traffic blocks may legitimately change every refresh.
                markup = re.sub(r"<!-- traffic(?::lead)?:begin -->.*?<!-- traffic(?::lead)?:end -->", "", markup, flags=re.S)
                content = re.sub(r"<!-- (NAV|FOOTER):START -->.*?<!-- \1:END -->", "", markup, flags=re.S)
                page = Inventory(content)
                self.assertEqual({}, {id_: tag for id_, tag in baseline["ids"].items()
                                      if page.ids.get(id_) != tag})
                self.assertFalse(set(baseline["links"]) - page.links)
                # Cache-busting query values may change without removing a script.
                def script_paths(scripts):
                    return {(src.split("?", 1)[0], view.split("?", 1)[0] if view else None)
                            for src, view in scripts}
                self.assertFalse(script_paths(baseline["scripts"]) - script_paths(page.scripts))

    def test_seven_navigation_groups_preserve_shared_links(self):
        nav = Inventory((ROOT / "layout/nav.html").read_text())
        footer = Inventory((ROOT / "layout/footer.html").read_text())
        self.assertEqual(["Dashboard", "Intelligence", "Safety & Compliance",
                          "Field Operations", "Training & Resources", "Data & Analytics",
                          "Briefings"], nav.summaries)
        self.assertFalse(set(BASELINE["shared_links"]) - nav.links - footer.links)

    def test_dashboard_order_and_print_contract(self):
        html = (SITE / "index.html").read_text()
        anchors = ['id="osha-priority"', 'id="critical-alerts"', 'id="source-intelligence"',
                   'id="weather-bar"', 'id="quote-of-the-day"', 'id="one-number"',
                   'id="quarter-end"', 'id="deadlines"', 'id="safety"', 'id="calendar-more"',
                   'id="featured"', 'id="top"', 'id="regional"', 'id="quick-access-heading"',
                   'id="daily-risk"', 'id="digest"', 'id="latest"', 'id="daily-brief"', 'id="weekly-brief"']
        self.assertEqual(sorted(html.index(anchor) for anchor in anchors),
                         [html.index(anchor) for anchor in anchors])
        self.assertIn('<details id="calendar-more">', html)
        css = (SITE / "style.css").read_text()
        self.assertIn(".dashboard-grid,.dashboard-quick,.dashboard-content{display:none!important}", css)
        self.assertIn("#daily-brief[hidden]{display:block}", css)
        self.assertIn("body.print-weekly #weekly-brief{display:block}", css)

    def test_priority_alerts_and_quick_card_order(self):
        import html as entities
        markup = (SITE / "index.html").read_text()
        between = markup.split("<!-- NAV:END -->", 1)[1].lstrip()
        self.assertTrue(between.startswith('<section id="osha-priority"'))
        cards = re.search(r'<ul class="quick-access-grid">(.*?)</ul>', markup, re.S)[1]
        labels = [entities.unescape(x).strip() for x in re.findall(r'<a [^>]+>([^<]+)</a>', cards)]
        self.assertEqual(labels, sorted(labels, key=str.casefold))
        self.assertIn('href="osha.html"', cards)
        osha = (SITE / "osha.html").read_text()
        self.assertIn('<option selected>OSHA</option>', osha)
        self.assertIn('<select id="alert-type">', osha)
        self.assertIn('osha.html', (SITE / "sitemap.xml").read_text())


    def test_official_quickcard_directory(self):
        import html
        from urllib.parse import urlsplit
        osha = (SITE / "osha.html").read_text()
        entries = re.findall(r'<li class="quickcard-entry">(.*?)</li>', osha, re.S)
        self.assertEqual(len(entries), 75)
        titles = [html.unescape(re.search(r'<h3><a [^>]+>(.*?)</a></h3>', e)[1]) for e in entries]
        self.assertEqual(titles, sorted(titles, key=lambda title: title.replace(chr(34), "").replace(chr(39), "").casefold()))
        links = [html.unescape(url) for e in entries for url in re.findall(r'<a href="([^"]+)">[^<]+ PDF</a>', e)]
        self.assertEqual(len(links), 153)
        for url in links:
            parsed = urlsplit(url)
            self.assertEqual(parsed.scheme, "https")
            self.assertEqual(parsed.hostname, "www.osha.gov")
            self.assertTrue(parsed.path.lower().endswith(".pdf"))
        self.assertIn('href="osha.html#quickcards"', (SITE / "index.html").read_text())


if __name__ == "__main__":
    unittest.main()
