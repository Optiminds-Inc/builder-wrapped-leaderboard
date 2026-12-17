"""Exercise optimistic concurrency and the wire format with synthetic documents."""

import hashlib
import unittest
from unittest.mock import Mock

from leaderboard import remote
from leaderboard.personal import checksum, FORMAT


class RemoteTest(unittest.TestCase):
    def setUp(self):
        self.report = dict(format=FORMAT, participant="f"*64, year=2024,
                           through="2024-04-01", tokens=500)
        self.report["checksum"] = checksum(self.report)
        self.base = remote.DOCUMENTS + "/wrappedYears/2024/"

        def first_call(method, path, data=None):
            if method == "POST":
                self.create = data["writes"]
            elif "/scores/" in path:
                return self.create[0]["update"]

        self.alias = remote.sync(first_call, "alice", 2024, self.report, None)["name"]
        self.score = dict(self.create[0]["update"], updateTime="2024-04-01T10:00:00Z")
        self.owner = dict(self.create[-1]["update"], updateTime="2024-04-01T10:00:01Z")

    def test_create_and_republish_with_preconditions(self):
        self.assertEqual(len(self.create), 4)
        for write in self.create:
            self.assertEqual(write["currentDocument"], {"exists": False})
        key = hashlib.sha256(("wrapped|2024|" + self.report["participant"]).encode()).hexdigest()
        self.assertEqual(self.owner["fields"]["profile"]["stringValue"], key)
        self.assertRegex(self.alias, "^Anon-[0-9A-F]{8}$")
        self.assertEqual(self.score["fields"]["nameKey"]["stringValue"], self.alias.lower())
        call = Mock(side_effect=[self.owner, self.score, {}, self.score])
        result = remote.sync(call, "alice", 2024, self.report, None)
        self.assertEqual(result["name"], self.alias)
        writes = call.call_args_list[2].args[2]["writes"]
        self.assertEqual(len(writes), 1)
        self.assertEqual(writes[0]["currentDocument"], {"updateTime": self.score["updateTime"]})

    def test_legacy_score_gets_derived_keys_without_changing_the_public_url(self):
        legacy = dict(self.score, fields=dict(self.score["fields"]))
        del legacy["fields"]["nameKey"]
        call = Mock(side_effect=[self.owner, legacy, {}, self.score])
        result = remote.sync(call, "alice", 2024, self.report, None)
        self.assertEqual(result["url"], "https://rook.build/wrapped/?year=2024&id=" +
                         self.score["name"].rsplit("/", 1)[1])
        self.assertEqual(call.call_args_list[2].args[2]["writes"][0]["update"]["fields"],
                         self.score["fields"])

    def test_cross_owner_and_different_profile_rejected_before_writes(self):
        wrong = dict(self.owner, name=self.base + "owners/bob")
        for owner, report in [(wrong, self.report), (self.owner, dict(self.report, participant="1"*64)),
                              (self.owner, dict(self.report, through="2024-03-01"))]:
            report["checksum"] = checksum(report)
            call = Mock(side_effect=[owner, self.score])
            with self.assertRaises(ValueError):
                remote.sync(call, "alice", 2024, report, None)
            self.assertTrue(all(c.args[0] == "GET" for c in call.call_args_list))

    def test_rename_and_withdraw_guard_both_documents(self):
        for report, name in [(self.report, "小明 1"), (None, None)]:
            call = Mock(side_effect=[self.owner, self.score, ValueError("conflict")])
            with self.assertRaisesRegex(ValueError, "conflict"):
                remote.sync(call, "alice", 2024, report, name)
            writes = call.call_args.args[2]["writes"]
            self.assertEqual(len(writes), 4)
            self.assertEqual(writes[0]["currentDocument"], {"updateTime": self.score["updateTime"]})
            self.assertEqual(writes[-1]["currentDocument"], {"updateTime": self.owner["updateTime"]})

    def test_mismatch_after_commit_does_not_report_success(self):
        call = Mock(side_effect=[self.owner, self.score, {}, self.score])
        with self.assertRaisesRegex(ValueError, "confirm"):
            remote.sync(call, "alice", 2024, self.report, "New Name")
