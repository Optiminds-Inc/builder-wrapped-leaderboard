"""Only synthetic Claude Code records are used here."""

import json
import tempfile
import unittest
import warnings
from datetime import date
from pathlib import Path

from leaderboard.claude import collect


END = date(2026, 1, 2)


def event(mid="msg", rid="req", stamp="2026-01-02T12:00:00.000Z", **counts):
    usage = dict(input_tokens=10, output_tokens=3, cache_read_input_tokens=20,
                 cache_creation_input_tokens=5)
    usage.update(counts)
    return {"timestamp": stamp, "type": "assistant", "requestId": rid,
            "message": {"id": mid, "usage": usage}}


class ClaudeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def file(self, *records):
        path = self.root / f"private-{len(list(self.root.iterdir()))}.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in records))
        return path

    def test_cumulative_snapshots_and_copies_across_files(self):
        part = event(output_tokens=1)
        full = event(cache_creation={"ephemeral_1h_input_tokens": 2, "ephemeral_5m_input_tokens": 3})
        a = self.file(part, full, event("other", "second"))
        b = self.file(full, part, event(rid=None))
        for paths in ([a, b], [b, a, b]):
            self.assertEqual(collect(paths, 2026, END), (76, 2))

    def test_utc_boundaries_and_replays(self):
        a = self.file(event(stamp="2026-01-01T00:00:00+01:00"), event(),
                      event("a", "a", "2025-12-31T23:59:00-01:00"),
                      event("b", "b", "2026-01-03T00:59:59+01:00"),
                      event("c", "c", "2026-01-03T00:00:00Z"))
        self.assertEqual(collect([a], 2026, END), (76, 2))

    def test_optional_fields_and_unrelated_records(self):
        basic = event()
        basic["message"]["usage"] = {"input_tokens": 7, "output_tokens": 2}
        other = event("other", "other", cache_creation={"ephemeral_5m_input_tokens": 5})
        del other["message"]["usage"]["cache_creation_input_tokens"]
        a = self.file({"type": "user"}, {"type": "assistant", "message": {}},
                      {"type": "progress", "usage": {}}, basic, other,
                      event(input_tokens=0, output_tokens=0, cache_read_input_tokens=0,
                            cache_creation_input_tokens=0))
        self.assertEqual(collect([a], 2026, END), (47, 2))

    def test_explicit_zero_omits_verified_writes_and_warns_once(self):
        record = event("private-id", cache_creation_input_tokens=0, cache_creation={
            "ephemeral_5m_input_tokens": 3, "ephemeral_1h_input_tokens": 2})
        a, b = self.file(record, record), self.file(record)
        with warnings.catch_warnings(record=True) as alerts:
            warnings.simplefilter("always")
            self.assertEqual(collect([a, b], 2026, END), (33, 1))
        self.assertEqual(len(alerts), 1)
        self.assertIn("zero cache writes", str(alerts[0].message))
        self.assertNotIn("private", str(alerts[0].message))

    def test_zero_does_not_mask_invalid_subcounts_or_nonzero_mismatches(self):
        for total, parts in [(0, (-1, 3)), (0, (False, 4)), (False, (1, 2)),
                             (0, (2**53 - 1, 1)), (2, (0, 0)), (2, (1, 2))]:
            record = event(cache_creation_input_tokens=total, cache_creation={
                "ephemeral_5m_input_tokens": parts[0], "ephemeral_1h_input_tokens": parts[1]})
            with self.subTest(total=total, parts=parts), self.assertRaises(ValueError):
                collect([self.file(record)], 2026, END)

    def test_model_breakdown_uses_first_utc_day_and_largest_snapshot(self):
        first = event(stamp="2026-01-02T00:00:00+01:00", output_tokens=1)
        full = event()
        full["message"]["model"] = "claude-test"
        a = self.file(first, full, event("other"), event("future", stamp="2026-01-03T00:00:00Z"))
        b = self.file(full, first)
        for paths in ([a, b], [b, a]):
            events = []
            result = collect(paths, 2026, END, on_event=lambda *e: events.append(e))
            self.assertEqual(result, (76, 2))
            self.assertCountEqual(events, [(date(2026, 1, 1), 38, "claude-test"), (END, 38, None)])

    def test_invalid_total_never_publishes_partial_breakdown(self):
        path = self.file(event(), event("other", input_tokens=2**53 - 1))
        events = []
        with self.assertRaises(ValueError):
            collect([path], 2026, END, on_event=lambda *e: events.append(e))
        self.assertEqual(events, [])

    def test_ambiguity_and_invalid_input_never_echo_data(self):
        broken = self.file()
        broken.write_text("PRIVATE DATA")
        for path in [broken, self.file(event(mid=None)), self.file(event(input_tokens=True)),
                     self.file(event(cache_read_input_tokens=-1)), self.file(event(output_tokens=1.1)),
                     self.file(event(stamp="PRIVATE DATA")), self.file(event(stamp="2026-01-01")),
                     self.file(event(), event(rid="conflict")),
                     self.file(event(), event(input_tokens=12, output_tokens=1)),
                     self.file(event(cache_creation={"ephemeral_1h_input_tokens": 4}))]:
            with self.subTest(path=path.name), self.assertRaises(ValueError) as exc:
                collect([path], 2026, END)
            self.assertNotIn("private", str(exc.exception).lower())
