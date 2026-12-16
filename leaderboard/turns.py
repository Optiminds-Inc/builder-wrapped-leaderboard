"""Recover Codex follow-up dates from the local paginated history, never tokens."""

from contextlib import closing
from datetime import date, datetime
from pathlib import Path
import re
import sqlite3
import warnings


# started_at is the UTC Unix timestamp of the turn. Item creation timestamps
# may reflect a later migration. Do not count history inherited by a fork.
_TURN_DAYS = """
    SELECT DISTINCT date(turn.started_at, 'unixepoch')
    FROM history.thread_turns AS turn
    JOIN main.threads AS thread ON thread.id = turn.thread_id
    JOIN history.thread_items AS item ON item.thread_id = turn.thread_id
        AND item.turn_id = turn.turn_id AND item.item_id = turn.first_user_item_id
    WHERE thread.source IN ('cli', 'vscode')
        AND length(trim(thread.first_user_message)) > 0
        AND length(trim(turn.first_user_item_id)) > 0
        AND item.item_type = 'userMessage'
        AND typeof(thread.created_at) = 'integer' AND thread.created_at > 0
        AND typeof(turn.started_at) = 'integer'
        AND turn.started_at BETWEEN thread.created_at AND ?
"""


def _readonly(path):
    # An immutable SQLite reader ignores the WAL. Include it when SQLite can
    # read it without first creating a shared memory file in the user's profile.
    wal = path.with_name(path.name + "-wal")
    shm = path.with_name(path.name + "-shm")
    if wal.is_symlink() or shm.is_symlink():
        raise OSError
    uri = path.absolute().as_uri() + "?mode=ro"
    if wal.is_file() and wal.stat().st_size:
        if not shm.is_file():
            raise OSError
        return uri
    return uri + "&immutable=1"


def _databases(root, prefix):
    return [p for p in root.glob(prefix + "_*.sqlite")
            if re.fullmatch(prefix + r"_[0-9]+\.sqlite", p.name)
            and not p.is_symlink() and p.is_file()]


def codex_turn_days(root: Path, now: datetime) -> set[date]:
    """Return distinct UTC days with evidence of a user turn in this profile."""
    days = set()
    if root.is_symlink() or not root.is_dir():
        return days
    history_files = _databases(root, "thread_history")
    if not history_files:
        return days
    for state in _databases(root, "state"):
        for history in history_files:
            try:
                with closing(sqlite3.connect(_readonly(state), uri=True, timeout=1)) as db:
                    db.execute("PRAGMA query_only=ON")
                    db.execute("PRAGMA trusted_schema=OFF")
                    db.execute("ATTACH DATABASE ? AS history", (_readonly(history),))
                    if not db.execute("SELECT 1 FROM main.sqlite_master "
                                      "WHERE type='table' AND name='threads'").fetchone():
                        continue
                    if db.execute("SELECT count(*) FROM history.sqlite_master WHERE type='table' "
                                  "AND name IN ('thread_turns','thread_items')").fetchone()[0] != 2:
                        continue
                    days.update(date.fromisoformat(day) for day, in db.execute(_TURN_DAYS, (int(now.timestamp()),))
                                if day)
            except (OSError, sqlite3.Error, ValueError):
                warnings.warn("Could not read Codex turn metadata. Some days may be missing.",
                              RuntimeWarning, stacklevel=2)
    return days
