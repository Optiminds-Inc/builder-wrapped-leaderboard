"""Exercise the real loopback API with isolated profiles, a temporary DB and synthetic usage."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener

from leaderboard.personal import make_report


TODAY = datetime.now(timezone.utc).date()
YEAR = TODAY.year - 1  # A completed year keeps all date windows valid even in January.
THROUGH = date(YEAR, 12, 31)
ANONYMOUS = {"year": YEAR, "visibility": "anonymous", "consent": True, "personal": True}
NAMED = dict(ANONYMOUS, visibility="named", name="Rook")


def browser():
    # Never route test traffic through a system proxy.
    return build_opener(ProxyHandler({}), HTTPCookieProcessor())


class BoardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "test.db"
        self.me = browser()
        self.start_server()

    @property
    def cli(self):
        return [sys.executable, "-m", "leaderboard", "--db", str(self.db)]

    def start_server(self):
        self.server = subprocess.Popen(
            [*self.cli, "--port", "0"], stdout=subprocess.PIPE, text=True,
        )
        self.addCleanup(self.stop_server, self.server)
        url = self.server.stdout.readline().strip()
        self.assertRegex(url, r"^http://127\.0\.0\.1:\d+/?$")
        self.url = url.rstrip("/") + "/api/board"

    @staticmethod
    def stop_server(server):
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=5)
        server.stdout.close()

    def leaders(self):
        return subprocess.check_output([*self.cli, "--top", str(YEAR)], text=True, timeout=5)

    def report(self, profile=1, tokens=12345, through=THROUGH):
        home = self.db.parent / f"profile-{profile}"
        return make_report(through.year, through, tokens, home)

    def request(self, method="GET", body=None, *, who=None, year=YEAR,
                status=200, headers=None):
        url = self.url + (f"?year={year}" if method == "GET" else "")
        data = json.dumps(body).encode() if body is not None else None
        req = Request(url, data, {"Content-Type": "application/json", **(headers or {})}, method=method)
        try:
            response = (who or self.me).open(req, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            result = json.load(response)
            self.assertEqual(response.status, status, result)
            cookie = response.headers.get("Set-Cookie", "")
            if cookie:
                self.assertEqual((method, status), ("POST", 200))
                self.assertIn("httponly", cookie.lower())
                self.assertIn("samesite=strict", cookie.lower())
        if status >= 400:
            self.assertEqual(set(result), {"error"})
            self.assertIsInstance(result["error"], str)
            return
        self.assertEqual(result["year"], body["year"] if body else year)
        self.assertEqual(set(result), {"year", "entries"})
        for row in result["entries"]:
            self.assertEqual(set(row), {"name", "tokens", "rank", "mine", "anonymous", "through"})
            self.assertEqual(date.fromisoformat(row["through"]).year, result["year"])
        return result["entries"]

    def test_scan_exports_only_the_personal_report_and_does_not_join(self):
        home = self.db.parent
        csv = home / "private.csv"
        csv.write_text(f"Date,Model,Total Tokens\n{YEAR}-03-01T01:00:00Z,secret,222\n")
        out = home / "report.json"
        args = [*self.cli, "--scan", "--cursor", str(csv), "--year", str(YEAR)]
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
        subprocess.check_output(args, env=env, timeout=5)
        self.assertFalse(list(home.rglob("profile.key")))
        subprocess.check_output([*args, "--out", str(out)], env=env, timeout=5)
        report = json.loads(out.read_text())
        self.assertEqual(set(report), {"format", "year", "through", "participant", "tokens", "checksum"})
        self.assertEqual(report["tokens"], 222)
        self.assertNotIn("secret", out.read_text())
        self.assertEqual(self.request(), [])
        [row] = self.request("POST", dict(ANONYMOUS, report=report))
        self.assertEqual(row["tokens"], 222)

    def test_manual_scores_and_missing_or_invalid_consent_are_rejected(self):
        join = dict(ANONYMOUS, report=self.report())
        for bad in (
            ANONYMOUS, dict(ANONYMOUS, tokens=50000),
            {k: v for k, v in join.items() if k != "consent"},
            {k: v for k, v in join.items() if k != "personal"},
            dict(join, consent=False), dict(join, consent=1),
            dict(join, personal=False), dict(join, personal=1),
            dict(join, tokens=12345), dict(join, tokens=999999),
            dict(join, name="Unwanted"), dict(join, prompt="Private"),
            dict(join, visibility="named"), dict(join, visibility="private"),
            dict(join, visibility="named", name="Anon-12345678"),
        ):
            with self.subTest(body=bad):
                self.request("POST", bad, status=400)
        self.assertEqual(self.request(), [])
        [entry] = self.request("POST", join)
        self.request("POST", dict(ANONYMOUS, tokens=999999), status=400)
        self.assertEqual(self.request(), [entry])

    def test_report_edits_and_mismatched_years_do_not_replace_a_valid_score(self):
        report = self.report(through=date(YEAR, 5, 4))
        [initial] = self.request("POST", dict(ANONYMOUS, report=report))
        for bad in (
            None, {}, dict(report, tokens=12346), dict(report, tokens=True),
            dict(report, checksum="f" * 64), dict(report, format="old"),
            dict(report, participant=self.report(profile=2)["participant"]),
            dict(report, through=f"{YEAR}-05-05"), dict(report, through="invalid"),
            dict(report, through=f"{YEAR - 1}-12-31"), dict(report, email="private"),
        ):
            with self.subTest(report=bad):
                self.request("POST", dict(ANONYMOUS, report=bad), status=400)
        self.request("POST", dict(ANONYMOUS, year=YEAR - 1, report=report), status=400)
        self.assertEqual(self.request(year=YEAR - 1), [])
        self.assertEqual(self.request(), [initial])
        with self.assertRaises(ValueError):
            self.report(through=TODAY + timedelta(days=1))

    def test_one_entry_per_browser_and_profile_per_year(self):
        join = dict(ANONYMOUS, report=self.report())
        [mine] = self.request("POST", join)
        self.assertEqual(self.request("POST", join), [mine])
        self.request("POST", join, who=browser(), status=409)
        self.request("POST", dict(ANONYMOUS, report=self.report(tokens=24000)), who=browser(), status=409)
        self.request("POST", dict(ANONYMOUS, report=self.report(profile=2)), status=409)
        self.assertEqual(self.request(), [mine])

    def test_fresh_scan_replaces_previous_total_and_preserves_alias(self):
        older = dict(ANONYMOUS, report=self.report(through=date(YEAR, 2, 28)))
        [old] = self.request("POST", older)
        self.request("POST", dict(NAMED, report=self.report(profile=2, tokens=22000,
                                                             through=date(YEAR, 4, 1))), who=browser())
        latest = dict(ANONYMOUS, report=self.report(tokens=30000))
        [mine, other] = self.request("POST", latest)
        self.assertEqual(mine, dict(old, rank=1, tokens=30000, through=THROUGH.isoformat()))
        self.assertEqual(other["through"], f"{YEAR}-04-01")
        self.assertEqual(other["rank"], 2)
        self.request("POST", older, status=409)
        self.assertEqual(self.request(), [mine, other])

    def test_cross_origin_writes_and_non_json_are_rejected(self):
        foreign = {"Origin": "https://example.invalid"}
        join = dict(ANONYMOUS, report=self.report())
        self.request("POST", join, headers=foreign, status=403)
        self.request("POST", join, headers={"Content-Type": "text/plain"}, status=415)
        self.request("POST", join)
        self.request("DELETE", {"year": YEAR}, headers=foreign, status=403)
        self.assertTrue(self.request()[0]["mine"])

    def test_only_owner_can_change_visibility_and_withdraw(self):
        first = self.request("POST", dict(NAMED, report=self.report()))
        self.assertEqual(first, [{"rank": 1, "tokens": 12345, "mine": True,
                                  "anonymous": False, "name": "Rook", "through": THROUGH.isoformat()}])
        self.request("POST", dict(NAMED, name="rook", report=self.report(2)), who=browser(), status=409)
        self.request("POST", ANONYMOUS, who=browser(), status=400)
        [entry] = self.request("POST", ANONYMOUS)
        self.assertTrue(entry["anonymous"])
        self.assertRegex(entry["name"], r"^Anon-[0-9A-F]{8}$")
        self.assertEqual(entry["tokens"], 12345)
        [public] = self.request(who=browser())
        self.assertEqual(public, dict(entry, mine=False))
        self.request("DELETE", {"year": YEAR}, who=browser())
        self.assertEqual(self.request(), [entry])
        self.assertEqual(self.request("POST", NAMED), first)
        self.assertEqual(self.request("DELETE", {"year": YEAR}), [])
        self.assertEqual(self.request(who=browser()), [])

    def test_year_and_ownership_survive_restart(self):
        current_report = self.report()
        past_report = self.report(through=date(YEAR - 1, 12, 31))
        self.assertNotEqual(current_report["participant"], past_report["participant"])
        [current] = self.request("POST", dict(ANONYMOUS, report=current_report))
        [past] = self.request("POST", dict(ANONYMOUS, year=YEAR - 1, report=past_report))
        self.stop_server(self.server)
        self.start_server()
        self.assertEqual(self.request(), [current])
        self.assertEqual(self.request(year=YEAR - 1), [past])
        self.assertEqual(self.request("DELETE", {"year": YEAR}), [])
        self.assertEqual(self.request(year=YEAR - 1), [past])

    def test_legacy_self_reports_never_qualify(self):
        self.stop_server(self.server)
        self.db = self.db.with_name("legacy.db")
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("""CREATE TABLE entries (
                year INTEGER, owner TEXT, name TEXT, name_key TEXT, anonymous INTEGER,
                tokens INTEGER, PRIMARY KEY (year, owner), UNIQUE (year, name_key))""")
            db.execute("INSERT INTO entries VALUES (?, 'old', 'Fake', 'fake', 0, 999999)", (YEAR,))
        self.start_server()
        self.assertEqual(self.request(), [])
        self.assertIn("No entries", self.leaders())
        [scanned] = self.request("POST", dict(NAMED, report=self.report()))
        self.assertEqual(scanned["rank"], 1)
        self.assertNotIn("Fake", self.leaders())

    def test_shared_first_place_cli_and_reranking_after_withdrawal(self):
        self.assertIn("No entries", self.leaders())
        for actor, name, tokens in ((2, "Ari", 12345), (3, "Bo", 8000)):
            self.request("POST", dict(NAMED, name=name, report=self.report(actor, tokens)), who=browser())
        board = self.request("POST", dict(ANONYMOUS, report=self.report()))
        self.assertEqual([e["rank"] for e in board], [1, 1, 3])
        [mine] = [e for e in board if e["mine"]]
        output = self.leaders()
        self.assertIn(mine["name"], output)
        self.assertIn("Ari", output)
        self.assertNotIn("Bo", output)
        self.assertIn("12345", output.replace(",", ""))
        updated = self.request("DELETE", {"year": YEAR})
        self.assertEqual([e["tokens"] for e in updated], [12345, 8000])
        self.assertEqual([e["rank"] for e in updated], [1, 2])
        self.assertNotIn(mine["name"], self.leaders())
