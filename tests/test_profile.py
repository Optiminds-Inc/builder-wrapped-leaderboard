"""Synthetic profiles only. All leaderboard calls stay inside a local mock."""

import base64
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from leaderboard import __main__ as cli, profile, publish, remote
from leaderboard.personal import make_report

try:
    from PIL import Image
except ImportError:
    Image = None


class ProfileTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.report = make_report(2024, date(2024, 5, 12), 95, self.home)
        self.summary = self.home / "score.json"
        self.summary.write_text(json.dumps(self.report))
        network = patch.object(publish, "request")
        self.network = network.start()
        self.addCleanup(network.stop)

    def run_cli(self, *args):
        out = io.StringIO()
        with patch.object(cli, "HOME", self.home), patch("sys.argv", ["test", *map(str, args)]), \
                redirect_stdout(out), redirect_stderr(out):
            cli.main()
        return out.getvalue()

    def test_rank_validates_identity_without_publishing(self):
        self.network.return_value = {}
        text = self.run_cli("--rank", self.summary)
        self.assertIn("Projected rank #1", text)
        self.network.assert_called_once()
        self.network.reset_mock()
        for flags in (("--confirm",), ("--anonymous",), ("--scan",)):
            with self.assertRaises(SystemExit):
                self.run_cli("--rank", self.summary, *flags)
        other = make_report(2024, date(2024, 5, 12), 95, self.home / "other")
        self.summary.write_text(json.dumps(other))
        with self.assertRaises(SystemExit):
            self.run_cli("--rank", self.summary)
        self.network.assert_not_called()

    def test_optional_handles_and_preview(self):
        text = self.run_cli("--publish", self.summary, "--name", "Test", "--x", "@my_name",
                            "--tiktok", "short.videos")
        self.assertIn("X @my_name", text)
        self.assertIn("TikTok @short.videos", text)
        self.assertIn("No network request", text)
        self.assertIn("Omitted fields will be removed", text)
        self.network.assert_not_called()

    def test_no_auto_profile_or_anonymous_sharing(self):
        for flags in [("--publish", self.summary, "--anonymous", "--x", "xyz", "--confirm"),
                      ("--scan", "--x", "xyz"), ("--rank", self.summary, "--x", "xyz"),
                      ("--top", "2024", "--tiktok", "xyz"),
                      ("--withdraw", "2024", "--avatar", "file.png", "--confirm")]:
            with self.subTest(flags=flags), self.assertRaises(SystemExit):
                self.run_cli(*flags)
        self.network.assert_not_called()

    def test_invalid_handles_refused_before_network(self):
        for flag, handles in (("--x", ["", "@@", "@@alice", "@alice\n", "a.b", "https://x.com/alice", "a"*16]),
                              ("--tiktok", ["a", "..", ".abc", "abc.", "a..b", "x/a", "b"*25])):
            for handle in handles:
                with self.subTest(handle=handle), self.assertRaises(SystemExit):
                    self.run_cli("--publish", self.summary, "--name", "Test", flag, handle, "--confirm")
        self.network.assert_not_called()

    def test_disallow_unknown_and_anonymous_fields(self):
        call = Mock()
        for name, entry in ((None, {"x": "alice"}), ("Alice", {"email": "private"}),
                            ("Alice", {"nameKey": "another"}), ("Alice", {"xKey": "another"}),
                            ("Alice", {"tiktokKey": "another"}),
                            ("Alice", {"avatar": "https://example.org/avatar.jpg"}),
                            ("Alice", {"avatar": "/9j/" + "A"*16384})):
            with self.assertRaises(ValueError):
                remote.sync(call, "user", 2024, self.report, name, profile=entry)
        call.assert_not_called()

    def test_pillow_is_optional(self):
        with patch.dict("sys.modules", {"PIL": None}):
            with self.assertRaisesRegex(ValueError, "install.*Pillow"):
                profile.avatar_image(self.home / "no.png")
            self.assertIn("X @user", self.run_cli("--publish", self.summary, "--name", "Test", "--x", "user"))

    def test_republish_replaces_named_profile_and_scrubs_anonymous(self):
        state = {}

        def fake(host, path, method, data, bearer):
            if method == "GET":
                return state.get(path)
            for write in data["writes"]:
                if "delete" in write:
                    del state["/v1/" + write["delete"]]
                else:
                    item = write["update"]
                    state["/v1/" + item["name"]] = dict(item, updateTime="2024-05-12T00:00:00Z")
            return {}

        def score_fields():
            return next(item["fields"] for key, item in state.items() if "/scores/" in key)

        self.network.side_effect = fake
        minimal = {"anonymous", "name", "nameKey", "through", "tokens"}
        with patch.object(publish, "session", return_value=("owner", "sample")):
            cmd = ["--publish", self.summary, "--confirm"]
            self.run_cli(*cmd, "--name", "Test", "--x", "@Me", "--tiktok", "My.Videos")
            self.assertEqual(score_fields()["x"], {"stringValue": "Me"})
            self.assertEqual(score_fields()["xKey"], {"stringValue": "me"})
            self.assertEqual(score_fields()["tiktok"], {"stringValue": "My.Videos"})
            self.assertEqual(score_fields()["tiktokKey"], {"stringValue": "my.videos"})
            self.assertEqual(set(score_fields()), minimal | {"x", "xKey", "tiktok", "tiktokKey"})
            self.run_cli(*cmd, "--name", "Kai 新", "--tiktok", "New.Name")
            self.assertEqual(score_fields()["nameKey"], {"stringValue": "kai 新"})
            self.assertEqual(score_fields()["tiktokKey"], {"stringValue": "new.name"})
            self.assertEqual(set(score_fields()), minimal | {"tiktok", "tiktokKey"})
            self.run_cli(*cmd, "--anonymous")
            self.assertEqual(set(score_fields()), minimal)
            self.assertEqual(score_fields()["nameKey"]["stringValue"], score_fields()["name"]["stringValue"].lower())
            self.assertEqual(len(state), 4)

    @unittest.skipUnless(Image, "Avatars require optional Pillow")
    def test_thumbnail_reencodes_and_strips_metadata(self):
        photo = self.home / "private-name.png"
        for fmt in ["PNG", "JPEG", "WEBP"]:
            with self.subTest(fmt=fmt):
                image = Image.new("RGB", (512, 300), "darkblue")
                exif = Image.Exif()
                exif[270] = "SECRET_DESCRIPTION"
                image.save(photo, fmt, exif=exif)
                value = profile.avatar_image(photo)
                self.assertLessEqual(len(value), 16384)
                self.assertTrue(value.startswith("/9j/"))
                profile.validate_profile({"avatar": value})
                data = base64.b64decode(value)
                self.assertNotIn(b"SECRET", data)
                with Image.open(io.BytesIO(data)) as thumb:
                    self.assertEqual(thumb.format, "JPEG")
                    self.assertEqual(thumb.size, (160, 160))
                    self.assertFalse(thumb.getexif())

    @unittest.skipUnless(Image, "Avatars require optional Pillow")
    def test_reject_symlink_non_image_and_oversize(self):
        photo = self.home / "example.png"
        photo.write_text("<svg/>")
        with self.assertRaises(ValueError):
            profile.avatar_image(photo)
        Image.new("RGB", (20, 20)).save(photo)
        with patch.object(profile, "MAX_FILE", 3), self.assertRaises(ValueError):
            profile.avatar_image(photo)
        with patch.object(profile, "MAX_PIXELS", 3), self.assertRaises(ValueError):
            profile.avatar_image(photo)
        link = self.home / "link.png"
        link.symlink_to(photo)
        with self.assertRaises(ValueError):
            profile.avatar_image(link)

    @unittest.skipUnless(Image, "Avatars require optional Pillow")
    def test_offline_scan_and_public_preview_have_separate_opt_ins(self):
        photo = self.home / "private-name.png"
        Image.new("RGBA", (26, 18), "orange").save(photo)
        csv = self.home / "usage.csv"
        csv.write_text("Date,Model,Total Tokens\n2024-04-12T01:00:00Z,test,1200\n")
        card, report = self.home / "card.html", self.home / "report.json"
        self.run_cli("--scan", "--year", "2024", "--card", card, "--out", report, "--cursor", csv,
                     "--avatar", photo, "--x", "test_user", "--tiktok", "@test.clips")
        data = json.loads(re.search(r'id="summary">(.*?)</script>', card.read_text(), re.S)[1])
        self.assertEqual(data["x"], "test_user")
        self.assertEqual(data["tiktok"], "test.clips")
        self.assertTrue(data["avatar"].startswith("/9j/"))
        self.assertNotIn("private-name", card.read_text())
        self.assertEqual(set(json.loads(report.read_text())), set(self.report))
        plain = self.run_cli("--publish", report, "--name", "Test")
        self.assertIn("No avatar or social handles", plain)
        preview = self.run_cli("--publish", report, "--name", "Test", "--avatar", photo)
        self.assertIn("160px avatar", preview)
        for forbidden in ("private-name", "test_user", "test.clips", "/9j/"):
            self.assertNotIn(forbidden, preview)
        self.network.assert_not_called()

    @unittest.skipUnless(Image, "Avatars require optional Pillow")
    def test_explicit_avatar_published_as_thumbnail_only(self):
        photo = self.home / "private-name.png"
        Image.new("RGBA", (26, 18), "orange").save(photo)
        payload = {}

        def fake(host, path, method, data, bearer):
            if method == "POST":
                payload.update(data["writes"][0]["update"])
                return {}
            if "/scores/" in path:
                return payload
            return None

        self.network.side_effect = fake
        with patch.object(publish, "session", return_value=("owner", "sample")):
            text = self.run_cli("--publish", self.summary, "--name", "Test",
                                "--avatar", photo, "--confirm")
        self.assertEqual(payload["fields"]["avatar"], {"stringValue": profile.avatar_image(photo)})
        self.assertNotIn("private-name", json.dumps(payload))
        self.assertNotIn("/9j/", text)
