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

from leaderboard import __main__ as cli, cloud, personal, shared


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

    def _run(self, base, name, *extra, cursor=True):
        card, report = base / (name + ".html"), base / (name + ".json")
        args = ["leaderboard", "--scan", "--auto", "--year", "2025",
                "--card", str(card), "--out", str(report), *extra]
        if cursor:
            csv = base / "cursor.csv"
            csv.write_text("Date,Model,Total Tokens\n2025-01-01T03:00:00Z,gpt-4,55\n")
            args.extend(["--cursor", str(csv)])
        with patch.object(sys, "argv", args), patch.object(cli, "HOME", base), \
                patch("leaderboard.personal.discover", return_value={}), redirect_stdout(StringIO()):
            cli.main()
        parser = shared._Card()
        parser.feed(card.read_text())
        score = json.loads(report.read_text()) if report.exists() else None
        if score is not None:
            personal.validate(score, 2025)
        return json.loads(parser.summary), score, card

    def test_cloud_alone_can_create_a_ranked_card_without_sharing_raw_buckets(self):
        buckets = {"2025-01-03": 98765, "2025-01-04": 0}
        with TemporaryDirectory() as tmp, patch("leaderboard.cloud.codex_account", return_value=buckets):
            data, score, card = self._run(Path(tmp), "cloud", "--codex-cloud", cursor=False)
            self.assertEqual(score["tokens"], 98765)
            self.assertNotIn("referenceOnly", data)
            self.assertEqual(data["recovery"]["codexLocal"], {})
            self.assertEqual(data["recovery"]["codexCloud"], buckets)
            self.assertEqual(data["models"], [["Unknown", 98765]])
            self.assertEqual(shared.read_card(card, score), {
                "days": {"2025-01-03": 98765}, "tools": [["Codex", 98765]], "models": [["Other", 98765]],
            })

    def test_only_activity_and_unallocated_cache_do_not_create_a_score(self):
        cache = {"start": "2025-01-01", "end": "2025-01-31", "cacheRead": 88, "cacheWrite": 22}
        with TemporaryDirectory() as tmp, \
                patch("leaderboard.activity.collect_activity", return_value={"2025-01-09"}), \
                patch("leaderboard.claude_summary.partial_usage", return_value=({}, cache)):
            home = Path(tmp)
            data, score, card = self._run(home, "private", "--include-activity", cursor=False)
            self.assertIsNone(score)
            self.assertFalse((home / "profile.key").exists())
            self.assertTrue(data["referenceOnly"])
            self.assertEqual(data["recovery"]["claudeCache"], cache)
            with self.assertRaises(ValueError):
                shared.read_card(card, {"year": 2025, "through": "2025-12-31", "tokens": 110})

    def test_same_tool_export_cannot_stack_with_a_native_source(self):
        with TemporaryDirectory() as tmp, patch("sys.stderr", StringIO()), self.assertRaises(SystemExit):
            self._run(Path(tmp), "collision", "--usage", "cursor=example.jsonl")

    def test_imports_take_precedence_for_each_tool_on_the_same_utc_date(self):
        def activity(year, through, *, cursor_partial):
            cursor_partial.update({"2025-01-01": 700, "2025-01-02": 7})
            return set(cursor_partial)

        with TemporaryDirectory() as tmp, \
                patch("leaderboard.cloud.codex_account", return_value={"2025-01-01": 500, "2025-01-02": 5}), \
                patch("leaderboard.activity.collect_activity", side_effect=activity), \
                patch("leaderboard.claude_summary.partial_usage",
                      return_value=({"2025-01-01": 600, "2025-01-02": 6}, {})):
            root = Path(tmp)
            args = []
            for label, tokens in (("codex", 50), ("Claude CODE", 60), ("CURSOR", 70)):
                source = root / (label + ".csv")
                source.write_text(f"timestamp,total_tokens\n2025-01-02T04:00:00+08:00,{tokens}\n")
                args.extend(["--usage", f"{label}={source}"])
            data, score, card = self._run(root, "imports", "--include-activity", "--codex-cloud",
                                          *args, cursor=False)
            self.assertEqual(score["tokens"], 198)
            self.assertEqual(data["recovery"]["codexLocal"], {"2025-01-01": 50})
            self.assertEqual(data["recovery"]["partial"],
                             {"Claude Code": {"2025-01-02": 6}, "Cursor": {"2025-01-02": 7}})
            details = shared.read_card(card, score)
            self.assertEqual(details["days"], {"2025-01-01": 180, "2025-01-02": 18})
            self.assertEqual(dict(details["tools"]), {"Codex": 55, "Claude Code": 66, "Cursor": 77})

    def test_claude_snapshot_recovers_normalized_models_only_on_missing_dates(self):
        with TemporaryDirectory() as tmp, patch("leaderboard.activity.collect_activity", return_value=set()):
            root = Path(tmp)
            native = root / "claude.jsonl"
            native.write_text(json.dumps({
                "type": "assistant", "timestamp": "2025-01-01T01:00:00Z",
                "message": {"id": "one", "model": "claude-haiku-4",
                            "usage": {"input_tokens": 10, "output_tokens": 5}},
            }))
            stats = root / ".claude" / "stats-cache.json"
            stats.parent.mkdir()
            stats.write_text(json.dumps({
                "version": 2, "firstSessionDate": "2025-01-01", "lastComputedDate": "2025-02-02",
                "dailyModelTokens": [
                    {"date": "2025-01-01", "tokensByModel": {"claude-opus-4": 90}},
                    {"date": "2025-02-02", "tokensByModel": {"claude-opus-4": 23, "private-model-id": 11}},
                ],
                "modelUsage": {
                    "claude-opus-4": {"inputTokens": 100, "outputTokens": 13,
                                      "cacheReadInputTokens": 1000, "cacheCreationInputTokens": 30},
                    "private-model-id": {"inputTokens": 6, "outputTokens": 5,
                                         "cacheReadInputTokens": 12, "cacheCreationInputTokens": 3},
                },
            }))
            with patch.object(Path, "home", return_value=root):
                data, score, card = self._run(root, "summary", "--include-activity",
                                              "--claude", str(native), cursor=False)
            self.assertEqual(score["tokens"], 49)
            self.assertEqual(data["days"], {"2025-01-01": 15, "2025-02-02": 34})
            self.assertEqual(dict(data["models"]), {"Claude Haiku 4": 15, "Claude Opus 4": 23, "Unknown": 11})
            self.assertNotIn("private-model-id", card.read_text())
            self.assertNotIn("undatedCache", data["recovery"])
            self.assertEqual(data["recovery"]["claudeCache"]["cacheRead"], 1012)
            self.assertEqual(dict(shared.read_card(card, score)["models"]),
                             {"Claude Haiku 4": 15, "Claude Opus 4": 23, "Other": 11})

    def test_recovered_and_native_totals_must_still_fit_in_safe_integers(self):
        with TemporaryDirectory() as tmp, patch("sys.stderr", StringIO()), \
                patch("leaderboard.cloud.codex_account", return_value={"2025-01-01": personal.MAX_COUNT}):
            root = Path(tmp)
            with self.assertRaises(SystemExit):
                self._run(root, "overflow", "--codex-cloud")
            self.assertFalse((root / "overflow.json").exists())
            self.assertFalse((root / "overflow.html").exists())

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
            self.assertEqual(score["tokens"], 169)
            self.assertEqual(shared.read_card(card, score)["days"],
                             {"2025-01-01": 55, "2025-01-18": 15, "2025-01-20": 99})

    def test_recovery_is_opt_in_and_only_aggregates_are_shareable(self):
        def activity(year, through, *, cursor_partial):
            cursor_partial.update({"2025-01-01": 555, "2025-01-02": 77})
            return set(cursor_partial) | {"2025-01-03", "2025-01-04"}

        buckets = {"2025-01-01": 9, "2025-01-03": 98765, "2025-01-04": 0}
        cache = {"start": "2025-01-01", "end": "2025-01-31", "cacheRead": 1000, "cacheWrite": 500}
        with TemporaryDirectory() as directory, \
                patch("leaderboard.cloud.codex_account", return_value=buckets) as read, \
                patch("leaderboard.activity.collect_activity", side_effect=activity) as scan, \
                patch("leaderboard.claude_summary.partial_usage", return_value=({"2025-01-01": 86}, cache)):
            root = Path(directory)
            base, first, _ = self._run(root, "base")
            self.assertNotIn("recovery", base)
            self.assertEqual(first["tokens"], 55)
            read.assert_not_called()
            scan.assert_not_called()
            local, report, card = self._run(root, "local", "--include-activity")
            read.assert_not_called()
            self.assertEqual(local["recovery"]["partial"],
                             {"Cursor": {"2025-01-02": 77}, "Claude Code": {"2025-01-01": 86}})
            self.assertEqual(local["recovery"]["claudeCache"], cache)
            self.assertEqual(local["recovery"]["undatedCache"], 1500)
            self.assertEqual(report["tokens"], 218)
            self.assertEqual(shared.read_card(card, report)["activeOnly"], ["2025-01-03", "2025-01-04"])
            data, score, other = self._run(root, "cloud", "--include-activity", "--codex-cloud")
            read.assert_called_once()
            self.assertEqual(data["recovery"]["codexCloud"], buckets)
            self.assertEqual(data["activeOnly"], ["2025-01-04"])
            self.assertEqual(score["tokens"], 98992)
            self.assertEqual(dict(data["models"]), {"GPT-4": 55, "Unknown": 98937})
            details = shared.read_card(other, score)
            self.assertEqual(set(details), {"tools", "models", "days", "activeOnly"})
            self.assertEqual(details["days"], {"2025-01-01": 150, "2025-01-02": 77, "2025-01-03": 98765})
            self.assertEqual(dict(details["tools"]), {"Cursor": 132, "Claude Code": 86, "Codex": 98774})
            self.assertEqual(dict(details["models"]), {"GPT-4": 55, "Other": 98937})
            public = json.loads(shared.encode_details(details, score))
            self.assertEqual(public, {k: details[k] for k in ("days", "models", "tools")})
            read.side_effect = cloud.UsageUnavailable("Not signed in")
            offline, fallback, _ = self._run(root, "unavailable", "--codex-cloud")
            self.assertEqual(offline, base)
            self.assertEqual(fallback, first)
