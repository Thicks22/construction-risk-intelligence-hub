"""Regression fixtures use fictional geography, route and date values."""
import hashlib
import subprocess
import unittest
from unittest.mock import patch

import camera_schedule as schedule


PDF = b"%PDF-1.4 synthetic fixture"
URL = "https://www.ny.gov/example/nysdot-deployment.pdf"
HEADER = "Start Date      End Date  County Road      Location"
LEGACY = "   1/2/2030   1/6/2030 Test County  NY_999  Fictional work area"
COMPACT = "   1/2/2030   1/6/2030 Test County NY_999   Fictional work area"
CHECKED = "2030-01-02T10:00:00+00:00"


def parsed(text):
    result = subprocess.CompletedProcess([], 0, stdout=text.encode(), stderr=b"")
    with patch.object(schedule.subprocess, "run", return_value=result):
        return schedule.parse_schedule(PDF, URL)


class ScheduleValidation(unittest.TestCase):
    def test_compact_and_legacy_forms_match(self):
        old = parsed(LEGACY)
        new = parsed(HEADER + "\n" + COMPACT + "\n" + COMPACT)
        self.assertEqual(new, old)
        rows, url, digest = new
        self.assertEqual(rows, [dict(start="2030-01-02", end="2030-01-06",
                                     county="Test County", route="NY 999",
                                     location="Fictional work area")])
        self.assertEqual(url, URL)
        self.assertEqual(digest, hashlib.sha256(PDF).hexdigest())

    def test_compact_without_header_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "dated schedule row"):
            parsed(COMPACT)

    def test_incomplete_or_unrecognized_row_fails_whole_posting(self):
        for bad in (
            COMPACT.replace("   Fictional work area", ""),
            COMPACT.replace("NY_999", "UNKNOWN_999"),
            COMPACT.replace("1/6/2030", "1/1/2030"),
            COMPACT.replace("1/6/2030", "5/1/2030"),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parsed(HEADER + "\n" + COMPACT + "\n" + bad)

    def test_unreadable_posting_keeps_previous_and_marks_unavailable(self):
        entries, url, digest = parsed(HEADER + "\n" + COMPACT)
        prior = schedule.make_snapshot({}, entries, url, [], CHECKED, digest)
        with patch.object(schedule, "parse_schedule", side_effect=ValueError("bad row")):
            result = schedule.refresh(None, prior, [], "2030-01-03T10:00:00+00:00",
                                      fixture=(PDF, URL))
        self.assertEqual(result["features"], prior["features"])
        self.assertEqual(result["schedule"]["lastSuccess"], CHECKED)
        self.assertEqual(result["schedule"]["status"], "unavailable")
        self.assertTrue(result["schedule"]["reviewNeeded"])

    def test_unchanged_validated_posting_preserves_change_timestamp(self):
        entries, url, digest = parsed(HEADER + "\n" + COMPACT)
        prior = schedule.make_snapshot({}, entries, url, [], CHECKED, digest)
        next_check = "2030-01-03T10:00:00+00:00"
        with patch.object(schedule, "parse_schedule", return_value=(entries, url, digest)):
            result = schedule.refresh(None, prior, [], next_check, fixture=(PDF, URL))
        self.assertEqual(result["schedule"]["lastChanged"], CHECKED)
        self.assertEqual(result["schedule"]["lastSuccess"], next_check)
        self.assertEqual(result["schedule"]["status"], "verified")
        self.assertIsNone(result["features"][0]["geometry"])
