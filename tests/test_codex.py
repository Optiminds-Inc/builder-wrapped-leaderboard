"""Synthetic Codex JSONL only."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from leaderboard.codex import collect


def meta(session="alpha", **fields):
    return {"type": "session_meta", "payload": {"id": session, **fields}}


def usage(n):
    return {"input_tokens": n-3, "output_tokens": 3, "cached_input_tokens": 1,
            "reasoning_output_tokens": 2, "total_tokens": n}


def counter(at, cumulative, n):
    info = {"total_token_usage": {"total_tokens": cumulative}, "last_token_usage": usage(n)}
    return {"timestamp": at, "type": "event_msg", "payload": {"type": "token_count", "info": info}}


def raw(at, response, n):
    return {"timestamp": at, "type": "event_msg", "payload": {
        "type": "raw_response_completed", "response_id": response, "token_usage": usage(n)}}


A = "2026-01-01T01:00:00Z"
B = "2026-01-01T02:00:00Z"
C = "2026-01-02T00:00:00Z"
END = date(2026, 1, 2)


class CodexTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def file(self, *rows):
        path = self.root / f"private-{len(list(self.root.iterdir()))}.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return path

    def test_inclusive_utc_and_new_year_replay(self):
        path = self.file(meta(), counter("2026-01-01T00:23:00+01:00", 90, 90),
                         counter(A, 90, 90), counter(B, 100, 10), counter(C, 120, 20),
                         counter("2026-01-03T00:00:00Z", 155, 35))
        self.assertEqual(collect([path], 2026, END), (30, 2))

    def test_copies_repeated_notifications_and_reset(self):
        path = self.file(meta(), counter(A, 100, 10), counter(B, 100, 10), counter(C, 5, 5))
        copy = self.file(meta(), counter(A, 100, 10))
        self.assertEqual(collect([copy, path, path], 2026, END), (15, 2))

    def test_raw_completions_supersede_counters_and_dedupe_across_forks(self):
        path = self.file(meta(), counter(A, 31, 31), raw(A, "r1", 31), raw(B, "r2", 31))
        fork = self.file(meta("beta"), raw(A, "r1", 31), raw(C, "r3", 8))
        self.assertEqual(collect([path, fork], 2026, END), (70, 3))

    def test_ignore_inherited_history_and_estimates(self):
        estimate = counter(B, 100, 20)
        estimate["payload"]["info"]["last_token_usage"] = {
            "input_tokens": 0, "output_tokens": 0, "total_tokens": 100}
        path = self.file(meta("beta", forked_from_id="alpha", timestamp=B),
                         counter(A, 50, 50), estimate, {"type": "response_item"},
                         {"type": "event_msg", "payload": {"type": "token_count", "info": None}})
        self.assertEqual(collect([path], 2026, END), (0, 0))

    def test_invalid_or_conflicting_usage_is_rejected_privately(self):
        for rows in ([counter(A, 9, 9)], [meta(), counter(A, 12, 16)],
                     [meta(), counter(A, True, 16)], [meta(), counter("secret", 16, 16)],
                     [meta(), counter(A, 100, 10), counter(B, 100, 11)],
                     [meta(), raw(A, "secret", 19), raw(B, "secret", 18)]):
            with self.assertRaises(ValueError) as caught:
                collect([self.file(*rows)], 2026, END)
            self.assertNotIn("private-", str(caught.exception))
            self.assertNotIn("secret", str(caught.exception))
