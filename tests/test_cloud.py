"""Synthetic provider responses only. Never call an installed Codex CLI in tests."""
from contextlib import redirect_stdout
from datetime import date
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from leaderboard import __main__ as cli, cloud, shared


END = date(2025, 2, 28)


class CloudTest(unittest.TestCase):
    def test_protocol_only_requests_daily_usage(self):
        replies = [
            {"id": 1, "result": {}},
            {"method": "unrelated", "id": 2, "params": {"private": True}},
            {"id": 2, "result": {"summary": {"lifetimeTokens": 999}, "dailyUsageBuckets": [
                {"startDate": "2024-12-31", "tokens": 43},
                {"startDate": "2025-02-28", "tokens": 88},
                {"startDate": "2025-02-28", "tokens": 88},
                {"startDate": "2025-03-01", "tokens": 23},
            ]}},
        ]
        with patch("leaderboard.cloud.subprocess.Popen") as launch:
            proc = launch.return_value.__enter__.return_value
            proc.stdout = StringIO("".join(json.dumps(item)+"\n" for item in replies))
            self.assertEqual(cloud.codex_account(2025, END), {"2025-02-28": 88})
            self.assertEqual(launch.call_args.args[0], ["codex", "app-server", "--listen", "stdio://"])
            calls = [json.loads(call.args[0]) for call in proc.stdin.write.call_args_list]
            self.assertEqual([call["method"] for call in calls], ["initialize", "initialized", "account/usage/read"])
            self.assertEqual(calls[-1]["params"], {})

    def test_bad_responses_fail_closed(self):
        good = {"startDate": "2025-02-28", "tokens": 1}
        for rows in [None, {}, [None], [{}], [dict(good, startDate="2025-02-29")],
                     [good, dict(good, tokens=8)], [dict(good, tokens=True)],
                     [dict(good, tokens=-1)], [dict(good, tokens=2**53)]]:
            with self.subTest(rows=rows), patch("leaderboard.cloud._request",
                                                return_value={"dailyUsageBuckets": rows}):
                with self.assertRaises(cloud.UsageUnavailable):
                    cloud.codex_account(2025, END)
        with patch("leaderboard.cloud._request", side_effect=OSError("DO_NOT_PRINT")):
            with self.assertRaises(cloud.UsageUnavailable) as error:
                cloud.codex_account(2025, END)
            self.assertNotIn("DO_NOT_PRINT", str(error.exception))

    def _run(self, base, name, *extra):
        csv = base / "cursor.csv"
        csv.write_text("Date,Model,Total Tokens\n2025-01-01T03:00:00Z,example,55\n")
        card, report = base / (name + ".html"), base / (name + ".json")
        args = ["leaderboard", "--scan", "--auto", "--year", "2025", "--cursor", str(csv),
                "--card", str(card), "--out", str(report), *extra]
        with patch.object(sys, "argv", args), patch.object(cli, "HOME", base), \
                patch("leaderboard.personal.discover", return_value={}), redirect_stdout(StringIO()):
            cli.main()
        parser = shared._Card()
        parser.feed(card.read_text())
        return json.loads(parser.summary), json.loads(report.read_text()), card

    def test_only_cloud_evidence_has_no_score_or_shareable_details(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            card, score = home / "private.html", home / "private.json"
            args = ["leaderboard", "--scan", "--auto", "--year", "2025", "--codex-cloud",
                    "--card", str(card), "--out", str(score)]
            with patch.object(sys, "argv", args), patch.object(cli, "HOME", home), \
                    patch("leaderboard.personal.discover", return_value={}), redirect_stdout(StringIO()), \
                    patch("leaderboard.cloud.codex_account", return_value={"2025-01-03": 98765}):
                cli.main()
            self.assertFalse(score.exists())
            self.assertFalse((home / "profile.key").exists())
            self.assertIn('"referenceOnly":true', card.read_text())
            with self.assertRaises(ValueError):
                shared.read_card(card, {"year": 2025, "through": "2025-12-31", "tokens": 98765})

    def test_same_tool_export_cannot_stack_with_a_native_source(self):
        with TemporaryDirectory() as tmp, patch("sys.stderr", StringIO()), self.assertRaises(SystemExit):
            self._run(Path(tmp), "collision", "--usage", "cursor=example.jsonl")

    def test_cloud_and_local_codex_on_same_date_never_stack(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            native = root / "codex.jsonl"
            native.write_text(json.dumps({"type": "session_meta", "payload": {"id": "local"}}) + "\n" +
                              json.dumps({"timestamp": "2025-01-18T04:00:00Z", "type": "event_msg",
                                          "payload": {"type": "token_count", "info": {
                                              "total_token_usage": {"total_tokens": 15},
                                              "last_token_usage": {"input_tokens": 10,
                                                                   "output_tokens": 5}}}}) + "\n")
            with patch("leaderboard.cloud.codex_account", return_value={"2025-01-18": 80, "2025-01-20": 99}):
                data, score, card = self._run(root, "overlap", "--codex", str(native), "--codex-cloud")
            self.assertEqual(data["recovery"]["codexLocal"], {"2025-01-18": 15})
            self.assertEqual(score["tokens"], 70)
            self.assertEqual(shared.read_card(card, score)["days"], {"2025-01-01": 55, "2025-01-18": 15})

    def test_comparison_is_opt_in_and_never_shared(self):
        def activity(year, through, *, cursor_partial):
            cursor_partial.update({"2025-01-01": 55, "2025-01-02": 77})
            return set(cursor_partial)

        with TemporaryDirectory() as directory, \
                patch("leaderboard.cloud.codex_account", return_value={"2025-01-03": 98765}) as read, \
                patch("leaderboard.activity.collect_activity", side_effect=activity), \
                patch("leaderboard.claude_summary.partial_usage", return_value=({"2025-01-01": 86}, {})):
            root = Path(directory)
            base, first, _ = self._run(root, "base")
            self.assertNotIn("recovery", base)
            read.assert_not_called()
            local, report, card = self._run(root, "local", "--include-activity")
            read.assert_not_called()
            self.assertEqual(local["recovery"]["partial"],
                             {"Cursor": {"2025-01-02": 77}, "Claude Code": {"2025-01-01": 86}})
            data, score, other = self._run(root, "cloud", "--include-activity", "--codex-cloud")
            read.assert_called_once()
            self.assertEqual(data["recovery"]["codexCloud"], {"2025-01-03": 98765})
            self.assertEqual(data["activeOnly"], ["2025-01-02"])
            self.assertEqual(score["tokens"], 55)
            self.assertEqual(score, first)
            details = shared.read_card(other, score)
            self.assertEqual(details, shared.read_card(card, report))
            self.assertEqual(set(details), {"tools", "models", "days", "activeOnly"})
            self.assertEqual(details["days"], {"2025-01-01": 55})
            read.side_effect = cloud.UsageUnavailable("Not signed in")
            offline, fallback, _ = self._run(root, "unavailable", "--codex-cloud")
            self.assertEqual(offline, base)
            self.assertEqual(fallback, first)
