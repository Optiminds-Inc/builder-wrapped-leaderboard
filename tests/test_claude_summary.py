import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from leaderboard.claude_summary import partial_usage


def snapshot():
    return {
        "version": 2,
        "firstSessionDate": "2024-02-28T05:00:00.011Z",
        "lastComputedDate": "2024-03-03",
        "dailyModelTokens": [
            {"date": "2024-02-29", "tokensByModel": {"private-A": 40}},
            {"date": "2024-03-01", "tokensByModel": {"private-A": 2, "private-B": 8}},
            {"date": "2024-03-02", "tokensByModel": {"private-B": 0}},
        ],
        "modelUsage": {
            "private-A": {"inputTokens": 12, "outputTokens": 30, "cacheReadInputTokens": 60,
                          "cacheCreationInputTokens": 7},
            "private-B": {"inputTokens": 3, "outputTokens": 5, "cacheReadInputTokens": 1,
                          "cacheCreationInputTokens": 20},
        },
    }


class ClaudeSummaryTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.path = self.root / "stats-cache.json"

    def scan(self, stats, through="2024-12-31", measured=None):
        self.path.write_text(json.dumps(stats), encoding="utf8")
        return partial_usage(self.root, 2024, through, measured or set())

    def test_daily_reference_counts_and_separate_period_without_model_names(self):
        dates, cache = self.scan(snapshot())
        self.assertEqual(dates, {"2024-02-29": 40, "2024-03-01": 10})
        self.assertEqual(cache, {"start": "2024-02-28", "end": "2024-03-03",
                                 "cacheRead": 61, "cacheWrite": 27})
        measured = {"2024-02-29"}
        self.assertEqual(self.scan(snapshot(), measured=measured), ({"2024-03-01": 10}, cache))
        self.assertEqual(measured, {"2024-02-29"})

    def test_model_counts_match_selected_daily_values_only(self):
        self.path.write_text(json.dumps(snapshot()), encoding="utf8")
        for through, measured, expected in [
            ("2024-02-29", set(), {"2024-02-29": {"private-A": 40}}),
            ("2024-03-03", {"2024-02-29"}, {"2024-03-01": {"private-A": 2, "private-B": 8}}),
            ("2024-03-03", {"2024-02-29", "2024-03-01"}, {}),
        ]:
            models = {}
            result = partial_usage(self.root, 2024, through, measured, models=models)
            self.assertEqual(result, partial_usage(self.root, 2024, through, measured))
            self.assertEqual(models, expected)
            self.assertEqual({d: sum(row.values()) for d, row in models.items()}, result[0])
            self.assertNotIn("private-", json.dumps(result))

    def test_invalid_snapshot_never_returns_partial_model_metadata(self):
        data = snapshot()
        data["modelUsage"]["private-B"]["outputTokens"] += 1
        self.path.write_text(json.dumps(data), encoding="utf8")
        models = {}
        result = partial_usage(self.root, 2024, "2024-02-29", set(), models=models)
        self.assertEqual(result, ({}, {}))
        self.assertEqual(models, {})

    def test_validate_before_clipping_and_do_not_prorate_cache(self):
        self.assertEqual(self.scan(snapshot(), "2024-02-29"), ({"2024-02-29": 40}, {}))
        s = snapshot()
        s["modelUsage"]["private-B"]["inputTokens"] += 1
        self.assertEqual(self.scan(s, "2024-02-29"), ({}, {}))
        s = snapshot()
        s["firstSessionDate"] = "2023-12-28T00:00:00Z"
        s["dailyModelTokens"][0]["date"] = "2023-12-29"
        self.assertEqual(self.scan(s), ({"2024-03-01": 10}, {}))

    def test_per_model_mismatch_even_if_total_matches(self):
        s = snapshot()
        amounts = s["dailyModelTokens"][1]["tokensByModel"]
        amounts["private-A"], amounts["private-B"] = 8, 2
        self.assertEqual(self.scan(s), ({}, {}))

    def test_unknown_schema_duplicate_dates_and_unsafe_numbers(self):
        for change in [
            {"version": 1}, {"version": 2.0}, {"modelUsage": None}, {"dailyModelTokens": []},
        ]:
            self.assertEqual(self.scan(dict(snapshot(), **change)), ({}, {}))
        for day in ["2024-02-29", "2024-02-30", "20240302", None]:
            s = snapshot()
            s["dailyModelTokens"][2]["date"] = day
            self.assertEqual(self.scan(s), ({}, {}))
        for n in [-1, True, 3.5, "4", 2**53]:
            s = snapshot()
            s["dailyModelTokens"][0]["tokensByModel"]["private-A"] = n
            self.assertEqual(self.scan(s), ({}, {}))

    def test_cache_requires_own_coverage_and_nonnegative_counters(self):
        for change in [
            {"firstSessionDate": None}, {"firstSessionDate": "2024-03-01T10:00:00Z"},
            {"lastComputedDate": "2024-02-29"}, {"lastComputedDate": "2024-02-32"},
        ]:
            days, window = self.scan(dict(snapshot(), **change))
            self.assertEqual((sum(days.values()), window), (50, {}))
        for n in [None, True, -1, 2**53]:
            s = snapshot()
            s["modelUsage"]["private-A"]["cacheCreationInputTokens"] = n
            days, window = self.scan(s)
            self.assertEqual((sum(days.values()), window), (50, {}))

    def test_unreadable_or_ambiguous_input_fails_closed(self):
        def run(root):
            return partial_usage(root, 2024, "2024-12-31", set())

        self.assertEqual(run(self.root), ({}, {}))
        for bad in (b"garbage", b"\xff", b'{"version":1,' + json.dumps(snapshot()).encode()[1:]):
            self.path.write_bytes(bad)
            self.assertEqual(run(self.root), ({}, {}))
        target = self.root / "other"
        target.mkdir()
        other = target / self.path.name
        other.write_text(json.dumps(snapshot()), encoding="utf8")
        self.path.unlink()
        self.path.symlink_to(other)
        self.assertEqual(run(self.root), ({}, {}))
        alias = self.root / "alias"
        alias.symlink_to(target, target_is_directory=True)
        self.assertEqual(run(alias), ({}, {}))
