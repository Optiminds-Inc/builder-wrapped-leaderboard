"""Count local Codex rollout usage, retaining no prompts or response content.

Protocol: https://github.com/openai/codex/blob/main/codex-rs/protocol/src/protocol.rs
"""

import json
from collections import defaultdict
from contextlib import contextmanager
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


def _model(data):
    value = data.get("model")
    return value.strip() if isinstance(value, str) and value.strip() else None


class _CompressedError(ValueError):
    """Safe to show without exposing a local path or transcript."""


def _zstd_lines(stream):
    try:
        from compression import zstd
        new_frame = zstd.ZstdDecompressor
    except ImportError:
        try:
            import zstandard as zstd
        except ImportError:
            raise _CompressedError(
                "Compressed Codex rollouts require Python 3.14+ with compression.zstd "
                "or the optional zstandard package."
            ) from None
        new_frame = zstd.ZstdDecompressor().decompressobj

    # Check EOF per frame. Some streaming readers accept a truncated last frame.
    # A line (even a UTF-8 character) can span multiple blocks or frames.
    invalid = "Corrupt or truncated Codex .jsonl.zst rollout."
    decoder = new_frame()
    line = bytearray()
    try:
        while chunk := stream.read(1024):
            while chunk:
                if decoder.eof:
                    decoder = new_frame()
                block = decoder.decompress(chunk)
                chunk = decoder.unused_data if decoder.eof else b""
                for part in block.splitlines(keepends=True):
                    line.extend(part)
                    if part.endswith(b"\n"):
                        yield line.decode("utf-8")
                        line.clear()
    except zstd.ZstdError:
        raise _CompressedError(invalid) from None
    if not decoder.eof:
        raise _CompressedError(invalid)
    if line:
        yield line.decode("utf-8")


@contextmanager
def _rollout(path):
    if path.suffix.lower() == ".zst":
        with path.open("rb") as stream:
            yield path.with_suffix(""), _zstd_lines(stream)
    else:
        with path.open(encoding="utf-8") as stream:
            yield path, stream


def _events(path):
    session = fork_start = inherited = model = None
    pinned = False
    with _rollout(path) as (rollout, stream):
        for line in stream:
            if not line.strip():
                continue
            row = json.loads(line)
            data = row.get("payload")
            if row.get("type") == "session_meta":
                owner = _id(data["id"])
                cutoff = None
                if data.get("forked_from_id") or data.get("parent_thread_id") or data.get("history_base"):
                    if data.get("timestamp"):
                        cutoff = _stamp(data["timestamp"])
                # Only a matching first fork header owns the entire rollout.
                # Replayed ancestor headers cannot change its identity or cutoff.
                if pinned:
                    continue
                pinned = (session is None and cutoff is not None
                          and rollout.name.startswith("rollout-") and rollout.stem.endswith("-" + owner))
                session, fork_start, inherited, model = owner, cutoff, None, _model(data)
                continue
            if row.get("type") == "turn_context":
                if fork_start:
                    try:
                        if _stamp(row.get("timestamp")) < fork_start:
                            continue
                    except (ValueError, OverflowError):
                        # No reliable way to attribute this context to the child.
                        model = None
                        continue
                model = _model(data) if isinstance(data, dict) else None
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
            response = cumulative = None
            event_model = _model(data)
            if kind == "raw_response_completed":
                response = _id(data["response_id"])
                count = _tokens(data["token_usage"])
                event_model = event_model or _model(data["token_usage"])
            else:
                info = data["info"]
                count = _tokens(info["last_token_usage"], estimate=True)
                event_model = event_model or _model(info) or _model(info["last_token_usage"])
                cumulative = _number(info["total_token_usage"]["total_tokens"])
                if cumulative < count:
                    raise ValueError
            if fork_start and stamp < fork_start:
                if count and response is None:
                    inherited = cumulative, count
                continue
            if count and response is None and inherited is not None:
                if inherited == (cumulative, count):
                    continue
                inherited = None
            if count:
                yield _id(session), stamp, response, cumulative, count, event_model or model


def collect(paths: list[Path], year: int, through: date, *, on_event=None) -> tuple[int, int]:
    """Return tokens and events, optionally reporting each counted UTC day, count and model."""
    try:
        if type(year) is not int or type(through) is not date or through.year != year:
            raise ValueError
        raw = {}
        covered = set()
        counters = defaultdict(dict)
        for path in paths:
            for session, stamp, response, cumulative, count, model in _events(path):
                day = stamp.date()
                if day > through:
                    continue
                if response is not None:
                    # The same completion may appear again in a fork or export.
                    covered.add((session, day))
                    old = raw.get(response)
                    if old is not None and old[1] != count:
                        raise ValueError
                    if old is None or stamp < old[0] or (stamp == old[0] and not old[2]):
                        raw[response] = stamp, count, model
                else:
                    key = stamp, cumulative
                    old = counters[session].get(key)
                    if old is not None and old[0] != count:
                        raise ValueError
                    if old is None or not old[1]:
                        counters[session][key] = count, model
        # Validate every session before publishing any part of the breakdown.
        pending = [] if on_event is not None else None
        total = events = 0
        for stamp, count, model in raw.values():
            day = stamp.date()
            if day.year == year:
                total += count
                events += 1
                if pending is not None:
                    pending.append((day, count, model))
        for session, rows in counters.items():
            previous = last = None
            # Earlier rows establish a baseline for a replay across New Year.
            for (stamp, cumulative), (count, model) in sorted(rows.items()):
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
                    if pending is not None:
                        pending.append((day, count, model))
        result = _number(total), events
    except _CompressedError:
        raise
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        raise ValueError("Cannot read unambiguous Codex usage. Check the local rollout files.") from None
    if pending is not None:
        for event in pending:
            on_event(*event)
    return result
