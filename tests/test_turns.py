"""Synthetic Codex state and paginated history, including live WAL files."""

from datetime import date, datetime, timezone
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from leaderboard.turns import codex_turn_days


def ts(day):
    return int(datetime(2024, 3, day, tzinfo=timezone.utc).timestamp())


NOW = datetime(2024, 3, 20, 12, tzinfo=timezone.utc)


class TurnDaysTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.state = self.root / "state_5.sqlite"
        self.history = self.root / "thread_history_1.sqlite"

    def prepare(self, wal=False):
        self.s = sqlite3.connect(self.state)
        self.h = sqlite3.connect(self.history)
        for db in (self.s, self.h):
            self.addCleanup(db.close)
            if wal:
                db.execute("PRAGMA journal_mode=WAL")
        self.s.execute("CREATE TABLE threads (id, source, created_at, first_user_message)")
        self.h.execute("CREATE TABLE thread_turns (thread_id, turn_id, first_user_item_id, started_at)")
        self.h.execute("CREATE TABLE thread_items (thread_id, turn_id, item_id, item_type)")

    def turn(self, key, start, *, source="cli", created=None, item="userMessage",
             owner=None, first="present", marker="i"):
        self.s.execute("INSERT INTO threads VALUES (?,?,?,?)",
                       (key, source, ts(2) if created is None else created, first))
        self.h.execute("INSERT INTO thread_turns VALUES (?,?,?,?)", (key, "t", marker, start))
        self.h.execute("INSERT INTO thread_items VALUES (?,?,?,?)", (owner or key, "t", marker, item))
        self.s.commit()
        self.h.commit()

    def test_real_followups_and_utc_cutoff(self):
        self.prepare()
        self.turn("a", ts(5) - 1)
        self.turn("b", ts(4), source="vscode")
        self.turn("c", ts(2))
        self.turn("future", int(NOW.timestamp()) + 1)
        self.turn("empty", ts(7), first=" ")
        self.turn("fork", ts(8), created=ts(9))
        self.turn("child", ts(10), source="subagent")
        self.turn("bad", ts(11), item="agentMessage")
        self.turn("wrong", ts(12), owner="unrelated")
        self.turn("missing", ts(13), marker="")
        self.turn("invalid", "invalid")
        self.turn("ms", ts(14) * 1000)
        self.turn("early", ts(15), created=0)
        self.assertEqual(codex_turn_days(self.root, NOW), {date(2024, 3, 2), date(2024, 3, 4)})

    def test_live_wal_and_read_only_mode(self):
        self.prepare(wal=True)
        self.turn("a", ts(6))
        self.assertTrue(Path(str(self.history) + "-wal").is_file())
        before = set(self.root.iterdir())
        with patch("leaderboard.turns.sqlite3.connect", wraps=sqlite3.connect) as connect:
            self.assertEqual(codex_turn_days(self.root, NOW), {date(2024, 3, 6)})
            self.assertTrue(connect.call_args.kwargs["uri"])
            self.assertTrue(connect.call_args.args[0].endswith("?mode=ro"))
        self.assertEqual(set(self.root.iterdir()), before)

    def test_ignore_missing_tables_other_profiles_and_symlinks(self):
        self.assertEqual(codex_turn_days(self.root, NOW), set())
        self.prepare()
        self.turn("a", ts(6))
        other = self.root / "other"
        other.mkdir()
        self.s.close()
        self.h.close()
        moved = self.history.rename(other / self.history.name)
        self.history.symlink_to(moved)
        with sqlite3.connect(self.root / "thread_history_2.sqlite") as unrelated:
            unrelated.execute("CREATE TABLE metadata (id)")
        unrelated.close()
        self.assertEqual(codex_turn_days(self.root, NOW), set())
        self.assertEqual(codex_turn_days(other, NOW), set())

    def test_broken_history_warns_without_paths_or_data(self):
        self.state.touch()
        self.history.write_bytes(b"PRIVATE_DATA")
        with self.assertWarns(RuntimeWarning) as caught:
            codex_turn_days(self.root, NOW)
        self.assertNotIn("PRIVATE_DATA", str(caught.warning))
        self.assertNotIn(str(self.root), str(caught.warning))
