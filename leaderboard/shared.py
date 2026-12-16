"""Opt-in public aggregates. Never execute or upload a private card."""

from collections import Counter
from datetime import date
from html.parser import HTMLParser
import json
from pathlib import Path

from .insights import model_label
from .personal import LABELS, MAX_COUNT


TOOLS = frozenset(LABELS.values()) | {"DeepSeek"}
MAX_CARD = 512 * 1024
MAX_DETAILS = 14000
INVALID = "Choose a valid private HTML card from the same scan."


class _Card(HTMLParser):
    """Read only the single non-executable summary script emitted by insights.render."""

    summary = None
    collecting = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and attrs.get("id") == "summary":
            if self.summary is not None or attrs.get("type") != "application/json":
                raise ValueError(INVALID)
            self.summary = ""
            self.collecting = True

    def handle_data(self, text):
        if self.collecting:
            self.summary += text

    def handle_endtag(self, tag):
        if tag == "script":
            self.collecting = False


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError(INVALID)
    return obj


def _positive(value):
    return type(value) is int and 0 < value <= MAX_COUNT


def _known(key, label):
    if key == "tools":
        return label in TOOLS
    # Accept only exact, canonical names the scanner can produce. Model IDs,
    # endpoint paths, private deployment names and placeholders stay local.
    return label.isascii() and label != "Unknown" and model_label(label) == label


def _groups(key, rows, total, *, public=False):
    if not isinstance(rows, list) or not rows or (public and len(rows) > 4):
        raise ValueError(INVALID)
    known = Counter()
    seen = set()
    other = 0
    for row in rows:
        if not isinstance(row, list) or len(row) != 2:
            raise ValueError(INVALID)
        label, count = row
        if not isinstance(label, str) or not label or label in seen or not _positive(count):
            raise ValueError(INVALID)
        seen.add(label)
        if _known(key, label):
            known[label] = count
        elif public and label != "Other":
            raise ValueError(INVALID)
        else:
            other += count
    if sum(known.values()) + other != total:
        raise ValueError("Tool and model totals must each match the scan.")
    if public:
        return rows
    if len(known) + bool(other) > 4:
        top = known.most_common(3)
        groups = top + [("Other", total - sum(count for _, count in top))]
    else:
        if other:
            known["Other"] = other
        groups = known.most_common()
    return [list(pair) for pair in groups]


def _utc_date(day, through):
    try:
        stamp = date.fromisoformat(day)
    except (ValueError, TypeError):
        raise ValueError("Invalid UTC day in usage details.") from None
    if stamp.isoformat() != day or day[:4] != through[:4] or day > through:
        raise ValueError("Check daily counts and the UTC scan window.")
    return stamp


def _active_dates(active_only, days, through):
    """No date can be counted both as usage and as activity without usage."""
    seen = set(days)
    dates = []
    for day in active_only:
        stamp = _utc_date(day, through)
        if day in seen:
            raise ValueError("Activity-only dates must be unique and separate from token days.")
        seen.add(day)
        dates.append(stamp)
    return dates


def encode_details(details, report):
    """Validate again at the public write boundary, including direct sync callers."""
    if not isinstance(details, dict) or details.keys() - {"activeOnly"} != {"days", "tools", "models"}:
        raise ValueError(INVALID)
    days, total = details["days"], report["tokens"]
    if not isinstance(days, dict) or not 1 <= len(days) <= 366 or not _positive(total):
        raise ValueError(INVALID)
    for day, count in days.items():
        if _utc_date(day, report["through"]).year != report["year"] or not _positive(count):
            raise ValueError("Check daily counts and the UTC scan window.")
    if sum(days.values()) != total:
        raise ValueError("Daily counts must match the scan.")
    if "activeOnly" in details:
        dates = details["activeOnly"]
        if not isinstance(dates, list) or len(dates) + len(days) > 366:
            raise ValueError(INVALID)
        # These dates travel only as shade 6 in the opt-in activity strip.
        _active_dates(dates, days, report["through"])
    data = {"days": dict(sorted(days.items()))}
    for key in ("tools", "models"):
        data[key] = _groups(key, details[key], total, public=True)
    encoded = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    if len(encoded) > MAX_DETAILS:
        raise ValueError("The public summary is too large.")
    return encoded


def activity_strip(days, through, active_only=()):
    """Mirror card.js's inclusive quantiles, using only validated public days."""
    counts = sorted(days.values())
    cuts = [counts[(len(counts) - 1) * i // 5] for i in range(1, 5)]
    end = date.fromisoformat(through)
    start = date(end.year, 1, 1)
    levels = ["0"] * ((end - start).days + 1)
    for day, count in days.items():
        offset = (date.fromisoformat(day) - start).days
        levels[offset] = str(1 + sum(count >= cut for cut in cuts))
    for stamp in _active_dates(active_only, days, through):
        levels[(stamp - start).days] = "6"
    return "".join(levels)


def read_card(path: Path, report):
    """Extract a shareable summary without inheriting any local profile metadata."""
    path = path.expanduser()
    if path.suffix.lower() != ".html" or path.is_symlink() or not path.is_file():
        raise ValueError(INVALID)
    with path.open("rb") as stream:
        raw = stream.read(MAX_CARD + 1)
    if len(raw) > MAX_CARD:
        raise ValueError(INVALID)
    parser = _Card()
    try:
        parser.feed(raw.decode("utf-8"))
        parser.close()
        if not parser.summary or parser.collecting:
            raise ValueError(INVALID)
        summary = json.loads(parser.summary, object_pairs_hook=_unique)
    except (ValueError, RecursionError, AssertionError):
        raise ValueError(INVALID) from None
    if (not isinstance(summary, dict) or type(summary.get("year")) is not int
            or not _positive(summary.get("tokens"))
            or any(summary.get(key) != report[key] for key in ("year", "through", "tokens"))):
        raise ValueError("The card year, UTC cutoff and token total must match the scan.")
    details = {"days": summary.get("days")}
    if "activeOnly" in summary:
        details["activeOnly"] = summary["activeOnly"]
    for key in ("tools", "models"):
        details[key] = _groups(key, summary.get(key), report["tokens"])
    encode_details(details, report)
    return details
