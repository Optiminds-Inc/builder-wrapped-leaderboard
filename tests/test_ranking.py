"""Synthetic leaderboard pages only. All network access is mocked."""

from contextlib import redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch
from urllib.parse import urlencode

from leaderboard import publish, ranking
from leaderboard.personal import MAX_COUNT, make_report
from leaderboard.remote import DOCUMENTS


def page(*totals, cursor=""):
    return {"documents": [{"fields": {"tokens": {"integerValue": n}}} for n in totals],
            "nextPageToken": cursor}


class RankPreview(unittest.TestCase):
    def setUp(self):
        with TemporaryDirectory() as tmp:
            self.report = make_report(2024, date(2024, 9, 30), 54321, Path(tmp))
        self.out = StringIO()
        network = patch.object(publish, "request")
        self.request = network.start()
        self.addCleanup(network.stop)

    def run_preview(self):
        with redirect_stdout(self.out):
            ranking.show_rank(self.report)
        return self.out.getvalue()

    def test_private_tied_rank_across_pages(self):
        cursor = "next+/=&?more"
        self.request.side_effect = [page("54321", "5", "60000", cursor=cursor),
                                    page("54321", "60000", "60000")]
        result = self.run_preview()
        self.assertIn("Projected rank #4 against 6 public scores", result)
        self.assertIn("54,321 tokens through 2024-09-30 UTC", result)
        self.assertNotIn(self.report["participant"], result)
        path = f"/v1/{DOCUMENTS}/wrappedYears/2024/scores?pageSize=75&mask.fieldPaths=tokens"
        self.assertEqual(self.request.call_args_list, [
            call(publish.DB, path), call(publish.DB, path + "&" + urlencode({"pageToken": cursor}))
        ])

    def test_empty_board_and_identical_public_score(self):
        self.request.side_effect = [{}, page("54321")]
        self.assertIn("Projected rank #1 against 0 public scores", self.run_preview())
        self.assertIn("Projected rank #1 against 1 public score.", self.run_preview())

    def test_invalid_score_never_contacts_service(self):
        self.report["tokens"] += 1
        with self.assertRaises(ValueError):
            self.run_preview()
        self.request.assert_not_called()

    def test_malformed_pages_do_not_print_partial_rank(self):
        for bad in [None, {"error": "bad"}, {"documents": {}}, {"documents": [{}]},
                    page("0"), page(10), page(True), page("1.5"), page(str(MAX_COUNT + 1)),
                    page(cursor=[]), page(cursor="repeated")]:
            with self.subTest(page=bad):
                self.request.side_effect = [page("20", cursor="repeated"), bad]
                with self.assertRaises(ValueError):
                    self.run_preview()
                self.assertEqual(self.out.getvalue(), "")
