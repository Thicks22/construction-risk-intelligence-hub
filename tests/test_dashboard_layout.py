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
                self.assertTrue(all(script in page.scripts for script in baseline["scripts"]))

    def test_seven_navigation_groups_preserve_shared_links(self):
        nav = Inventory((ROOT / "layout/nav.html").read_text())
        footer = Inventory((ROOT / "layout/footer.html").read_text())
        self.assertEqual(["Dashboard", "Intelligence", "Safety & Compliance",
                          "Field Operations", "Training & Resources", "Data & Analytics",
                          "Briefings"], nav.summaries)
        self.assertFalse(set(BASELINE["shared_links"]) - nav.links - footer.links)

    def test_dashboard_order_and_print_contract(self):
        html = (SITE / "index.html").read_text()
        anchors = ['id="source-intelligence"', 'id="weather-bar"', 'id="regional"',
                   'id="quote-of-the-day"', 'id="critical-alerts"', 'id="featured"',
                   'id="top"', 'id="deadlines"', 'id="one-number"', 'id="safety"',
                   'id="quarter-end"', 'id="quick-access-heading"', 'id="latest"',
                   'id="daily-risk"', 'id="digest"', 'id="daily-brief"', 'id="weekly-brief"']
        self.assertEqual(sorted(html.index(anchor) for anchor in anchors),
                         [html.index(anchor) for anchor in anchors])
        self.assertIn('<details id="calendar-more">', html)
        css = (SITE / "style.css").read_text()
        self.assertIn(".dashboard-grid,.dashboard-quick,.dashboard-content{display:none!important}", css)
        self.assertIn("#daily-brief[hidden]{display:block}", css)
        self.assertIn("body.print-weekly #weekly-brief{display:block}", css)


if __name__ == "__main__":
    unittest.main()
