import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import refresh
from source_reviews import incident_review, record_decision

ROOT = Path(__file__).resolve().parents[1]
PROFILE = json.loads((ROOT / "operational-profile.json").read_text())
STAMP = "2026-12-21T21:38:49+00:00"
TITLES = (
    "LIUNA Local 79 Workers Speak Out on Alleged Labor Broker Abuses in Affordable Housing",
    "‘Fake’ Safety Cards: Final Guilty Plea Follows Death Of Worker",
    "Federal court strikes down OSHA’s revision to its worker walkaround representation rule",
)
CONTROL = {"title": "Planning for a Safe Construction Zone",
           "url": "https://www.ehstoday.com/construction/article/55422662/planning-for-a-safe-construction-zone",
           "date": "2026-12-17", "kind": "Trade coverage",
           "acceptance": {"decision": "auto", "version": "1", "score": 77}}


def archive_fixtures():
    return [dict(CONTROL, title=title, url=url)
            for title, url in zip(TITLES, PROFILE["acceptance"]["recheckPublishedUrls"], strict=True)]


class EditorialReviewTests(unittest.TestCase):
    def test_sensitive_generic_titles_and_normal_guidance(self):
        for article in archive_fixtures():
            with self.subTest(title=article["title"]):
                requests = {}
                self.assertTrue(incident_review(article, "", [], requests, STAMP))
                self.assertEqual(len(requests), 1)
        for article in (CONTROL, dict(CONTROL, kind="Final rule",
                                      title="Final rule reflecting court decision")):
            with self.subTest(title=article["title"]):
                requests = {}
                self.assertFalse(incident_review(article, "", [], requests, STAMP))
                self.assertEqual(requests, {})

    def test_refresh_holds_exact_urls_and_respects_review_without_refetch(self):
        affected = archive_fixtures()
        affected[0]["url"] += "?utm_source=feed"
        unrelated = dict(CONTROL, title="Historical article", url="https://example.com/historical")
        data = {"articles": [*affected, CONTROL, unrelated],
                "sourceReviews": {"pending": [{"name": "Unrelated manual review"}]}}
        registry = {"priorityRegulatory": []}
        with TemporaryDirectory() as directory:
            snapshot = Path(directory) / "data.js"
            snapshot.write_text(refresh.PREFIX + json.dumps(data) + ";\n")
            with patch.object(refresh, "DATA", snapshot), patch.object(refresh, "load_history", return_value=[]), \
                    patch.object(refresh, "utc_stamp", return_value=STAMP), patch.object(refresh, "render_traffic_page") as render:
                refresh.refresh_priority(data, registry, PROFILE)
                self.assertCountEqual(data["articles"], [CONTROL, unrelated])
                self.assertEqual(len(data["editorialBackfill"]), 3)
                pending = data["sourceReviews"]["pending"]
                self.assertEqual(len(pending), 4)
                by_url = {entry.get("inspectUrl"): entry for entry in pending}
                self.assertEqual(set(by_url) - {None},
                                 {refresh.canonical(a["url"]) for a in affected})
                self.assertCountEqual(render.call_args.args[0], [CONTROL, unrelated])
                saved = json.loads(snapshot.read_text().removeprefix(refresh.PREFIX).removesuffix(";\n"))
                self.assertCountEqual(saved["articles"], [CONTROL, unrelated])
            approve = by_url[refresh.canonical(affected[0]["url"])]["id"]
            decline = by_url[refresh.canonical(affected[1]["url"])]["id"]
            history = record_decision(saved["incidentReviews"], [], approve, "approve", "", "reviewer")
            history = record_decision(saved["incidentReviews"], history, decline, "decline", "Hold", "reviewer")
            with patch.object(refresh, "DATA", snapshot), patch.object(refresh, "load_history", return_value=history), \
                    patch.object(refresh, "utc_stamp", return_value=STAMP), patch.object(refresh, "render_traffic_page"):
                refresh.refresh_priority(saved, registry, PROFILE)
                refresh.refresh_priority(saved, registry, PROFILE)
            self.assertCountEqual([a["url"] for a in saved["articles"]],
                                  [CONTROL["url"], unrelated["url"], affected[0]["url"]])
            restored = next(a for a in saved["articles"] if a["url"] == affected[0]["url"])
            self.assertEqual(restored["acceptance"]["decision"], "human-reviewed")
            self.assertEqual(restored["acceptance"]["score"], 77)
            self.assertEqual(len(saved["editorialBackfill"]), 2)
            self.assertEqual(len(saved["sourceReviews"]["pending"]), 2)
