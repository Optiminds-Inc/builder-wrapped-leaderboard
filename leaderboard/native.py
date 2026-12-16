"""Personal usage recorded by Kimi Code, Gemini CLI and OpenCode.

Keep only message keys, UTC dates, counts and optional model labels. See
docs/native.md for the file layouts and the upstream accounting rules.
"""

from contextlib import closing
from datetime import date, datetime, timezone
import json
import math
import os
from pathlib import Path
import sqlite3

from .personal import MAX_COUNT


_SUFFIXES = {"kimi": (".jsonl",), "gemini": (".json", ".jsonl"),
             "opencode": (".db", ".sqlite", ".sqlite3")}


def _directory(tool, root):
    # Never scan arbitrary JSON, settings, logs, configuration or databases.
    if tool == "opencode":
        yield root / "opencode.db"
    elif tool == "kimi":
        yield from root.rglob("wire.jsonl")
    else:
        for path in root.rglob("*.json*"):
            if path.name.startswith("session-") or (
                path.parent.parent.name == "chats" and path.suffix == ".jsonl"
            ):
                yield path


def _files(tool, root):
    root = root.expanduser()
    if root.is_symlink():
        return set()
    paths = _directory(tool, root) if root.is_dir() else [root]
    return {p.resolve() for p in paths
            if p.suffix.lower() in _SUFFIXES[tool] and not p.is_symlink() and p.is_file()}


def discover() -> dict[str, list[Path]]:
    """Look for known personal recording locations without reading their contents."""
    home = Path.home()
    gemini = Path(os.environ.get("GEMINI_CLI_HOME") or home).expanduser()
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    roots = {
        "kimi": [Path(os.environ.get("KIMI_CODE_HOME") or home / ".kimi-code") / "sessions",
                 Path(os.environ.get("KIMI_SHARE_DIR") or home / ".kimi") / "sessions"],
        "gemini": [project / "chats" for base in (gemini, gemini / ".cache")
                   for project in (base / ".gemini/tmp").glob("*")
                   if not project.is_symlink() and project.is_dir()],
        "opencode": [data / "opencode/opencode.db"],
    }
    found = {}
    for tool, candidates in roots.items():
        files = set()
        for root in candidates:
            files.update(_files(tool, root))
        if files:
            found[tool] = sorted(files)
    return found


def _count(n):
    if type(n) is not int or not 0 <= n <= MAX_COUNT:
        raise ValueError
    return n


def _id(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError
    return value


def _day(ms):
    return datetime.fromtimestamp(_count(ms) // 1000, timezone.utc).date()


def _lines(path):
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def _kimi(path):
    for row in _lines(path):
        if row.get("type") == "usage.record":
            # Exclude predictions, background session activity and estimates.
            if row.get("usageScope") != "turn":
                continue
            u = row["usage"]
            if u.get("source", "remote") != "remote":
                continue
            day = _day(row["time"])
            model = row.get("model")
            tokens = (_count(u["inputOther"]) + _count(u["output"])
                      + _count(u.get("inputCacheRead", 0)) + _count(u.get("inputCacheCreation", 0)))
            # No stable request ID. Collapse identical usage records in forks.
            yield (row["time"], model), day, tokens, model
        else:
            msg = row.get("message")
            if not isinstance(msg, dict) or msg.get("type") != "StatusUpdate":
                continue
            payload = msg["payload"]
            u = payload.get("token_usage")
            if u is None:
                continue
            stamp = row["timestamp"]  # Legacy wire timestamps are Unix seconds.
            if type(stamp) not in (int, float):
                raise ValueError
            day = datetime.fromtimestamp(math.floor(stamp), timezone.utc).date()
            tokens = (_count(u["input_other"]) + _count(u["output"])
                      + _count(u.get("input_cache_read", 0)) + _count(u.get("input_cache_creation", 0)))
            mid = payload.get("message_id")
            yield _id(mid) if mid else stamp, day, tokens, None


def _gemini_messages(path):
    if path.suffix.lower() == ".json":
        with path.open(encoding="utf-8-sig") as source:
            yield from json.load(source)["messages"]
    else:
        for row in _lines(path):
            # Old checkpoints can repeat messages already in the stream.
            yield from row.get("$set", {}).get("messages", [])
            yield row


def _gemini(path):
    for row in _gemini_messages(path):
        if row.get("type") != "gemini" or row.get("tokens") is None:
            continue
        stamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError
        # totalTokenCount includes cached prompt tokens and thoughts already.
        tokens = _count(row["tokens"]["total"])
        yield _id(row["id"]), stamp.astimezone(timezone.utc).date(), tokens, row.get("model")


def _opencode(path):
    # Never create a missing DB or sidecars. A live WAL needs both files for
    # read-only access. immutable=1 alone would skip uncheckpointed messages.
    uri = path.as_uri() + "?mode=ro"
    wal = Path(str(path) + "-wal")
    shm = Path(str(path) + "-shm")
    if wal.is_file():
        if wal.is_symlink() or shm.is_symlink() or not shm.is_file():
            raise ValueError
    else:
        uri += "&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        tables = {r[0] for r in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('message','session_message')"
        )}
        if not tables:
            raise ValueError
        # V1 and V2 may coexist after migration. Only project usage metadata
        # from assistant messages. Do not fetch message text, parts or auth.
        queries = {
            "session_message": """
                SELECT id, time_created, json_extract(data,'$.model.id'), json_extract(data,'$.tokens')
                FROM session_message WHERE type='assistant'
            """,
            "message": """
                SELECT id, time_created, json_extract(data,'$.modelID'), json_extract(data,'$.tokens')
                FROM message WHERE json_extract(data,'$.role')='assistant'
            """,
        }
        for table, query in queries.items():
            if table not in tables:
                continue
            for mid, created, model, raw in db.execute(query):
                if raw is None:
                    continue
                u = json.loads(raw)
                # Some V1 providers include reasoning in output. Use their
                # recorded total when present. V2 stores separate components.
                if u.get("total") is not None:
                    total = _count(u["total"])
                else:
                    total = (_count(u["input"]) + _count(u["output"]) + _count(u["reasoning"])
                             + _count(u["cache"]["read"]) + _count(u["cache"]["write"]))
                yield _id(mid), _day(created), total, model


def collect(tool: str, paths: list[Path], year: int, through: date, *, on_event=None) -> tuple[int, int]:
    """Count each recorded positive usage event once through the inclusive UTC date."""
    readers = {"kimi": _kimi, "gemini": _gemini, "opencode": _opencode}
    if tool not in readers:
        raise ValueError("Unknown native usage source.")
    try:
        if type(year) is not int or type(through) is not date or through.year != year:
            raise ValueError
        files = set()
        for root in paths:
            selected = _files(tool, root)
            if not selected:
                raise ValueError
            files.update(selected)
        events = {}
        for path in sorted(files):
            for key, day, tokens, model in readers[tool](path):
                if not tokens or day.year != year or day > through:
                    continue
                event = day, tokens, _id(model) if model is not None else None
                if events.setdefault(key, event) != event:
                    raise ValueError
        total = _count(sum(tokens for _, tokens, _ in events.values()))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError,
            RecursionError, sqlite3.Error):
        raise ValueError(f"Cannot read unambiguous {tool} usage. Check the selected personal records.") from None
    if on_event is not None:
        for event in events.values():
            on_event(*event)
    return total, len(events)
