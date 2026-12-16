"""Only local, synthetic Codex sessions. No real user records or remote calls."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

from leaderboard.__main__ import main
from leaderboard.codex import collect
from leaderboard.personal import discover

try:
    from compression.zstd import compress
except ImportError:
    try:
        import zstandard
        compress = zstandard.ZstdCompressor().compress
    except ImportError:
        compress = None


END = date(2025, 1, 2)
START = "2025-01-01T00:00:00Z"
LATER = "2025-01-02T00:00:00Z"
META = {"type": "session_meta", "payload": {"id": "parent", "model": "测试"}}


def raw(stamp, response, count):
    return {"timestamp": stamp, "type": "event_msg", "payload": {
        "type": "raw_response_completed", "response_id": response,
        "token_usage": {"input_tokens": count, "output_tokens": 0}}}


def jsonl(*rows):
    return "\n".join(json.dumps(row, ensure_ascii=False) for row in rows).encode()


class CompressedCodexTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "private.jsonl.zst"

    def test_missing_decoder_fails_clearly_without_disclosing_path(self):
        self.path.write_bytes(b"placeholder")
        with patch.dict(sys.modules, {"compression": None, "compression.zstd": None, "zstandard": None}):
            with self.assertRaisesRegex(ValueError, "zstandard package") as error:
                collect([self.path], 2025, END)
        self.assertNotIn(self.path.name, str(error.exception))

    @unittest.skipUnless(compress, "No zstd decoder installed")
    def test_auto_and_explicit_scan_merge_compressed_and_plain_without_double_counting(self):
        sessions = self.root / "sessions"
        archive = self.root / "archived_sessions"
        claude = self.root / ".claude" / "projects"
        for folder in (sessions, archive, claude):
            folder.mkdir(parents=True)
        first = raw(START, "a", 5)
        (sessions / "first.jsonl").write_bytes(jsonl(META, first))
        packed = archive / "archived.jsonl.zst"
        packed.write_bytes(compress(jsonl(META, first, raw(LATER, "b", 7))))
        (claude / "ignored.jsonl.zst").write_bytes(b"ignored")
        env = {key: str(self.root) for key in ("HOME", "USERPROFILE", "CODEX_HOME")}
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(discover(), {"codex": [sessions, archive]})
            for args in ([], ["--codex", str(sessions), "--codex", str(packed)],
                         ["--codex", str(sessions), "--codex", str(archive)]):
                out = io.StringIO()
                with patch.object(sys, "argv", ["leaderboard", "--scan", "--year", "2025", *args]), redirect_stdout(out):
                    main()
                self.assertIn("Codex: 12 tokens in 2 events", out.getvalue())

    @unittest.skipUnless(compress, "No zstd decoder installed")
    def test_fork_owns_compressed_rollout_through_replayed_headers(self):
        path = self.root / "rollout-2025-01-02T00-00-00-child.jsonl.zst"
        child = {"type": "session_meta", "payload": {
            "id": "child", "forked_from_id": "parent", "timestamp": LATER}}
        path.write_bytes(compress(jsonl(child, META, raw(START, "old", 91), raw(LATER, "new", 3))))
        self.assertEqual(collect([path], 2025, END), (3, 1))

    @unittest.skipUnless(compress, "No zstd decoder installed")
    def test_multiframe_split_utf8_and_unterminated_last_line(self):
        data = jsonl(META, {"type": "ignored", "payload": os.urandom(12000).hex()}, raw(LATER, "b", 4))
        split = data.index("测".encode()) + 1
        self.path.write_bytes(compress(data[:split]) + compress(data[split:]))
        events = []
        self.assertEqual(collect([self.path], 2025, END, on_event=lambda *e: events.append(e)), (4, 1))
        self.assertEqual(events, [(END, 4, "测试")])

    @unittest.skipUnless(compress, "No zstd decoder installed")
    def test_bad_or_truncated_frames_never_return_partial_totals(self):
        frame = compress(jsonl(META, raw(LATER, "b", 4)) + b"\n")
        for data in (b"", b"junk", frame[:-1], frame + frame[:-1], frame + b"junk"):
            self.path.write_bytes(data)
            events = []
            with self.assertRaisesRegex(ValueError, "Corrupt or truncated"):
                collect([self.path], 2025, END, on_event=lambda *e: events.append(e))
            self.assertEqual(events, [])
