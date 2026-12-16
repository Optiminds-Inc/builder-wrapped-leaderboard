"""Local Antigravity IDE/CLI planner and checkpoint token counters.

The transcript has separate uncached input and cache-read counters. Never
sum transcript mirrors, chunks, a session total or SDK step notifications.
"""

from datetime import date, datetime, timezone
import json
from pathlib import Path


def discover():
    paths = [Path.home() / ".gemini" / product / "brain"
             for product in ("antigravity", "antigravity-cli")]
    return [root for root in paths if root.is_dir() and not root.is_symlink()
            and any(path.name in ("transcript.jsonl", "transcript_full.jsonl") and
                    path.is_file() and not path.is_symlink()
                    for path in root.glob("*/.system_generated/logs/transcript*.jsonl"))]


def _files(roots):
    selected = {}
    for root in roots:
        root = root.expanduser()
        if root.is_symlink():
            raise ValueError
        if root.is_dir():
            candidates = sorted(root.rglob("transcript*.jsonl"))
        else:
            candidates = [root]
        found = False
        for path in candidates:
            if (path.name not in ("transcript.jsonl", "transcript_full.jsonl") or
                    path.is_symlink() or not path.is_file()):
                continue
            if root.is_dir() and (path.parent.name != "logs" or path.parents[1].name != ".system_generated"):
                continue
            found = True
            key = path.parent.resolve()
            if key not in selected or path.name == "transcript_full.jsonl":
                selected[key] = path
        if not found:
            raise ValueError
    return selected.values()


def collect(roots, year: int, through: date, *, on_event=None):
    try:
        events = {}
        for path in _files(roots):
            folder = path.resolve().parent
            session = (folder.parent.parent.name if folder.name == "logs" and
                       folder.parent.name == ".system_generated" else folder)
            with path.open(encoding="utf-8") as source:
                for line in source:
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    if row.get("type") not in ("PLANNER_RESPONSE", "CHECKPOINT"):
                        continue
                    keys = ("input_tokens", "output_tokens", "cache_read_tokens")
                    if not any(k in row for k in keys):
                        continue
                    values = (row["input_tokens"], row["output_tokens"], row.get("cache_read_tokens", 0))
                    if any(type(v) is not int or v < 0 for v in values):
                        raise ValueError
                    stamp = datetime.fromisoformat(row["created_at"].replace("Z", "+00:00"))
                    idx = row["step_index"]
                    if stamp.tzinfo is None or type(idx) is not int or idx < 0:
                        raise ValueError
                    stamp = stamp.astimezone(timezone.utc)
                    if stamp.year != year or stamp.date() > through or not sum(values):
                        continue
                    # A rewind can reuse an index at a different time.
                    key = (session, idx, stamp)
                    model = row.get("model")
                    if model is not None and not isinstance(model, str):
                        raise ValueError
                    event = values, model
                    if events.setdefault(key, event) != event:
                        raise ValueError
        total = sum(sum(v) for v, _ in events.values())
        if total > 2**53 - 1:
            raise ValueError
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        raise ValueError("Check the Antigravity brain folder or full transcript format.") from None
    if on_event:
        for (_, _, stamp), (values, model) in events.items():
            on_event(stamp.date(), sum(values), model)
    return total, len(events)
