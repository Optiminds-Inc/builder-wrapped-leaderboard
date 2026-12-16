"""Only synthetic Claude Code records are used here."""

import json
import tempfile
import unittest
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
