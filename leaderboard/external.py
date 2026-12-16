"""Explicit, personal, per-event CSV/JSON/JSONL imports. See docs/usage-imports.md."""

import csv
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path

from .cursor import _timestamp
from .personal import MAX_COUNT


_TIMES = {"timestamp", "date", "created", "created_at", "create_time"}
_IDS = {"request_id", "response_id", "id"}
_MODELS = {"model", "model_version"}
_META = _TIMES | _IDS | _MODELS
_CHAT = {"input_tokens", "output_tokens", "prompt_tokens", "completion_tokens", "total_tokens",
         "prompt_cache_hit_tokens", "prompt_cache_miss_tokens", "cached_tokens", "reasoning_tokens"}
_DETAILS = {"prompt_tokens_details", "completion_tokens_details",
            "input_tokens_details", "output_tokens_details"}
_GEMINI = {"prompt_token_count", "candidates_token_count", "tool_use_prompt_token_count",
           "thoughts_token_count", "total_token_count", "cached_content_token_count"}
_GEMINI_DETAILS = {"prompt_tokens_details", "candidates_tokens_details", "cache_tokens_details",
                   "tool_use_prompt_tokens_details", "traffic_type"}
# Some individual responses include content. Never traverse it looking for usage.
_RESPONSE = {"object", "system_fingerprint", "choices", "service_tier", "candidates", "prompt_feedback"}
_ERROR = ("Use individual, time-stamped coding events with consistent token counts in CSV, "
          "JSON or JSONL. Check for overlapping exports. See docs/usage-imports.md.")


def _fields(items):
    """Accept SDK snake_case, API camelCase and CSV spaces. Reject duplicate keys."""
    result = {}
    for key, value in items:
        key = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", key.strip()).lower().replace(" ", "_")
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        suffix = path.suffix.lower()
        if suffix == ".csv":
            reader = csv.reader(stream, strict=True)
            fields = _fields((k, None) for k in next(reader, [])).keys()
            if not fields <= _META | _CHAT or len(_TIMES & fields) != 1 or not _CHAT & fields:
                raise ValueError
            for values in reader:
                if values:
                    yield dict(zip(fields, (v.strip() for v in values), strict=True))
        elif suffix == ".jsonl":
            for line in stream:
                if line.strip():
                    yield json.loads(line, object_pairs_hook=_fields)
        elif suffix == ".json":
            data = json.load(stream, object_pairs_hook=_fields)
            yield from data if isinstance(data, list) else [data]
        else:
            raise ValueError


def _number(n):
    if isinstance(n, str) and re.fullmatch(r"[0-9]{1,16}", n):
        n = int(n)
    if type(n) is not int or not 0 <= n <= MAX_COUNT:
        raise ValueError
    return n


def _total(total, prompt, output, extra=0):
    subtotal = (prompt or 0) + (output or 0) + extra
    if prompt is None or output is None:
        if total is None or subtotal > total:
            raise ValueError
        return total
    if total is not None and subtotal != total:
        raise ValueError
    return _number(subtotal)


def _gemini(usage):
    if not usage.keys() <= _GEMINI | _GEMINI_DETAILS:
        raise ValueError
    counts = {k: _number(v) for k, v in usage.items() if k in _GEMINI and v is not None}
    # Candidate counts exclude thoughts and tool-use prompts. Cached input is a subset.
    prompt = counts.get("prompt_token_count")
    output = counts.get("candidates_token_count")
    extra = counts.get("thoughts_token_count", 0) + counts.get("tool_use_prompt_token_count", 0)
    total = _total(counts.get("total_token_count"), prompt, output, extra)
    limit = prompt if prompt is not None else total - extra - (output or 0)
    if counts.get("cached_content_token_count", 0) > limit:
        raise ValueError
    return total


