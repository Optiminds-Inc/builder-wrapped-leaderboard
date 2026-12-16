from contextlib import closing
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from leaderboard.activity import collect_activity


def seconds(day):
    return int(datetime(2024, 1, day, tzinfo=timezone.utc).timestamp())


def records(path, *rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("bad line\n" + "".join(json.dumps(row) + "\n" for row in rows), encoding="utf8")


def cursor_rows(path, *rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE cursorDiskKV(key TEXT PRIMARY KEY, value TEXT)")
        for i, (side, ts, key, inputs, outputs) in enumerate(rows):
            data = {"type": side, "createdAt": ts, "usageUuid": key,
                    "tokenCount": {"inputTokens": inputs, "outputTokens": outputs}}
            db.execute("INSERT INTO cursorDiskKV VALUES(?,?)", (f"bubbleId:{i}", json.dumps(data)))
        db.commit()


class ActivityTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.claude = self.home / ".claude"
        self.codex = self.home / "codex-custom"
        self.cursor = self.home / "Library/Application Support/Cursor/User/globalStorage/state.vscdb"
        for change in (patch.object(Path, "home", return_value=self.home),
                       patch.dict(os.environ, {"CODEX_HOME": str(self.codex), "XDG_CONFIG_HOME": "", "APPDATA": ""})):
            change.start()
            self.addCleanup(change.stop)

    def test_no_data_or_bad_through_date(self):
        self.assertEqual(collect_activity(2024, "2024-01-31"), set())
        for value in ("2024-02-30", "2023-01-01", "20240101", None):
            with self.assertRaises(ValueError):
                collect_activity(2024, value)

    def test_history_units_deduplication_and_date_limits(self):
        records(self.claude / "history.jsonl", {"timestamp": seconds(1) * 1000},
                {"timestamp": seconds(2) * 1000 - 1}, {"timestamp": seconds(4)},
                {"timestamp": seconds(8) * 1000}, {"timestamp": False}, {}, None)
        records(self.codex / "history.jsonl", {"ts": seconds(1)}, {"ts": seconds(2)},
                {"ts": seconds(3) * 1000}, {"ts": seconds(1) - 1}, {"ts": str(seconds(5))})
        self.assertEqual(collect_activity(2024, "2024-01-07"), {"2024-01-01", "2024-01-02"})

    def test_only_positive_calendar_stats_and_known_prompt_submission_hooks(self):
        path = self.claude / "projects" / "p" / "s" / "skill-injections.jsonl"
        hook = {"hookEvent": "UserPromptSubmit", "event": "prompt-skill-injection"}
        records(path, dict(hook, timestamp="2024-01-03T00:15:00+08:00"),
                dict(hook, timestamp="2024-01-04T00:15:00Z"),
                dict(hook, timestamp="2024-01-05T00:15:00"),
                dict(hook, timestamp="2024-01-06T00:15:00Z", hookEvent="SessionStart"),
                dict(hook, timestamp="2024-01-07T00:15:00Z", event="other"))
        records(path.with_name("other.jsonl"), dict(hook, timestamp="2024-01-08T00:15:00Z"))
        stats = {"dailyActivity": [
            {"date": "2024-01-01", "sessionCount": 1}, {"date": "2024-01-03", "messageCount": 2},
            {"date": "2024-01-09", "sessionCount": True}, {"date": "2024-01-10", "sessionCount": 0},
            {"date": "2024-01-32", "messageCount": 1}, None,
        ]}
        (self.claude / "stats-cache.json").write_text(json.dumps(stats), encoding="utf8")
        self.assertEqual(collect_activity(2024, "2024-01-31"), {f"2024-01-0{i}" for i in range(1, 5)})

    def test_codex_only_interactive_threads_with_user_activity(self):
        self.codex.mkdir()
        path = self.codex / "state_5.sqlite"
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE threads(created_at INTEGER, source TEXT, first_user_message TEXT)")
            db.executemany("INSERT INTO threads VALUES(?,?,?)", [
                (seconds(1), "cli", "a"), (seconds(2), "vscode", "b"), (seconds(3), "exec", "c"),
                (seconds(4), "cli", ""), (seconds(5), "vscode", None), (seconds(6), "cli", " "),
            ])
            db.commit()
        self.assertEqual(collect_activity(2024, "2024-01-31"), {"2024-01-01", "2024-01-02"})

    def test_paginated_turn_days_join_history_with_cutoff_and_no_duplicates(self):
        records(self.codex / "history.jsonl", {"ts": seconds(1)})
        with patch("leaderboard.activity.codex_turn_days",
                   return_value={date(2024, 1, 1), date(2024, 1, 3), date(2024, 1, 4)}):
            self.assertEqual(collect_activity(2024, "2024-01-03"), {"2024-01-01", "2024-01-03"})

    def test_cursor_partial_is_opt_in_and_needs_paired_dates_and_positive_counters(self):
        stamp = "2024-01-01T21:00:00Z"
        future = "2024-01-04T22:10:00Z"
        cursor_rows(self.cursor,
                    (1, stamp, "not-assistant", 11, 20),
                    (2, "2024-01-02T00:10:00+03:00", "a", 11, 20),
                    (2, stamp, "a", 11, 20), (2, stamp, "a", 0, 0),
                    (2, stamp, "b", 1, 2), (2, stamp, "   ", 8, 1),
                    (2, stamp, None, 5, 8), (2, stamp, "invalid", True, 9),
                    (2, stamp, "negative", 4, -1), (2, stamp, "zero", 5, 0),
                    (2, stamp, "large", 2**53 - 1, 1), (2, stamp, "string", "5", 7),
                    (2, stamp, "cross-day", 3, 5),
                    (2, "2024-01-02T12:00:00Z", "cross-day", 3, 5),
                    (2, "2024-01-02T12:00:00Z", "unpaired", 3, 5),
                    (1, future, None, 0, 0), (2, future, "future", 6, 3))
        before = self.cursor.stat().st_mtime_ns
        expected = {"2024-01-01"}
        self.assertEqual(collect_activity(2024, "2024-01-03"), expected)
        partial = {}
        self.assertEqual(collect_activity(2024, "2024-01-03", cursor_partial=partial), expected)
        self.assertEqual(partial, {"2024-01-01": 34})
        self.assertEqual(before, self.cursor.stat().st_mtime_ns)

    def test_cursor_partial_cross_file_conflicts_exclude_every_copy_without_discarding_activity(self):
        a, b = "2024-01-01T01:00:00Z", "2024-01-02T01:00:00Z"
        other = self.home / ".config/Cursor/User/globalStorage/state.vscdb"
        cursor_rows(self.cursor, (1, a, None, 0, 0), (2, a, "same", 8, 1),
                    (2, a, "changed", 2, 3), (2, a, "moved", 1, 2))
        cursor_rows(other, (1, a, None, 0, 0), (1, b, None, 0, 0),
                    (2, a, "same", 8, 1), (2, a, "changed", 3, 2),
                    (2, a, "changed", 2, 3), (2, b, "moved", 1, 2))
        partial = {}
        self.assertEqual(collect_activity(2024, "2024-01-31", cursor_partial=partial),
                         {"2024-01-01", "2024-01-02"})
        self.assertEqual(partial, {"2024-01-01": 9})

    def test_cursor_requires_both_directions_on_same_utc_day_and_is_read_only(self):
        self.cursor.parent.mkdir(parents=True)
        with closing(sqlite3.connect(self.cursor)) as db:
            db.execute("CREATE TABLE cursorDiskKV(key TEXT PRIMARY KEY, value TEXT)")
            for i, (side, ts) in enumerate([
                (1, "2024-01-01T22:10:00Z"), (2, "2024-01-02T00:30:00+02:00"),
                (1, "2024-01-02T22:10:00Z"), (2, "2024-01-02T23:40:00-02:00"),
                (2, "2024-01-02T23:00:00"), (True, "2024-01-03T00:30:00Z"),
            ]):
                db.execute("INSERT INTO cursorDiskKV VALUES(?,?)",
                           (f"bubbleId:{i}", json.dumps({"type": side, "createdAt": ts})))
            db.execute("INSERT INTO cursorDiskKV VALUES('bubbleId:bad', 'bad')")
            db.execute("INSERT INTO cursorDiskKV VALUES('other', ?)",
                       (json.dumps({"type": 2, "createdAt": "2024-01-02T12:00:00Z"}),))
            db.commit()
        before = self.cursor.stat().st_mtime_ns
        self.assertEqual(collect_activity(2024, "2024-01-31"), {"2024-01-01"})
        self.assertEqual(before, self.cursor.stat().st_mtime_ns)
        self.assertEqual(list(self.cursor.parent.iterdir()), [self.cursor])

    def test_bad_database_warns_without_disclosing_paths_and_symlinks_are_skipped(self):
        self.codex.mkdir()
        (self.codex / "state_2.sqlite").write_bytes(b"not sqlite")
        records(self.home / "data", {"ts": seconds(1)})
        (self.codex / "history.jsonl").symlink_to(self.home / "data")
        with self.assertWarnsRegex(RuntimeWarning, "Codex") as result:
            self.assertEqual(collect_activity(2024, "2024-01-31"), set())
        self.assertNotIn(str(self.home), str(result.warning))
