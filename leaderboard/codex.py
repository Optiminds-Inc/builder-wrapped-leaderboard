"""Count local Codex rollout usage, retaining no prompts or response content.

Protocol: https://github.com/openai/codex/blob/main/codex-rs/protocol/src/protocol.rs
"""

import json
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path


def _stamp(value):
    if not isinstance(value, str) or "T" not in value:
        raise ValueError
    stamp = datetime.fromisoformat(value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else ""))
    if stamp.tzinfo is None:
        raise ValueError
    return stamp.astimezone(timezone.utc)


def _id(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError
    return value


def _number(value):
    if type(value) is not int or not 0 <= value <= 2**53 - 1:
        raise ValueError
    return value


def _tokens(usage, *, estimate=False):
    inputs, outputs = _number(usage["input_tokens"]), _number(usage["output_tokens"])
    if (_number(usage.get("cached_input_tokens", 0)) > inputs
            or _number(usage.get("reasoning_output_tokens", 0)) > outputs):
        raise ValueError
    total = _number(usage.get("total_tokens", inputs + outputs))
    if total != inputs + outputs:
        # Codex fills context-window estimates with a total and zero components.
        if estimate and inputs == outputs == 0:
            return 0
        raise ValueError
    return total


def _events(path):
    session = fork_start = None
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            row = json.loads(line)
            data = row.get("payload")
            if row.get("type") == "session_meta":
                session = _id(data["id"])
                fork_start = None
                if data.get("forked_from_id") or data.get("parent_thread_id") or data.get("history_base"):
                    if data.get("timestamp"):
                        fork_start = _stamp(data["timestamp"])
                continue
            if row.get("type") != "event_msg":
                continue
            kind = data.get("type")
            if kind not in ("raw_response_completed", "token_count"):
                continue
            if kind == "token_count" and data["info"] is None:
                continue  # Rate limit notification, no usage.
            if kind == "raw_response_completed" and data["token_usage"] is None:
                continue
            stamp = _stamp(row["timestamp"])
            if fork_start and stamp < fork_start:
                continue
            response = cumulative = None
            if kind == "raw_response_completed":
                response = _id(data["response_id"])
                count = _tokens(data["token_usage"])
            else:
                info = data["info"]
                count = _tokens(info["last_token_usage"], estimate=True)
                cumulative = _number(info["total_token_usage"]["total_tokens"])
                if cumulative < count:
                    raise ValueError
            if count:
                yield _id(session), stamp, response, cumulative, count


def collect(paths: list[Path], year: int, through: date) -> tuple[int, int]:
    """Return (tokens, events) through the given UTC day, counting each session once."""
    try:
        if type(year) is not int or type(through) is not date or through.year != year:
            raise ValueError
        raw = {}
        covered = set()
        counters = defaultdict(dict)
        for path in paths:
            for session, stamp, response, cumulative, count in _events(path):
                day = stamp.date()
                if day > through:
                    continue
                if response is not None:
                    # The same completion may appear again in a fork or export.
                    covered.add((session, day))
                    if response in raw and raw[response][1] != count:
                        raise ValueError
                    raw[response] = min(raw.get(response, (day, count)), (day, count))
                else:
                    if counters[session].setdefault((stamp, cumulative), count) != count:
                        raise ValueError
        total = events = 0
        for day, count in raw.values():
            if day.year == year:
                total += count
                events += 1
        for session, rows in counters.items():
            previous = last = None
            # Earlier rows establish a baseline for a replay across New Year.
            for (stamp, cumulative), count in sorted(rows.items()):
                if cumulative == previous:
                    if count != last:
                        raise ValueError
                    continue
                # A fresh run can reset the counter. Other decreases are ambiguous.
                if previous is not None and cumulative < previous and cumulative != count:
                    raise ValueError
                previous, last = cumulative, count
                day = stamp.date()
                # Prefer exact response IDs over replayable counters for the same day.
                if day.year == year and (session, day) not in covered:
                    total += count
                    events += 1
        return _number(total), events
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        raise ValueError("Cannot read unambiguous Codex usage. Check the local rollout files.") from None
