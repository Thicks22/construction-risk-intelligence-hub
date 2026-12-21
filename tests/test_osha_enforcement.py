import io
import json
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from urllib.error import HTTPError

import osha_enforcement as dol
import refresh

INSPECTION = dict(activity_nr=100001, estab_name="Fixture Only LLC", site_city="Example",
                  site_state="NY", naics_code="237110", open_date="2024-01-03")
CITATION = dict(activity_nr=100001, citation_id="01001", issuance_date="2024-01-06",
                standard="1926.651", viol_type="S", initial_penalty=105000, current_penalty=90000)
STAMP = "2024-01-10T15:00:00+00:00"


class Enforcement(unittest.TestCase):
    def setUp(self):
        self.data = {"articles": []}
        self.profile = json.loads(refresh.PROFILE.read_text())
        self.registry = json.loads(refresh.SOURCE_DIRECTORY.read_text())

    def run_check(self, responses, key="TEST-KEY-123", stamp=STAMP):
        def request(url, timeout):
            response = next(stream)
            if isinstance(response, int):
                raise HTTPError(url, response, url, {}, None)
            return io.BytesIO(json.dumps({"data": response}).encode())

        def enrich(item):
            item["relevance"] = refresh.operational_relevance(item, self.profile, 10)

        stream = iter(responses)
        log = io.StringIO()
        with patch.dict(os.environ, DOL_API_KEY=key), patch.object(dol, "build_opener") as opener, \
                patch.object(dol.time, "sleep"), redirect_stdout(log):
            opener.return_value.open.side_effect = request
            dol.run(self.data, self.registry, self.profile, refresh.record, stamp, enrich)
            self.calls = opener.return_value.open.call_count
        for marker in ("TEST-KEY-123", "X-API-KEY", "/json?"):
            self.assertNotIn(marker, log.getvalue() + json.dumps(self.data))
        return self.data["priorityChecks"][dol.NAME]

    def test_penalty_change(self):
        def feed(row):
            return [[INSPECTION], [], [row], []]
        self.assertEqual(self.run_check(feed(CITATION))["added"], 1)
        old = self.data["articles"][0]
        self.assertEqual(old["initialPenalty"], "105000.00")
        self.assertTrue(dol.eligible_for_alert_4c(old))
        low = dict(old, relevance={"rating":"Relevant"}, initialPenalty="99999.99")
        self.assertFalse(dol.eligible_for_alert_4c(low))
        self.assertTrue(dol.eligible_for_alert_4c(dict(low, initialPenalty="100000")))
        self.assertEqual(old["url"], dol.DETAIL + "100001")
        self.assertEqual(self.run_check(feed(CITATION))["outcome"], "no-updates")
        stamp = "2024-01-11T15:00:00+00:00"
        self.assertEqual(self.run_check(feed(dict(CITATION, current_penalty=0)), stamp=stamp)["updated"], 1)
        self.assertEqual(len(self.data["articles"]), 1)
        self.assertEqual(self.data["articles"][0]["currentPenalty"], "0.00")
        self.assertEqual(self.data["articles"][0]["updatedAt"], stamp)

    def test_no_citation(self):
        self.assertTrue(self.run_check([[INSPECTION], [], []])["ok"])
        self.assertEqual(self.data["articles"], [])

    def test_hold_person(self):
        held = self.run_check([[dict(INSPECTION, estab_name="Example Person")], [], [CITATION], []])
        self.assertEqual(held["reviewIds"], ["100001"])
        self.assertNotIn("Example Person", json.dumps(self.data))

    def test_rate_limit(self):
        self.assertTrue(self.run_check([429, []])["ok"])
        self.assertEqual(self.calls, 2)
        self.assertFalse(self.run_check([429] * 3)["ok"])
        self.assertEqual(self.calls, 3)

    def test_error_url_and_cached_records(self):
        self.run_check([[INSPECTION], [], [CITATION], []])
        for code in (401, 403):
            check = self.run_check([code], stamp="2024-01-11T15:00:00+00:00")
            self.assertFalse(check["ok"])
            self.assertIn(str(code), check["error"])
            self.assertEqual(check["lastSuccess"], STAMP)
            self.assertEqual(len(self.data["articles"]), 1)

    def test_missing(self):
        self.assertEqual(self.run_check([], key="")["outcome"], "not configured")
        self.assertEqual(self.calls, 0)

    def test_distinct_ids_and_pages(self):
        second = dict(INSPECTION, activity_nr=100002)
        self.run_check([[INSPECTION], [second], [], [CITATION, dict(CITATION, activity_nr=100002)], []])
        self.assertEqual(len({refresh.canonical(a["url"]) for a in self.data["articles"]}), 2)

    def test_closed_case_and_incomplete_batch(self):
        self.run_check([[INSPECTION], [], [CITATION], []])
        stamp = "2024-02-01T15:00:00+00:00"
        closed = dict(INSPECTION, close_case_date="2024-01-25")
        self.run_check([[closed], [], [CITATION], 403], stamp=stamp)
        self.assertIn("may be contested", self.data["articles"][0]["inspectionStatus"])
        check = self.run_check([[closed], [], [CITATION], []], stamp=stamp)
        self.assertEqual(check["updated"], 1)
        self.assertEqual(self.data["articles"][0]["inspectionStatus"], "Case closed 2024-01-25")

    def test_exclude_outside_profile_and_nonconstruction(self):
        rows = [dict(INSPECTION, site_state="CA"), dict(INSPECTION, naics_code="111100")]
        self.assertTrue(self.run_check([rows, []])["ok"])
        self.assertEqual(self.calls, 2)
        self.assertFalse(self.data["articles"])
