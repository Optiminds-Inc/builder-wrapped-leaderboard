from contextlib import closing
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from leaderboard import native


DAY = date(2026, 1, 1)
MS = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp()) * 1000
TURN = {"type": "usage.record", "usageScope": "turn", "time": MS,
        "model": "kimi-code/kimi-for-coding",
        "usage": {"inputOther": 3, "output": 1, "inputCacheRead": 8, "inputCacheCreation": 2}}
ANSWER = {"id": "assistant-1", "type": "gemini", "timestamp": "2025-12-31T19:00:00.000-05:00",
          "tokens": {"input": 10, "output": 2, "thoughts": 4, "cached": 6, "total": 16},
          "model": "gemini-test"}
TOKENS = {"input": 3, "output": 4, "cache": {"read": 5, "write": 1}, "reasoning": 2}


class NativeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.events = []

    def write(self, name, *items):
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(row) + "\n" for row in items), encoding="utf-8")
        return path

    def collect(self, tool, *paths):
        return native.collect(tool, list(paths), 2026, DAY, on_event=lambda *e: self.events.append(e))

    def test_discovery(self):
        current = self.write(".kimi-code/sessions/w/s/agents/main/wire.jsonl", TURN)
        old = self.write(".kimi/sessions/w/s/wire.jsonl")
        gemini = self.write(".gemini/tmp/project/chats/session-abc.json", {"messages": [ANSWER]})
        agent = self.write(".gemini/tmp/project/chats/parent/subagent.jsonl", ANSWER)
        opencode = self.write(".local/share/opencode/opencode.db")
        self.write(".kimi/sessions/w/s/context.jsonl")
        self.write(".gemini/tmp/project/chats/other.json")
        self.write(".local/share/opencode/auth.json")
        (old.parent.parent / "wire.jsonl").symlink_to(current)
        with patch.dict(os.environ, {"HOME": str(self.home)}, clear=True):
            self.assertEqual(native.discover(), {"kimi": sorted([current, old]),
                                                "gemini": sorted([agent, gemini]),
                                                "opencode": [opencode]})

    def test_kimi_only_turn_remote_and_steps(self):
        new = self.write("new/wire.jsonl", TURN, dict(TURN, usageScope="session"),
                         dict(TURN, usageScope="prediction"), dict(TURN, time=MS - 1),
                         dict(TURN, usage=dict(TURN["usage"], source="local")),
                         dict(TURN, time=MS + 86400000), {"type": "step.end", "usage": TURN["usage"]})
        self.write("copy/wire.jsonl", TURN)
        usage = {"input_other": 100, "output": 1, "input_cache_read": 32, "input_cache_creation": 1}
        message = {"type": "StatusUpdate", "payload": {"message_id": "msg", "token_usage": usage}}
        self.write("old/wire.jsonl", {"type": "metadata"},
                   {"timestamp": MS / 1000 + .02, "message": message},
                   {"timestamp": MS / 1000 + .05, "message": message},
                   {"message": {"type": "StatusUpdate", "payload": {"context_tokens": 10000}}})
        self.assertEqual(self.collect("kimi", self.home, new), (148, 2))
        self.assertCountEqual(self.events, [(DAY, 134, None), (DAY, 14, TURN["model"])])

    def test_gemini_history_and_utc_cutoff(self):
        self.write("session-legacy.json", {"messages": [ANSWER, dict(ANSWER, type="user")]})
        stream = self.write("session-current.jsonl", {"sessionId": "abc", "projectHash": "hash"},
                            dict(ANSWER, tokens=None), ANSWER, {"$set": {"messages": [ANSWER]}},
                            dict(ANSWER, id="new", timestamp="2026-01-02T01:00:00+02:00"),
                            dict(ANSWER, id="next", timestamp="2026-01-02T00:00:00Z"),
                            dict(ANSWER, id="prior", timestamp="2026-01-01T01:00:00+02:00"))
        self.assertEqual(self.collect("gemini", stream, self.home), (32, 2))
        self.assertEqual(self.events, [(DAY, 16, ANSWER["model"])] * 2)

    def test_invalid_or_conflicting_metadata_never_echoes_content(self):
        for row in (dict(ANSWER, timestamp="2026-01-01T12:00:00"), dict(ANSWER, id=""),
                    *(dict(ANSWER, tokens={"total": n}) for n in (True, -2, 3.5, 2**53, 99))):
            stream = self.write("session-private.jsonl", ANSWER, dict(row, content="private"))
            with self.assertRaises(ValueError) as error:
                self.collect("gemini", stream)
            self.assertNotIn("private", str(error.exception))
            self.assertEqual(self.events, [])

    def test_opencode_v1_v2_migration_and_read_only(self):
        path = self.home / "opencode.db"
        with closing(sqlite3.connect(path)) as db:
            db.execute("create table message(id text, time_created integer, data text)")
            db.execute("create table session_message(id text, type text, time_created integer, data text)")
            old = {"role": "assistant", "modelID": "deepseek", "tokens": dict(TOKENS, total=15)}
            new = {"model": {"id": "deepseek"}, "tokens": TOKENS}
            db.execute("insert into message values ('a', ?, ?)", (MS, json.dumps(old)))
            db.execute("insert into message values ('b', ?, ?)", (MS, json.dumps(dict(old, role="user"))))
            for mid, stamp in [("a", MS), ("c", MS + 1), ("d", MS - 1)]:
                db.execute("insert into session_message values (?, 'assistant', ?, ?)",
                           (mid, stamp, json.dumps(new)))
            db.commit()
        before = path.read_bytes()
        self.assertEqual(self.collect("opencode", path, self.home), (30, 2))
        self.assertEqual(self.events, [(DAY, 15, "deepseek")] * 2)
        self.assertEqual(before, path.read_bytes())
        self.assertEqual(list(self.home.iterdir()), [path])

    def test_opencode_reads_committed_wal_only(self):
        path = self.home / "test.sqlite"
        with closing(sqlite3.connect(path)) as db:
            db.execute("pragma journal_mode=wal")
            db.execute("create table message(id text, time_created integer, data text)")
            data = json.dumps({"role": "assistant", "tokens": {"total": 10}})
            db.execute("insert into message values ('a', ?, ?)", (MS, data))
            db.commit()
            db.execute("insert into message values ('b', ?, ?)", (MS, data))
            self.assertEqual(self.collect("opencode", path), (10, 1))
            self.assertEqual(self.events, [(DAY, 10, None)])
