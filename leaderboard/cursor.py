"""Read a single person's Cursor Dashboard → Usage → Export CSV files locally.

Cursor's Total Tokens includes cache reads. Count the total once per event,
irrespective of whether the event was included in the plan or billed separately.
https://forum.cursor.com/t/sudden-change-in-token-cache-usage-after-subscription-renewal/173529
"""

import csv
import re
from datetime import date, datetime, timezone
from pathlib import Path


_PARTS = {"Input (w/ Cache Write)", "Input (w/o Cache Write)", "Cache Read", "Output Tokens"}
_REQUIRED = {"Date", "Total Tokens"}
# Personal export versions vary. Reject unfamiliar columns, including User on
# team exports, instead of silently crediting someone else's events.
_COLUMNS = _PARTS | _REQUIRED | {
    "Model", "Kind", "Max Mode", "Cloud Agent ID", "Automation ID", "Cost", "Cost to you",
}
_LIMIT = 2**53 - 1
_ERROR = "Use unmodified, consistent personal Cursor usage CSV exports from one account."


def _timestamp(value: str) -> datetime:
    match = re.fullmatch(
        r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})"
        r"(?:\.([0-9]{1,6}))?(Z|[+-][0-9]{2}:[0-5][0-9])", value,
    )
    if not match:
        raise ValueError
    # Normalize Z and fractional precision for Python 3.10.
    stamp, fraction, offset = match.groups()
    iso = stamp + "." + (fraction or "").ljust(6, "0") + offset.replace("Z", "+00:00")
    return datetime.fromisoformat(iso).astimezone(timezone.utc)


def _count(value: str) -> int:
    if not re.fullmatch(r"[0-9]{1,16}", value) or int(value) > _LIMIT:
        raise ValueError
    return int(value)


def collect(paths: list[Path], year: int, through: date, *, on_event=None) -> tuple[int, int]:
    """Return total tokens and unique positive-usage events through the UTC date."""
    events = {}
    source_has_model = None
    try:
        if type(year) is not int or type(through) is not date or through.year != year:
            raise ValueError
        for path in paths:
            with path.open(encoding="utf-8-sig", newline="") as source:
                rows = csv.reader(source, strict=True)
                header = [field.strip() for field in next(rows, [])]
                fields = set(header)
                if len(header) != len(fields) or not _REQUIRED <= fields <= _COLUMNS:
                    raise ValueError
                # Mixed keys can count the same request once with a model
                # and once without one. Require consistent event identity.
                if source_has_model is not None and source_has_model != ("Model" in fields):
                    raise ValueError
                source_has_model = "Model" in fields
                parts = _PARTS & fields
                for row in rows:
                    if not row:
                        continue
                    event = dict(zip(header, (value.strip() for value in row), strict=True))
                    stamp = _timestamp(event["Date"])
                    if stamp.year != year or stamp.date() > through:
                        continue
                    tokens = _count(event["Total Tokens"])
                    subtotal = sum(_count(event[key]) for key in parts)
                    if subtotal > tokens or (parts == _PARTS and subtotal != tokens):
                        raise ValueError
                    # No stable event ID in these CSVs. Collapse overlapping
                    # exports, but never guess between conflicting totals.
                    model = event.get("Model", "")
                    if source_has_model and not model and tokens:
                        raise ValueError
                    key = (stamp, model)
                    if events.setdefault(key, tokens) != tokens:
                        raise ValueError
        total = sum(events.values())
        if total > _LIMIT:
            raise ValueError
        if on_event:
            for (stamp, model), value in events.items():
                if value:
                    on_event(stamp.date(), value, model or None)
        return total, sum(value > 0 for value in events.values())
    except (OSError, csv.Error, ValueError, OverflowError, AttributeError, TypeError):
        raise ValueError(_ERROR) from None
