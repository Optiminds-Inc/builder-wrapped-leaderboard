"""Offline personal cards built only from synthetic event data."""

from datetime import date
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from leaderboard.insights import Summary, model_label, render


FIRST = date(2025, 1, 1)
LAST = date(2025, 2, 28)


def card_data(html):
    match = re.search(r'<script\b[^>]*\bid="summary"[^>]*>(.*?)</script>', html, re.DOTALL)
    if not match:
        raise AssertionError("Missing embedded card summary")
    return json.loads(match.group(1))


class InsightsTests(unittest.TestCase):
    def test_model_labels_drop_deployments_and_unrecognized_names(self):
        for raw, expected in (
            ("team-x/claude-sonnet-4-5-20250929", "Claude Sonnet 4.5"),
            ("private-host/team-x/gpt-5.2-codex-preview", "GPT-5.2 Codex"),
            ("private-host/gemini-2.5-flash", "Gemini 2.5 Flash"),
            ("org/deepseek-r1-team-x", "DeepSeek R1"),
            ("kimi-code/kimi-for-coding", "Kimi"),
            ("my-deployment", "Unknown"), (None, "Unknown"), (123, "Unknown"),
        ):
            with self.subTest(raw=raw):
                self.assertEqual(model_label(raw), expected)
        for raw in ("gpt-12345678901234", "gemini-2.12345678901234"):
            with self.subTest(raw=raw):
                self.assertNotIn("12345678901234", model_label(raw))

    def test_totals_group_by_calendar_day_tool_and_normalized_model(self):
        summary = Summary()
        summary.add("Codex", LAST, 3, "private/gpt-5.2-codex-preview")
        summary.add("Codex", FIRST, 4, "gpt-5.2-codex")
        summary.add("Other", FIRST, 2, "unknown-internal-name")
        summary.add("Other", FIRST, 1, None)
        data = summary.export(2025, LAST, 10)
        self.assertEqual(list(data["days"].items()), [("2025-01-01", 7), ("2025-02-28", 3)])
        self.assertEqual(data["models"], [("GPT-5.2 Codex", 7), ("Unknown", 3)])
        self.assertEqual(data["tools"], [("Codex", 7), ("Other", 3)])
        self.assertEqual(data["through"], LAST.isoformat())
        self.assertEqual(data["tokens"], 10)
        self.assertEqual(data["name"], "")

    def test_empty_inconsistent_and_out_of_range_events_fail(self):
        with self.assertRaises(ValueError):
            Summary().export(2025, LAST, 0)
        for day, total in ((FIRST, 11), (date(2024, 12, 31), 10), (date(2025, 3, 1), 10)):
            with self.subTest(day=day, total=total):
                summary = Summary()
                summary.add("Codex", day, 10, None)
                with self.assertRaises(ValueError):
                    summary.export(2025, LAST, total)

    def test_standalone_render_escapes_script_delimiters_and_preserves_unicode(self):
        name = '山 "</script><script>alert(1)</script>\u2028'
        summary = Summary()
        summary.add("Tool</script><img src=x>", FIRST, 19, "private-name")
        html = render(summary.export(2025, LAST, 19, name))
        self.assertNotIn("</script><script>alert(1)", html)
        self.assertNotIn("<img src=x>", html)
        self.assertNotIn("private-name", html)
        self.assertNotIn("/*CARD_DATA*/", html)
        self.assertNotIn("/*CARD_JS*/", html)
        self.assertNotRegex(html, r"<script\b[^>]*\bsrc=")
        self.assertIn("default-src 'none'", html)
        self.assertIn("image/png", html)
        data = card_data(html)
        self.assertEqual(data["name"], name)
        self.assertEqual(data["tools"], [["Tool</script><img src=x>", 19]])

    def test_cli_card_and_report_are_separate_private_outputs(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            path = home / "SECRET_WORKSPACE.jsonl"
            card = home / "card.html"
            report = home / "report.json"
            event = {"id": "SECRET_MESSAGE_ID", "type": "gemini", "content": "SECRET_PROMPT",
                     "timestamp": "2025-03-01T00:30:00+01:00", "model": "SECRET_ENDPOINT/gemini-2.5-pro",
                     "tokens": {"total": 42}}
            path.write_text((json.dumps(event) + "\n") * 2, encoding="utf-8")
            cmd = [sys.executable, "-m", "leaderboard", "--scan", "--year", "2025",
                   "--through", LAST.isoformat(), "--gemini", str(path)]
            opts = dict(env=dict(os.environ, HOME=tmp, USERPROFILE=tmp), cwd=Path(__file__).resolve().parents[1],
                        capture_output=True, text=True, timeout=10)
            standalone = home / "standalone.html"
            subprocess.run(cmd + ["--card", str(standalone)], check=True, **opts)
            self.assertEqual(card_data(standalone.read_text(encoding="utf-8"))["name"], "")
            self.assertEqual(list(home.rglob("profile.key")), [])
            cmd.extend(["--card", str(card), "--card-name", "Local Alias"])
            result = subprocess.run(cmd + ["--out", str(report)], check=True, **opts)
            html = card.read_text(encoding="utf-8")
            score = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(card_data(html), {
                "name": "Local Alias", "year": 2025, "through": "2025-02-28",
                "tokens": 42, "days": {"2025-02-28": 42},
                "tools": [["Gemini CLI", 42]], "models": [["Gemini 2.5 Pro", 42]],
            })
            self.assertEqual(set(score), {"participant", "format", "year", "through", "tokens", "checksum"})
            self.assertEqual(score["tokens"], 42)
            self.assertNotIn(score["participant"], html)
            self.assertNotIn(score["checksum"], html)
            for sentinel in ("SECRET_", tmp):
                self.assertNotIn(sentinel, html + json.dumps(score) + result.stdout + result.stderr)
            if os.name == "posix":
                self.assertEqual(card.stat().st_mode & 0o077, 0)
            self.assertNotEqual(subprocess.run(cmd, **opts).returncode, 0)
            self.assertEqual(card.read_text(encoding="utf-8"), html)