def _chat(usage):
    if not usage.keys() <= _CHAT | _DETAILS:
        raise ValueError
    counts = {k: _number(v) for k, v in usage.items() if k in _CHAT}
    if ({"input_tokens", "output_tokens"} & counts.keys()
            and {"prompt_tokens", "completion_tokens"} & counts.keys()):
        raise ValueError
    prompt = counts.get("prompt_tokens", counts.get("input_tokens"))
    output = counts.get("completion_tokens", counts.get("output_tokens"))
    hit, miss = counts.get("prompt_cache_hit_tokens"), counts.get("prompt_cache_miss_tokens")
    if hit is not None and miss is not None:
        if prompt is not None and hit + miss != prompt:
            raise ValueError
        prompt = hit + miss
    total = _total(counts.get("total_tokens"), prompt, output)
    # OpenAI-compatible completions include reasoning. DeepSeek and Kimi include
    # cached input in prompt tokens. Validate breakdowns without adding them.
    inputs = prompt if prompt is not None else total - (output or 0)
    outputs = output if output is not None else total - (prompt or 0)
    if (max(hit or 0, miss or 0, counts.get("cached_tokens", 0)) > inputs
            or counts.get("reasoning_tokens", 0) > outputs):
        raise ValueError
    for key in _DETAILS & usage.keys():
        if usage[key] is None:
            continue
        limit = inputs if key.startswith(("input_", "prompt_")) else outputs
        for name, value in usage[key].items():
            if not name.endswith("_tokens") or (value is not None and _number(value) > limit):
                raise ValueError
    return total


def _optional_text(row, keys):
    matches = keys & row.keys()
    if not matches:
        return None
    (key,) = matches
    value = row[key].strip()
    if not value:
        raise ValueError
    return value


def _event(row):
    (time_key,) = _TIMES & row.keys()
    value = row[time_key]
    if time_key in {"created", "created_at"} and re.fullmatch(r"[0-9]{10}", str(value)):
        stamp = datetime.fromtimestamp(int(value), timezone.utc)
    else:
        stamp = _timestamp(value)
    request = _optional_text(row, _IDS)
    model = _optional_text(row, _MODELS)
    if "usage_metadata" in row or "usage" in row:
        (key,) = {"usage_metadata", "usage"} & row.keys()
        if not row.keys() <= _META | _RESPONSE | {key}:
            raise ValueError
        tokens = _gemini(row[key]) if key == "usage_metadata" else _chat(row[key])
    else:
        tokens = _chat({k: v for k, v in row.items() if k not in _META})
    return stamp, request, model, tokens


def collect(
    sources: dict[str, list[Path]], year: int, through: date, *, on_event=None,
) -> dict[str, tuple[int, int]]:
    """Count each request once across imports. Assign repeats to the first label."""
    events, identities, files = {}, {}, set()
    try:
        if type(year) is not int or type(through) is not date or through.year != year:
            raise ValueError
        for label, paths in sources.items():
            for path in paths:
                if not path.is_file():
                    raise ValueError
                stat = path.stat()
                file_id = stat.st_dev, stat.st_ino
                if file_id in files:
                    continue
                files.add(file_id)
                for row in _rows(path):
                    stamp, request, model, tokens = _event(row)
                    if stamp.year != year or stamp.date() > through:
                        continue
                    # Ambiguous overlap if one export lacks the IDs or models
                    # used to distinguish events at the same instant in another.
                    shape = "id" if request else "model" if model else "time"
                    if identities.setdefault((label, stamp), shape) != shape:
                        raise ValueError
                    key = request or (label, stamp, model)
                    if key in events:
                        owner, when, prev, count = events[key]
                        if stamp != when or tokens != count or (prev and model and prev != model):
                            raise ValueError
                        events[key] = owner, when, prev or model, count
                    else:
                        events[key] = label, stamp, model, tokens
        _number(sum(event[3] for event in events.values()))
    except (OSError, csv.Error, ValueError, AttributeError, TypeError, OverflowError, RecursionError):
        raise ValueError(_ERROR) from None

    result = {label: (0, 0) for label in sources}
    for label, stamp, model, tokens in events.values():
        if tokens:
            total, count = result[label]
            result[label] = total + tokens, count + 1
            if on_event is not None:
                safe = model and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}", model)
                on_event(label, stamp.date(), tokens, model if safe else None)
    return result
