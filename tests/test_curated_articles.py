"""Checks for the dated editorial seed and its archive integration."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import refresh
import regulatory


ROOT = Path(__file__).resolve().parents[1]
PROFILE = json.loads(refresh.PROFILE.read_text())
REGISTRY = json.loads(refresh.SOURCE_DIRECTORY.read_text())
CANDIDATES = json.loads(refresh.CURATED_ARTICLES.read_text())
STAMP = "2026-12-31T15:00:00+00:00"


class CuratedArticleTests(unittest.TestCase):
    def test_curated_selections_enter_priority_snapshot_once(self):
        data = {"articles": []}
        with TemporaryDirectory() as directory:
            snapshot = Path(directory) / "data.js"
            with patch.object(refresh, "DATA", snapshot), patch.object(refresh, "load_history", return_value=[]), \
                    patch.object(refresh, "utc_stamp", return_value=STAMP), \
                    patch.object(regulatory, "run"), patch.object(refresh, "render_traffic_page"):
                refresh.refresh_priority(data, REGISTRY, PROFILE)
                self.assertEqual({article["url"] for article in data["articles"]},
                                 {article["url"] for article in CANDIDATES})
                self.assertEqual(len(data["articles"]), len(CANDIDATES))
                self.assertTrue(all(article["curated"] and article["retrievedAt"] == STAMP
                                    and article["acceptance"]["decision"] == "curated"
                                    for article in data["articles"]))
                self.assertEqual(data["incidentReviews"], {})
                saved = json.loads(snapshot.read_text().removeprefix(refresh.PREFIX).removesuffix(";\n"))
                self.assertEqual(saved["articles"], data["articles"])
                with patch.object(refresh, "utc_stamp", return_value="2027-01-01T15:00:00+00:00"):
                    refresh.refresh_priority(saved, REGISTRY, PROFILE)
                self.assertEqual(saved["articles"], data["articles"])

    def test_seed_merge_deduplicates_existing_archive_and_preserves_history(self):
        snapshot = json.loads((ROOT / "site/data.js").read_text()
                              .removeprefix(refresh.PREFIX).removesuffix(";\n"))
        existing = deepcopy(snapshot["articles"])
        first = CANDIDATES[0]
        historical = {**first, "url": first["url"] + "?utm_source=feed",
                      "retrievedAt": "2026-12-21T22:00:00+00:00"}
        archive = {"articles": [historical] + [a for a in existing
                                               if refresh.canonical(a["url"]) != refresh.canonical(first["url"])]}
        refresh.merge_curated_articles(archive, PROFILE, REGISTRY, [], STAMP)
        same_url = [item for item in archive["articles"]
                    if refresh.canonical(item["url"]) == refresh.canonical(first["url"])]
        self.assertEqual(same_url, [historical])
        self.assertTrue(all(item in archive["articles"] for item in existing
                            if refresh.canonical(item["url"]) != refresh.canonical(first["url"])))
        after = deepcopy(archive["articles"])
        refresh.merge_curated_articles(archive, PROFILE, REGISTRY, [], "2027-01-01T15:00:00+00:00")
        self.assertEqual(archive["articles"], after)

    def test_duplicate_title_alias_and_editorial_holds_are_respected(self):
        first, second, third, fourth, fifth, sixth, seventh, eighth, *_ = CANDIDATES
        existing_title = {**first, "url":"https://example.com/different-original"}
        existing_alias = {**second, "title":"Earlier coverage",
                          "url":"https://example.com/earlier-coverage",
                          "alternateUrls":[second["url"]]}
        sensitive = {**fourth, "title":"Contractor pleads guilty in alleged wage theft",
                     "kind":"Industry news"}
        untrusted = {**sixth, "url":"https://example.com/untrusted"}
        data = {"articles":[existing_title, existing_alias],
                "editorialBackfill":{"held":third},
                "sourceReviews":{"pending":[{"name":"Other review", "inspectUrl":fifth["url"], "scope":"existing"}]}}
        history = [{"id":"existing-decision", "name":seventh["source"], "decision":"decline", "reviewedAt":STAMP}]
        with TemporaryDirectory() as directory:
            seed = Path(directory) / "curated.json"
            seed.write_text(json.dumps([first, second, third, sensitive, fifth, untrusted, seventh, eighth]))
            with patch.object(refresh, "CURATED_ARTICLES", seed):
                refresh.merge_curated_articles(data, PROFILE, REGISTRY, history, STAMP)
        self.assertEqual({a["url"] for a in data["articles"]},
                         {existing_title["url"], existing_alias["url"], eighth["url"]})
        self.assertEqual(data["editorialBackfill"], {"held":third})
        self.assertTrue(any(req["inspectUrl"] == sensitive["url"] for req in data["incidentReviews"].values()))


if __name__ == "__main__":
    unittest.main()
