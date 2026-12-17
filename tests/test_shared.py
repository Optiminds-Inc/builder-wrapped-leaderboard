"""Only synthetic offline cards, profiles and mocked board writes."""

from contextlib import redirect_stderr, redirect_stdout
from datetime import date, timedelta
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from leaderboard import __main__ as cli, publish, remote, shared
from leaderboard.insights import Summary, render
from leaderboard.personal import MAX_COUNT, make_report


class ShareDetails(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.json = self.home / "report.json"
        self.html = self.home / "private.html"
        cutoff = date(2024, 3, 10)
        self.report = make_report(2024, cutoff, 150, self.home)
        self.json.write_text(json.dumps(self.report), encoding="utf-8")
        events = Summary()
        events.add("Codex", date(2024, 2, 29), 95, "gpt-5.2-codex")
        events.add("Claude Code", cutoff, 25, "claude-sonnet-4-5")
        events.add("Gemini CLI", cutoff, 20, "gemini-2.5-pro")
        events.add("SECRET_TOOL", cutoff, 10, "SECRET_ENDPOINT")
        self.data = events.export(2024, cutoff, 150, name="SECRET_NAME")
        self.data.update(avatar="SECRET_PHOTO", x="SECRET_X", tiktok="SECRET_TIKTOK")
        self.make_card()
        self.cmd = ["--publish", str(self.json), "--name", "Test"]
        self.share = ["--share-details", str(self.html)]
        net = patch.object(publish, "request")
        self.request = net.start()
        self.addCleanup(net.stop)

    def make_card(self, **changes):
        self.html.write_text(render({**self.data, **changes}), encoding="utf-8")

    def invoke(self, *args):
        output = io.StringIO()
        with patch.object(cli, "HOME", self.home), patch("sys.argv", ["test", *args]), \
                redirect_stdout(output), redirect_stderr(output):
            cli.main()
        return output.getvalue()

    def test_matching_private_card_preview_is_local_and_explicit(self):
        out = self.invoke(*self.cmd, *self.share)
        for part in ("No network request", "daily UTC", "2 measured days", "Codex 95",
                     "Claude Sonnet 4.5 25", "Gemini 2.5 Pro 20", "Other 10"):
            self.assertIn(part, out)
        self.assertNotIn("SECRET", out)
        self.assertNotIn(str(self.home), out)
        self.assertNotIn(self.report["participant"], out)
        self.assertIn("No daily", self.invoke(*self.cmd))
        self.request.assert_not_called()

    def test_share_flag_requires_named_publish_even_with_confirmation(self):
        for action in (["--scan"], ["--rank", str(self.json)], ["--withdraw", "2024"],
                       ["--publish", str(self.json), "--anonymous", "--confirm"]):
            with self.subTest(action=action), self.assertRaises(SystemExit):
                self.invoke(*action, *self.share)
        self.request.assert_not_called()

    def test_normalization_folds_custom_labels_and_reserves_one_other(self):
        self.make_card(tools=[["Codex", 20], ["Gemini CLI", 15], ["DeepSeek", 10],
                              ["Kimi Code", 5], ["SECRET_WORKSPACE", 100]],
                       models=[["GPT-5.2 Codex", 50], ["Unknown", 5], ["SECRET_MODEL", 5],
                               ["Gemini 2.5 Pro", 60], ["Claude Haiku", 10], ["DeepSeek R1", 20]])
        data = shared.read_card(self.html, self.report)
        self.assertEqual(data, {
            "days": {"2024-02-29": 95, "2024-03-10": 55},
            "tools": [["Codex", 20], ["Gemini CLI", 15], ["DeepSeek", 10], ["Other", 105]],
            "models": [["Gemini 2.5 Pro", 60], ["GPT-5.2 Codex", 50], ["DeepSeek R1", 20], ["Other", 20]]
        })

    def test_inconsistent_and_unsafe_cards_fail_before_session(self):
        for changes in [
            dict(year=2023), dict(year=2024.0), dict(through="2024-03-09"), dict(tokens=150.0),
            dict(tokens=149), dict(days={}), dict(days={"2024-02-29": 149}),
            *[dict(days={day: 150}) for day in ("2024-02-30", "2024-03-11", "2023-12-31", "20240229")],
            *[dict(days={"2024-02-29": n, "2024-03-10": 150-n}) for n in (True, 0, -1, 1.0, MAX_COUNT+1)],
            dict(tools=[["Codex", 150], ["Codex", 1]]), dict(tools=[["Codex", 149]]),
            dict(models=[["GPT-4O", 151]]), dict(models=[["GPT-4O", 149], ["Other", True]]),
            dict(models=[["GPT-4O", 150, "SECRET"]]), dict(models={"GPT-4O": 150})
        ]:
            self.make_card(**changes)
            with self.subTest(changes=changes), self.assertRaises(SystemExit):
                self.invoke(*self.cmd, *self.share, "--confirm")
        self.request.assert_not_called()

    def test_reject_missing_duplicate_or_oversize_summaries(self):
        source = render(self.data)
        for text in ("<script>alert(1)</script>", source + source,
                     source.replace('"days":{', '"days":{"2024-02-29":1,'),
                     source + "x"*shared.MAX_CARD):
            self.html.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                shared.read_card(self.html, self.report)

    def test_wire_size_for_maximum_leap_year(self):
        start = date(2024, 1, 1)
        days = {(start+timedelta(i)).isoformat(): MAX_COUNT // 366 for i in range(366)}
        days["2024-02-29"] += MAX_COUNT % 366
        report = make_report(2024, date(2024, 12, 31), MAX_COUNT, self.home)
        self.make_card(days=days, through=report["through"], tokens=MAX_COUNT,
                       tools=[["Codex", MAX_COUNT]], models=[["Other", MAX_COUNT]])
        payload = shared.encode_details(shared.read_card(self.html, report), report)
        self.assertLessEqual(len(payload), 14000)
        self.assertTrue(payload.isascii())
        self.assertEqual(json.loads(payload)["days"], days)
        self.assertEqual(shared.activity_strip(days, report["through"]), "5" * 366)

    def test_activity_matches_card_quantiles_including_ties_and_empty_days(self):
        days = {f"2024-01-0{i}": n for i, n in enumerate([10, 20, 20, 40, 50, 60], 1)}
        self.assertEqual(shared.activity_strip(days, "2024-01-08"), "13345500")
        self.assertEqual(shared.activity_strip({"2024-01-01": 1}, "2024-01-01"), "5")
        self.assertEqual(shared.activity_strip({"2023-12-31": 1}, "2023-12-31"), "0" * 364 + "5")
        self.assertEqual(shared.activity_strip(days, "2024-01-08", ["2024-01-08"]), "13345506")

    def test_activity_only_dates_do_not_inflate_usage_or_duplicate_public_fields(self):
        self.make_card(activeOnly=["2024-01-01", "2024-03-01"])
        preview = self.invoke(*self.cmd, *self.share)
        self.assertIn("2 measured days", preview)
        self.assertIn("2 additional dates with unknown token counts", preview)
        self.request.assert_not_called()
        data = shared.read_card(self.html, self.report)
        self.assertEqual(data["activeOnly"], ["2024-01-01", "2024-03-01"])
        encoded = json.loads(shared.encode_details(data, self.report))
        self.assertEqual(set(encoded), {"days", "tools", "models"})
        self.assertEqual(encoded["days"], {"2024-02-29": 95, "2024-03-10": 55})
        self.assertEqual(shared.activity_strip(data["days"], self.report["through"], data["activeOnly"]),
                         "6" + "0" * 58 + "56" + "0" * 8 + "5")

    def test_invalid_activity_only_dates_rejected_before_sharing(self):
        valid = shared.read_card(self.html, self.report)
        call = Mock()
        for dates in (None, "2024-01-01", {}, [None], [[]], [False], ["20240201"], ["2024-02-30"],
                      ["2024-02-29"], ["2023-12-31"], ["2024-03-11"], ["2024-01-02"] * 2):
            self.make_card(activeOnly=dates)
            with self.subTest(dates=dates):
                with self.assertRaises(ValueError):
                    shared.read_card(self.html, self.report)
                with self.assertRaises(ValueError):
                    remote.sync(call, "test", 2024, self.report, "Test", details=dict(valid, activeOnly=dates))
        call.assert_not_called()

    def test_direct_sync_refuses_hidden_fields_and_unnamed_details(self):
        call = Mock()
        valid = shared.read_card(self.html, self.report)
        with self.assertRaises(ValueError):
            remote.sync(call, "test", 2024, self.report, "Test", profile={"activity": "5" * 70})
        for name, fields in [(None, valid), ("Test", dict(valid, avatar="SECRET")),
                             ("Test", dict(valid, models=[["SECRET", 150]])),
                             ("Test", dict(valid, tools=[["SECRET", 150]])),
                             ("Test", dict(valid, days={"2024-03-10": 1}))]:
            with self.assertRaises(ValueError):
                remote.sync(call, "test", 2024, self.report, name, details=fields)
        call.assert_not_called()

    def test_each_write_replaces_details_and_profile_independently(self):
        state = {}

        def fake(host, path, method, data, bearer):
            if method == "GET":
                return state.get(path)
            self.assertNotIn("SECRET", json.dumps(data))
            for write in data["writes"]:
                if "delete" in write:
                    del state["/v1/" + write["delete"]]
                else:
                    item = write["update"]
                    state["/v1/" + item["name"]] = dict(item, updateTime="2024-03-11T00:00:00Z")
            return {}

        def score():
            return next(doc["fields"] for path, doc in state.items() if "/scores/" in path)

        self.request.side_effect = fake
        minimal = {"name", "nameKey", "tokens", "through", "anonymous"}
        with patch.object(publish, "session", return_value=("tester", "mock")):
            self.invoke(*self.cmd, *self.share, "--x", "opted_in", "--confirm")
            self.assertEqual(set(score()), minimal | {"x", "xKey", "details", "activity"})
            self.assertEqual(score()["activity"]["stringValue"], "0" * 59 + "5" + "0" * 9 + "5")
            payload = score()["details"]["stringValue"]
            self.assertTrue(payload.startswith('{"days":{"2024-02-29":95,"2024-03-10":55},"tools":'))
            self.assertEqual(json.loads(payload), shared.read_card(self.html, self.report))
            self.invoke(*self.cmd, "--confirm")
            self.assertEqual(set(score()), minimal)
            self.make_card(activeOnly=["2024-01-01", "2024-03-01"])
            self.invoke(*self.cmd, *self.share, "--confirm")
            self.assertEqual(set(score()), minimal | {"details", "activity"})
            self.assertEqual(score()["details"]["stringValue"], payload)
            self.assertEqual(score()["activity"]["stringValue"], "6" + "0" * 58 + "56" + "0" * 8 + "5")
            self.invoke("--publish", str(self.json), "--anonymous", "--confirm")
            self.assertEqual(set(score()), minimal)
