"""Optional personal activity evidence and private, partial Cursor counts."""

from contextlib import closing
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import warnings

from .turns import codex_turn_days


def _warn(source):
    warnings.warn(f"Could not read {source} activity metadata. Some days may be missing.",
                  RuntimeWarning, stacklevel=2)


def _iso_day(value):
    if isinstance(value, str):
        try:
            day = date.fromisoformat(value)
            if day.isoformat() == value:
                return day
        except ValueError:
            pass
    return None


def _instant(value, scale, now):
    """Convert a known Unix unit or an explicitly zoned ISO timestamp to UTC."""
    try:
        if scale and type(value) is int:
            stamp = datetime.fromtimestamp(value / scale, timezone.utc)
        elif not scale and isinstance(value, str):
            stamp = datetime.fromisoformat(value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else ""))
            if stamp.tzinfo is None:
                return None
            stamp = stamp.astimezone(timezone.utc)
        else:
            return None
        if stamp <= now:
            return stamp.date()
    except (ValueError, OverflowError, OSError):
        pass
    return None


def _metadata(path, fields, source):
    """Project only explicit metadata fields, ignoring malformed history entries."""
    if path.is_symlink() or not path.is_file():
        return
    try:
        with path.open("rb") as stream:
            for line in stream:
                try:
                    record = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if isinstance(record, dict):
                    yield tuple(record.get(key) for key in fields)
    except OSError:
        _warn(source)


def _claude_days(root, now):
    for ts, in _metadata(root / "history.jsonl", ("timestamp",), "Claude history"):
        yield _instant(ts, 1000, now)

    cache = root / "stats-cache.json"
    if cache.is_file() and not cache.is_symlink():
        try:
            with cache.open("rb") as stream:
                stats = json.load(stream)
            records = stats.get("dailyActivity") if isinstance(stats, dict) else None
            if isinstance(records, list):
                for item in records:
                    if isinstance(item, dict) and any(
                        type(item.get(k)) is int and item[k] > 0 for k in ("sessionCount", "messageCount")
                    ):
                        # Calendar date as recorded. No timezone is provided for these aggregates.
                        yield _iso_day(item.get("date"))
        except (OSError, ValueError, RecursionError):
            _warn("Claude daily stats")

    projects = root / "projects"
    if not projects.is_dir() or projects.is_symlink():
        return
    fields = ("timestamp", "hookEvent", "event")
    for path in projects.glob("*/*/skill-injections.jsonl"):
        if path.parent.is_symlink() or path.parent.parent.is_symlink():
            continue
        for ts, hook, event in _metadata(path, fields, "Claude hooks"):
            if hook == "UserPromptSubmit" and event == "prompt-skill-injection":
                yield _instant(ts, None, now)


def _rows(path, source, table, query):
    if path.is_symlink() or not path.is_file():
        return
    try:
        # Avoid creating any WAL or shared-memory files in another application's profile.
        suffix = "?mode=ro&immutable=1"
        wal = path.with_name(path.name + "-wal")
        if wal.is_file() and wal.stat().st_size:
            if path.with_name(path.name + "-shm").is_file():
                suffix = "?mode=ro"
            else:
                _warn(source)
        with closing(sqlite3.connect(path.absolute().as_uri() + suffix, uri=True, timeout=1)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                _warn(source)
                return
            yield from db.execute(query)
    except (OSError, sqlite3.Error):
        _warn(source)


def _codex_days(root, now):
    yield from codex_turn_days(root, now)
    for ts, in _metadata(root / "history.jsonl", ("ts",), "Codex history"):
        yield _instant(ts, 1, now)
    for path in root.glob("state_*.sqlite"):
        if re.fullmatch(r"state_[0-9]+\.sqlite", path.name):
            for ts, in _rows(path, "Codex threads", "threads", """
                SELECT DISTINCT created_at FROM threads
                WHERE source IN ('cli','vscode') AND length(trim(first_user_message)) > 0
            """):
                yield _instant(ts, 1, now)


def _cursor_days(path, now, events=None):
    # Project only metadata in the same indexed scan. The default path never
    # asks SQLite for identifiers or token counters.
    sides = {1: set(), 2: set()}
    extra = "" if events is None else ",'$.usageUuid','$.tokenCount.inputTokens','$.tokenCount.outputTokens'"
    pending = []
    for row, in _rows(path, "Cursor", "cursorDiskKV", f"""
        SELECT CASE WHEN json_valid(value) THEN json_extract(value,'$.type','$.createdAt'{extra}) END
        FROM cursorDiskKV WHERE key GLOB 'bubbleId:*'
    """):
        if not isinstance(row, str) or len(row) > 512:
            continue
        try:
            side, ts, *usage = json.loads(row)
        except (ValueError, TypeError, RecursionError):
            continue
        if type(side) is not int or side not in sides:
            continue
        day = _instant(ts, None, now)
        if day is None:
            continue
        sides[side].add(day)
        if side != 2 or not usage:
            continue
        key, inputs, outputs = usage
        if (isinstance(key, str) and 0 < len(key) <= 128 and key.strip()
                and type(inputs) is int and type(outputs) is int
                and inputs > 0 and outputs > 0 and inputs + outputs <= 2**53 - 1):
            pending.append((key.strip(), (day, inputs, outputs)))
    paired = sides[1] & sides[2]
    for key, record in pending:
        # Keep conflicting IDs excluded even if a third copy matches the first.
        if record[0] not in paired or events.setdefault(key, record) != record:
            events[key] = None
    return paired


def collect_activity(year: int, through: str, *, cursor_partial=None) -> set[str]:
    """Collect activity dates. An optional empty mapping receives private Cursor
    input/output subtotals by date, never an increment to the ranked score.
    """
    end = _iso_day(through)
    if type(year) is not int or not end or end.year != year:
        raise ValueError("Invalid activity scan date.")
    now = datetime.now(timezone.utc)
    end = min(end, now.date())
    home = Path.home()
    days = set()
    for root, read in ((home / ".claude", _claude_days),
                       (Path(os.environ.get("CODEX_HOME") or home / ".codex"), _codex_days)):
        if root.is_dir() and not root.is_symlink():
            days.update(read(root, now))
    config = [home / "Library/Application Support", Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")]
    if os.environ.get("APPDATA"):
        config.append(Path(os.environ["APPDATA"]))
    events = {} if cursor_partial is not None else None
    for base in set(config):
        path = base / "Cursor/User/globalStorage/state.vscdb"
        if path.is_file() and not any(p.is_symlink() for p in path.parents):
            days.update(_cursor_days(path, now, events))
    if events is not None:
        for record in events.values():
            if record is None:
                continue
            day, inputs, outputs = record
            if day.year == year and day <= end:
                iso = day.isoformat()
                cursor_partial[iso] = cursor_partial.get(iso, 0) + inputs + outputs
    return {day.isoformat() for day in days if day and day.year == year and day <= end}
