"""Recover partial Claude Code daily input/output counts from a v2 summary."""

from collections import Counter
from datetime import date, datetime, timezone
import json
from pathlib import Path

_MAX = 2**53 - 1
_MAX_BYTES = 8 * 1024 * 1024


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _day(value):
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError
    return value


def _count(n):
    if type(n) is not int or not 0 <= n <= _MAX:
        raise ValueError
    return n


def _daily(stats):
    rows, usage = stats["dailyModelTokens"], stats["modelUsage"]
    if not isinstance(rows, list) or not rows or not isinstance(usage, dict) or not usage:
        raise ValueError
    daily = {}
    by_model = Counter()
    for row in rows:
        day, amounts = _day(row["date"]), row["tokensByModel"]
        if day in daily or not isinstance(amounts, dict):
            raise ValueError
        daily[day] = sum(_count(n) for n in amounts.values())
        by_model.update(amounts)

    # Validate the entire snapshot before clipping to the scan window. Agreement
    # only at the grand-total level could hide swapped or inconsistent counters.
    if by_model.keys() != usage.keys():
        raise ValueError
    for model, totals in usage.items():
        expected = _count(totals["inputTokens"]) + _count(totals["outputTokens"])
        if not model.strip() or expected != by_model[model]:
            raise ValueError
    _count(sum(daily.values()))
    return daily


def _cache_window(stats, daily, start, end):
    # There are no cache counts by day. Keep the two counters separate, even
    # when some dates have already been measured from authoritative records.
    first = stats["firstSessionDate"]
    if not isinstance(first, str):
        raise ValueError
    if len(first) > 10:
        if first[10] != "T":
            raise ValueError
        stamp = datetime.fromisoformat(first[:-1] + "+00:00" if first.endswith("Z") else first)
        if stamp.tzinfo is None:
            raise ValueError
        first = stamp.astimezone(timezone.utc).date().isoformat()
    first, last = _day(first), _day(stats["lastComputedDate"])
    if not start <= first <= min(daily) <= max(daily) <= last <= end:
        return {}
    usage = stats["modelUsage"].values()
    read = _count(sum(_count(m["cacheReadInputTokens"]) for m in usage))
    write = _count(sum(_count(m["cacheCreationInputTokens"]) for m in usage))
    _count(read + write + sum(daily.values()))
    return {"start": first, "end": last, "cacheRead": read, "cacheWrite": write}


def partial_usage(root: Path, year: int, through: str, measured: set[str], *,
                  models: dict[str, dict[str, int]] | None = None) -> tuple[dict[str, int], dict]:
    """Return validated daily input/output and a separate unallocated cache window.

    Pass measured dates for Claude Code alone. Dates retain Claude's calendar
    labels. The optional per-day raw model IDs are only for Summary.add to
    normalize. Never serialize them, or add cache totals to a particular day.
    """
    try:
        start = date(year, 1, 1).isoformat()
        if type(year) is not int or _day(through)[:4] != start[:4]:
            return {}, {}
        end = min(through, datetime.now(timezone.utc).date().isoformat())
        path = root / "stats-cache.json"
        if path.is_symlink() or root.is_symlink() or not path.is_file():
            return {}, {}
        with path.open("rb") as stream:
            raw = stream.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            return {}, {}
        stats = json.loads(raw, object_pairs_hook=_unique)
        if type(stats["version"]) is not int or stats["version"] != 2:
            return {}, {}
        daily = _daily(stats)
        result = {day: n for day, n in sorted(daily.items())
                  if n and start <= day <= end and day not in measured}
    except (KeyError, OSError, OverflowError, RecursionError, TypeError, ValueError):
        return {}, {}
    try:
        window = _cache_window(stats, daily, start, end)
    except (KeyError, OverflowError, TypeError, ValueError):
        window = {}
    if models is not None:
        for row in stats["dailyModelTokens"]:
            day = row["date"]
            if day in result:
                models[day] = {model: n for model, n in row["tokensByModel"].items() if n}
    return result, window
