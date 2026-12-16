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

    def test_fork_header_survives_replayed_ancestors_and_baseline(self):
        child = meta("beta", forked_from_id="alpha", timestamp="2026-01-01T03:00:00+01:00")
        path = self.file(child, meta("ancestor"), counter(A, 25, 25),
                         meta("alpha"), raw(A, "inherited", 17), counter(A, 50, 25),
                         counter(B, 50, 25), counter("2026-01-01T03:01:00Z", 50, 25),
                         counter(C, 58, 8))
        path = path.rename(self.root / "rollout-2026-01-01T02-00-00-beta.jsonl")
        parent = self.file(meta("alpha"), counter(C, 58, 12))
        self.assertEqual(collect([path], 2026, END), (8, 1))
        self.assertEqual(collect([path, parent, path], 2026, END), (20, 2))

    def test_unrelated_export_does_not_pin_a_fork_or_inherit_its_baseline(self):
        path = self.file(meta("beta", parent_thread_id="alpha", timestamp=B),
                         counter(A, 50, 25), meta("other"), counter(A, 50, 25))
        path = path.rename(self.root / "rollout-2026-01-01T02-00-00-notbeta.jsonl")
        self.assertEqual(collect([path], 2026, END), (25, 1))

    def test_replay_does_not_hide_conflicts(self):
        child = meta("beta", history_base="base", timestamp=B)
        for rows in ([meta("")], [counter(A, 5, 10)],
                     [counter(B, 70, 10), counter(C, 70, 11)],
                     [raw(B, "r", 12), raw(C, "r", 13)]):
            path = self.file(child, meta("alpha"), *rows)
            path = path.rename(self.root / "rollout-2026-01-01T02-00-00-beta.jsonl")
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                collect([path], 2026, END)

    def test_model_breakdown_respects_raw_precedence_replays_and_utc(self):
        context = {"type": "turn_context", "timestamp": B, "payload": {"model": "codex-test"}}
        earlier = raw("2026-01-02T00:30:00+01:00", "r1", 19)
        earlier["payload"]["model"] = "explicit"
        path = self.file(meta("beta", forked_from_id="alpha", timestamp=B),
                         meta("alpha"), counter(A, 50, 25), context,
                         counter(B, 50, 25), counter(B, 70, 20), earlier, counter(C, 78, 8))
        path = path.rename(self.root / "rollout-2026-01-01T02-00-00-beta.jsonl")
        copy = self.file(meta("gamma", model_provider="example"), raw(C, "r1", 19), raw(C, "r2", 7))
        events = []
        result = collect([copy, path, path], 2026, END, on_event=lambda *e: events.append(e))
        self.assertEqual(result, (34, 3))
        self.assertCountEqual(events, [(date(2026, 1, 1), 19, "explicit"),
                                       (END, 8, "codex-test"), (END, 7, None)])

    def test_conflict_never_publishes_partial_breakdown(self):
        path = self.file(meta(), raw(A, "r", 12), counter(B, 70, 10), counter(C, 70, 11))
        events = []
        with self.assertRaises(ValueError):
            collect([path], 2026, END, on_event=lambda *e: events.append(e))
        self.assertEqual(events, [])

    def test_ancestor_context_does_not_supply_child_model(self):
        path = self.file(meta("beta", parent_thread_id="alpha", timestamp=B),
                         {"type": "turn_context", "timestamp": A, "payload": {"model": "parent"}},
                         counter(B, 25, 25))
        events = []
        collect([path], 2026, END, on_event=lambda *e: events.append(e))
        self.assertEqual(events, [(date(2026, 1, 1), 25, None)])

    def test_invalid_or_conflicting_usage_is_rejected_privately(self):
        for rows in ([counter(A, 9, 9)], [meta(), counter(A, 12, 16)],
                     [meta(), counter(A, True, 16)], [meta(), counter("secret", 16, 16)],
                     [meta(), counter(A, 100, 10), counter(B, 100, 11)],
                     [meta(), raw(A, "secret", 19), raw(B, "secret", 18)]):
            with self.assertRaises(ValueError) as caught:
                collect([self.file(*rows)], 2026, END)
            self.assertNotIn("private-", str(caught.exception))
            self.assertNotIn("secret", str(caught.exception))
