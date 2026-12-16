"""Only synthetic CSV fixtures. Never inspect an actual Cursor account."""

import csv
import tempfile
import unittest
from datetime import date
from pathlib import Path

from leaderboard.cursor import collect


CUTOFF = date(2026, 6, 30)
HEADER = ["Date", "Kind", "Model", "Max Mode", "Input (w/ Cache Write)",
          "Input (w/o Cache Write)", "Cache Read", "Output Tokens", "Total Tokens", "Cost"]
ROW = ["2026-04-05T07:11:26.453Z", "Included", "auto", "No", 20, 5, 111, 4, 140, "Included"]
SHORT = ["Date", "Total Tokens"]


class CursorTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def export(self, name, *rows):
        path = self.root / name
        with path.open("w", encoding="utf-8-sig", newline="") as out:
            csv.writer(out).writerows(rows)
        return path

    def test_overlap_and_cache_included_exactly_once(self):
        old = self.export("old.csv", HEADER, ROW, ROW)
        header = ["Date", "Cloud Agent ID", "Automation ID", *HEADER[1:]]
        first = ["2026-04-05T08:11:26.453000+01:00", "", "", *ROW[1:-1], "0.01"]
        second = [ROW[0], "", "", "On-Demand", "different", *ROW[3:]]
        new = self.export("new.csv", header, first, second)
        self.assertEqual(collect([old, old, new], 2026, CUTOFF), (280, 2))

    def test_utc_inclusive_window_and_zero_usage(self):
        path = self.export("events.csv", SHORT,
                           ["2026-01-01T00:59:59+01:00", 10],
                           ["2025-12-31T16:00:00-08:00", 2],
                           ["2026-05-05T16:00:00Z", 0],
                           ["2026-07-01T00:59:59.999+01:00", 4],
                           ["2026-07-01T00:00:00Z", 20])
        self.assertEqual(collect([path], 2026, CUTOFF), (6, 2))
        self.assertEqual(collect([path], 2024, date(2024, 12, 31)), (0, 0))

    def test_conflicting_duplicate_and_inconsistent_parts(self):
        first = self.export("first.csv", SHORT, [ROW[0], 10])
        second = self.export("second.csv", SHORT, [ROW[0], 11])
        with self.assertRaises(ValueError):
            collect([first, second], 2026, CUTOFF)
        with self.assertRaises(ValueError):
            collect([first, self.export("full.csv", HEADER, ROW)], 2026, CUTOFF)
        for bad in (ROW[:-2] + [141, "-"], ROW[:4] + [-2, 27, 111, 4, 140, "-"]):
            with self.assertRaises(ValueError):
                collect([self.export("bad.csv", HEADER, bad)], 2026, CUTOFF)

    def test_reject_teams_bad_headers_invalid_numbers_and_naive_dates(self):
        for header, row in (
            (["User", *HEADER], ["secret@example.invalid", *ROW]),
            (["Team ID", *SHORT], ["secret", ROW[0], 1]),
            (["Date"], [ROW[0]]),
            ([*SHORT, "Total Tokens"], [ROW[0], 4, 4]),
            (SHORT, [ROW[0], 8, "secret"]),
            (SHORT, ["2026-01-01T01:00:00", 10]),
            (SHORT, ["secret", 1]),
            (SHORT, [ROW[0], 2**53]),
            *((SHORT, [ROW[0], n]) for n in ("", "-8", "1e4", "1.0", "secret")),
        ):
            with self.subTest(header=header, row=row):
                path = self.export("secret.csv", header, row)
                with self.assertRaises(ValueError) as error:
                    collect([path], 2026, CUTOFF)
                self.assertNotIn("secret", str(error.exception))

    def test_partial_counters_are_checked_and_file_errors_are_private(self):
        header = [*SHORT, "Output Tokens"]
        good = self.export("valid.csv", header, [ROW[0], 45, 3])
        self.assertEqual(collect([good], 2026, CUTOFF), (45, 1))
        for file in (self.root / "secret.csv", self.export("bad.csv", header, [ROW[0], 2, 3])):
            with self.assertRaises(ValueError) as error:
                collect([file], 2026, CUTOFF)
            self.assertNotIn(str(self.root), str(error.exception))
