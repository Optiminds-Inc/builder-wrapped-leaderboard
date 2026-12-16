"""Compare a validated personal scan locally against the public token totals."""

import re
from urllib.parse import urlencode

from . import publish
from .personal import MAX_COUNT, today, validate
from .remote import DOCUMENTS


def _scores(year):
    # Every visitor for a given year fetches the same public pages. Filtering on
    # the server would reveal the user's own score in the query.
    path = f"/v1/{DOCUMENTS}/wrappedYears/{year}/scores"
    query = {"pageSize": 75, "mask.fieldPaths": "tokens"}
    seen = set()
    while True:
        page = publish.request(publish.DB, path + "?" + urlencode(query))
        if not isinstance(page, dict) or set(page) - {"documents", "nextPageToken"}:
            raise ValueError("Unexpected leaderboard response. Retry the rank check.")
        documents = page.get("documents", [])
        if not isinstance(documents, list) or len(documents) > query["pageSize"]:
            raise ValueError("Invalid leaderboard page. Retry the rank check.")
        for document in documents:
            try:
                raw = document["fields"]["tokens"]["integerValue"]
            except (KeyError, TypeError):
                raise ValueError("Missing public token total.") from None
            if not isinstance(raw, str) or not re.fullmatch(r"[1-9][0-9]{0,15}", raw) or int(raw) > MAX_COUNT:
                raise ValueError("Invalid public token total.")
            yield int(raw)
        cursor = page.get("nextPageToken", "")
        if cursor == "":
            return
        if not isinstance(cursor, str) or len(cursor) > 4096 or cursor in seen:
            raise ValueError("Invalid leaderboard pagination. Retry the rank check.")
        seen.add(cursor)
        query["pageToken"] = cursor


def show_rank(report):
    year = report.get("year") if isinstance(report, dict) else None
    if type(year) is not int or not 2020 <= year <= today().year:
        raise ValueError("Invalid report year.")
    validate(report, year)
    count, rank = 0, 1
    for score in _scores(year):
        count += 1
        if score > report["tokens"]:
            rank += 1
    label = "score" if count == 1 else "scores"
    print(f"Private preview · {report['tokens']:,} tokens through {report['through']} UTC")
    print(f"Projected rank #{rank:,} against {count:,} public {label}. Nothing was submitted.")
