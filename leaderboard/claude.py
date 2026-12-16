"""Count Claude Code assistant messages from local personal JSONL exports.

https://platform.claude.com/docs/en/build-with-claude/prompt-caching
https://platform.claude.com/docs/en/build-with-claude/streaming
"""

import json
from datetime import date, datetime, timezone
from pathlib import Path


def _count(value):
    if type(value) is not int or not 0 <= value <= 2**53 - 1:
        raise ValueError
    return value


def _usage(data):
    # The duration breakdown describes the same writes as the top-level count.
    created = _count(data.get("cache_creation_input_tokens", 0))
    if data.get("cache_creation") is not None:
        breakdown = data["cache_creation"]
        writes = sum(_count(breakdown.get(k, 0))
                     for k in ("ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"))
        if "cache_creation_input_tokens" in data and writes != created:
            raise ValueError
        created = writes
    return (_count(data["input_tokens"]), created, _count(data.get("cache_read_input_tokens", 0)),
            _count(data["output_tokens"]))


def _events(path):
    with path.open(encoding="utf-8") as source:
        for line in source:
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("type") != "assistant":
                continue
            message = record["message"]
            if "usage" not in message or message.get("model") == "<synthetic>":
                continue
            counts = _usage(message["usage"])
            if not any(counts):
                continue
            stamp = datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                raise ValueError
            mid, rid = message["id"], record.get("requestId")
            if not isinstance(mid, str) or not mid.strip():
                raise ValueError
            if rid is not None and (not isinstance(rid, str) or not rid.strip()):
                raise ValueError
            yield mid, rid, stamp.astimezone(timezone.utc).date(), counts


def collect(paths: list[Path], year: int, through: date) -> tuple[int, int]:
    """Return tokens and unique messages through the cutoff, inclusive in UTC."""
    try:
        if type(year) is not int or type(through) is not date or through.year != year:
            raise ValueError
        messages = {}
        for path in paths:
            for mid, rid, day, counts in _events(path):
                if day > through:
                    continue
                if mid in messages:
                    previous_id, first, old = messages[mid]
                    if previous_id and rid and previous_id != rid:
                        raise ValueError
                    rid = rid or previous_id
                    day = min(first, day)
                    # Cumulative snapshots may be replayed in any order. Only
                    # accept totals observed together in one actual snapshot.
                    largest = tuple(map(max, old, counts))
                    if largest != old and largest != counts:
                        raise ValueError
                    counts = largest
                messages[mid] = rid, day, counts
        totals = [sum(counts) for _, day, counts in messages.values() if day.year == year]
        return _count(sum(totals)), len(totals)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        raise ValueError("Cannot read unambiguous Claude Code usage. Check the local JSONL files.") from None
