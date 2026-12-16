"""A small, fully synthetic three-tool scan. No user records or network needed."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class PersonalScanTest(unittest.TestCase):
    def test_merged_scan_dedupes_each_source_and_excludes_other_years(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            codex = home / "codex.jsonl"
            claude = home / "claude.jsonl"
            cursor = home / "cursor.csv"
            report = home / "personal.json"
            stamp = "2025-10-30T09:00:00Z"
            codex_rows = [
                {"type": "session_meta", "payload": {"id": "s1"}},
                {"timestamp": stamp, "type": "event_msg", "payload": {
                    "type": "token_count", "info": {
                        "total_token_usage": {"total_tokens": 9521},
                        "last_token_usage": {"input_tokens": 100, "output_tokens": 10,
                                             "cached_input_tokens": 80, "reasoning_output_tokens": 3,
                                             "total_tokens": 110}
                    }
                }}
            ]
            codex.write_text("".join(json.dumps(r) + "\n" for r in codex_rows))
            msg = {"type": "assistant", "timestamp": stamp, "message": {
                "id": "m1", "content": "DO_NOT_SHARE",
                "usage": {"input_tokens": 20, "output_tokens": 5, "cache_creation_input_tokens": 5,
                          "cache_read_input_tokens": 30}
            }}
            claude.write_text((json.dumps(msg) + "\n") * 2)
            cursor.write_text("Date,Model,Total Tokens\n"
                              f"{stamp},example,45\n{stamp},example,45\n"
                              "2025-01-01T00:15:00+01:00,example,9999\n"
                              "2025-10-31T00:00:01Z,example,5000\n")
            cmd = [sys.executable, "-m", "leaderboard", "--scan", "--year", "2025",
                   "--through", "2025-10-30", "--codex", str(codex), "--codex", str(codex),
                   "--claude", str(claude), "--cursor", str(cursor), "--out", str(report)]
            env = dict(os.environ, HOME=tmp, USERPROFILE=tmp)
            output = subprocess.check_output(cmd, env=env, text=True, timeout=10)
            self.assertIn("Total: 215 tokens", output)
            self.assertEqual(json.loads(report.read_text())["tokens"], 110 + 60 + 45)
            for value in ("DO_NOT_SHARE", tmp, "example", "claude", "codex", "cursor"):
                self.assertNotIn(value, report.read_text())
            self.assertNotIn("DO_NOT_SHARE", output)
            self.assertFalse(list(home.rglob("*.sqlite3")))


    def test_optional_history_lights_missing_days_without_changing_tokens(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            claude = home / ".claude"
            claude.mkdir()
            (claude / "stats-cache.json").write_text(json.dumps({"dailyActivity": [
                {"date": "2025-01-01", "sessionCount": 1},
                {"date": "2025-01-02", "sessionCount": 2}]}))
            csv = home / "usage.csv"
            csv.write_text("Date,Model,Total Tokens\n2025-01-02T09:00:00Z,example,50\n")
            env = dict(os.environ, HOME=tmp, USERPROFILE=tmp, CODEX_HOME=tmp, XDG_CONFIG_HOME=tmp,
                       XDG_DATA_HOME=tmp, APPDATA=tmp)
            cmd = [sys.executable, "-m", "leaderboard", "--scan", "--year", "2025",
                   "--cursor", str(csv), "--card", str(home / "report.html"), "--include-activity"]
            denied = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=10)
            self.assertIn("--scan --auto --card", denied.stderr)
            text = subprocess.check_output([*cmd, "--auto"], env=env, text=True, timeout=10)
            self.assertIn("2 active days", text)
            self.assertIn("Total: 50 tokens", text)
            self.assertIn('"activeOnly":["2025-01-01"]', (home / "report.html").read_text())
