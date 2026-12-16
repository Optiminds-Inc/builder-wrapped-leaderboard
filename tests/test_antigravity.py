"""Antigravity IDE and CLI transcripts, built from synthetic rows only."""

from datetime import date
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from leaderboard import antigravity


DAY = date(2025, 1, 1)
STEP = {"type": "PLANNER_RESPONSE", "step_index": 0, "created_at": "2025-01-01T12:00:00Z",
        "input_tokens": 10, "output_tokens": 2, "cache_read_tokens": 8, "model": "gemini-test"}


class AntigravityTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.ide = self.home / ".gemini/antigravity/brain"
        self.cli = self.home / ".gemini/antigravity-cli/brain"
        self.events = []

    def write(self, root, *rows, session="one", name="transcript.jsonl"):
        path = root / session / ".system_generated/logs" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        return path

    def collect(self, *paths):
        return antigravity.collect(list(paths), DAY.year, DAY,
                                   on_event=lambda *args: self.events.append(args))

    def test_discover_ignores_chunks_and_unrelated_logs(self):
        self.write(self.ide, STEP, name="transcript_chunk.jsonl")
        self.write(self.cli, STEP, name="other.jsonl")
        with patch.object(Path, "home", return_value=self.home):
            self.assertEqual(antigravity.discover(), [])
            self.write(self.ide, STEP, name="transcript_full.jsonl")
            self.write(self.cli, STEP)
            self.assertCountEqual(antigravity.discover(), [self.ide, self.cli])

    def test_prefer_full_even_when_both_selected_and_fall_back_per_session(self):
        mirror = self.write(self.ide, dict(STEP, input_tokens=9000))
        full = self.write(self.ide, STEP, name="transcript_full.jsonl")
        # A different session can have the same timestamp and index.
        self.write(self.ide, STEP, session="two")
        for paths in ((mirror, full, self.ide), (self.ide, full, mirror)):
            self.events.clear()
            self.assertEqual(self.collect(*paths), (40, 2))
            self.assertEqual(self.events, [(DAY, 20, "gemini-test")] * 2)

    def test_utc_cutoff_and_rewind_reuses_index(self):
        checkpoint = {"type": "CHECKPOINT", "step_index": 0,
                      "created_at": "2025-01-02T01:59:59+02:00", "input_tokens": 2, "output_tokens": 3}
        self.write(self.cli,
                   dict(STEP, created_at="2024-12-31T19:00:00-05:00"),
                   dict(STEP, created_at="2025-01-01T00:00:00Z"),
                   dict(STEP, created_at="2025-01-01T00:59:59+01:00"),
                   dict(STEP, created_at="2025-01-01T23:00:00-01:00"),
                   checkpoint, checkpoint, dict(STEP, type="USER_INPUT"),
                   dict(STEP, type="SESSION_TOTAL"), {"type": "CHECKPOINT"},
                   dict(STEP, input_tokens=0, output_tokens=0, cache_read_tokens=0))
        self.assertEqual(self.collect(self.cli), (25, 2))
        self.assertCountEqual(self.events, [(DAY, 20, "gemini-test"), (DAY, 5, None)])

    def test_same_session_copy_across_ide_and_cli_counts_once(self):
        self.write(self.ide, STEP)
        self.write(self.cli, STEP, name="transcript_full.jsonl")
        self.assertEqual(self.collect(self.ide, self.cli), (20, 1))
        self.assertEqual(self.events, [(DAY, 20, "gemini-test")])

    def test_relative_standalone_file(self):
        path = self.write(self.ide, STEP)
        # Pass a relative filename as a CLI caller in the transcript directory would.
        previous = Path.cwd()
        try:
            os.chdir(path.parent)
            self.assertEqual(self.collect(Path(path.name)), (20, 1))
        finally:
            os.chdir(previous)

    def test_ambiguous_or_malformed_rows_fail_without_emitting_partial_counts(self):
        for change in ({"output_tokens": 3}, {"model": "another-model"}, {"input_tokens": True},
                       {"output_tokens": -1}, {"cache_read_tokens": 0.1}, {"step_index": False},
                       {"created_at": "2025-01-01T08:30:00"}, {"input_tokens": 2**53}):
            with self.subTest(change=change):
                self.write(self.ide, STEP, dict(STEP, content="private prompt", **change))
                with self.assertRaises(ValueError) as error:
                    self.collect(self.ide)
                self.assertNotIn("private prompt", str(error.exception))
                self.assertNotIn(str(self.home), str(error.exception))
                self.assertEqual(self.events, [])
