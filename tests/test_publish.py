"""No real records, accounts or network requests."""

from contextlib import redirect_stderr, redirect_stdout
from datetime import date
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from leaderboard import __main__ as cli, publish
from leaderboard.personal import make_report


class Publishing(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.report = make_report(2024, date(2024, 9, 30), 12345, self.home)
        self.path = self.home / "summary.json"
        self.path.write_text(json.dumps(self.report))

    def invoke(self, *args):
        out = io.StringIO()
        with patch.object(cli, "HOME", self.home), patch("sys.argv", ["test", *args]), \
                redirect_stdout(out), redirect_stderr(out):
            cli.main()
        return out.getvalue()

    def test_preview_and_invalid_actions_never_connect(self):
        with patch.object(publish, "request") as net:
            text = self.invoke("--publish", str(self.path), "--name", "Rook")
            self.assertIn("12,345", text)
            self.assertIn("2024-09-30", text)
            self.assertIn("No network request", text)
            self.assertNotIn(self.report["participant"], text)
            self.assertNotIn("?year=", text)
            self.assertNotIn("?year=", self.invoke("--withdraw", "2024"))
            for invalid in (["--scan", "--confirm"], ["--publish", str(self.path), "--confirm"],
                            ["--publish", str(self.path), "--name", "Anon-ME", "--confirm"],
                            ["--publish", str(self.path), "--anonymous", "--conf"]):
                with self.assertRaises(SystemExit):
                    self.invoke(*invalid)
            # A syntactically valid export from a different profile cannot be submitted.
            other = make_report(2024, date(2024, 9, 30), 12345, self.home / "other")
            self.path.write_text(json.dumps(other))
            with self.assertRaises(SystemExit):
                self.invoke("--publish", str(self.path), "--anonymous", "--confirm")
            net.assert_not_called()

    def test_distinct_session_local_storage_and_refresh(self):
        cfg = {"apiKey": "x"*35, "projectId": "rook-build-home"}
        first = {"localId": "owner", "idToken": "access", "refreshToken": "private"}
        again = {"user_id": "owner", "id_token": "new", "refresh_token": "rotated"}
        with patch.object(publish, "request", side_effect=[cfg, first, cfg, again]) as req:
            self.assertEqual(publish.session(self.home, 2024, True), ("owner", "access"))
            path = self.home / "identity-2024.json"
            if os.name == "posix":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(publish.session(self.home, 2024, False), ("owner", "new"))
            self.assertEqual(json.loads(path.read_text())["token"], "rotated")
            self.assertEqual(req.call_args.args[0], publish.REFRESH)
            count = req.call_count
            with self.assertRaises(ValueError):
                publish.session(self.home, 2023, False)
            self.assertEqual(req.call_count, count)

    def test_transport_never_follows_redirects_or_forwards_auth_to_site(self):
        with patch.object(publish, "HTTPSConnection") as con:
            con.return_value.getresponse.return_value.status = 307
            with self.assertRaises(ValueError):
                publish.request(publish.DB, "/v1/documents", bearer="access")
            self.assertEqual(con.return_value.request.call_count, 1)
            with self.assertRaises(ValueError):
                publish.request(publish.SITE, "/", bearer="access")
            self.assertEqual(con.return_value.request.call_count, 1)

    def test_confirmed_submission_keeps_private_fields_local(self):
        state = {}
        def mock(host, path, method, data, bearer):
            self.assertEqual(host, publish.DB)
            self.assertEqual(bearer, "TEMPORARY_AUTH")
            if method == "GET":
                return state.get(path)
            self.assertEqual(method, "POST")
            self.assertNotIn(self.report["participant"], json.dumps(data))
            self.assertNotIn(self.report["checksum"], json.dumps(data))
            for item in data["writes"]:
                record = item.get("update")
                if record:
                    state["/v1/" + record["name"]] = dict(record, updateTime="2024-10-01T00:00:00Z")
                else:
                    state.pop("/v1/" + item["delete"])
            return {}
        with patch.object(publish, "request", side_effect=mock), \
                patch.object(publish, "session", return_value=("owner", "TEMPORARY_AUTH")):
            out = self.invoke("--publish", str(self.path), "--name", "Rook", "--confirm")
            self.assertNotIn("TEMPORARY_AUTH", out)
            self.assertNotIn(self.report["participant"], out)
            self.assertNotIn(self.report["checksum"], out)
            self.assertEqual(len(state), 4)
            public_path = next(k for k in state if "/scores/" in k)
            score_id = public_path.rsplit("/", 1)[1]
            self.assertRegex(score_id, r"^[a-f0-9]{32}$")
            url = "https://rook.build/wrapped/?year=2024&id=" + score_id
            self.assertTrue(out.rstrip().endswith(url))
            score = state[public_path]["fields"]
            self.assertEqual(set(score), {"anonymous", "name", "nameKey", "through", "tokens"})
            self.assertEqual(score["nameKey"], {"stringValue": "rook"})
            out = self.invoke("--publish", str(self.path), "--anonymous", "--confirm")
            self.assertTrue(out.rstrip().endswith(url))
            self.assertIn("keeps the same public link", out)
            self.assertEqual(len(state), 4)
            self.assertNotIn("?year=", self.invoke("--withdraw", "2024", "--confirm"))
            self.assertEqual(state, {})
