"""Local personal scans. The checksum catches mistakes, not deliberate forgery."""

from collections import Counter, defaultdict
from datetime import date, datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets

FORMAT = "bw-personal-v1"
MAX_COUNT = 2**53 - 1


def today():
    return datetime.now(timezone.utc).date()


def checksum(report):
    raw = "|".join(str(report[k]) for k in ("format", "year", "through", "participant", "tokens"))
    return hashlib.sha256(raw.encode()).hexdigest()


def validate(report, year):
    if not isinstance(report, dict) or report.keys() != {
        "format", "year", "through", "participant", "tokens", "checksum"
    } or report["format"] != FORMAT:
        raise ValueError("Choose a personal report from Builder Wrapped.")
    if type(report["year"]) is not int or report["year"] != year:
        raise ValueError("The selected year and report must match.")
    if type(report["tokens"]) is not int or not 0 < report["tokens"] <= MAX_COUNT:
        raise ValueError("Invalid token count.")
    for field in ("participant", "checksum"):
        if not isinstance(report[field], str) or not re.fullmatch("[a-f0-9]{64}", report[field]):
            raise ValueError("Invalid personal report.")
    try:
        end = date.fromisoformat(report["through"])
    except (TypeError, ValueError):
        raise ValueError("Invalid scan date.") from None
    if end.isoformat() != report["through"] or end.year != year or end > today():
        raise ValueError("Invalid scan date for this year.")
    if not hmac.compare_digest(checksum(report), report["checksum"]):
        raise ValueError("Report changed. Generate a fresh copy.")


def make_report(year, through, tokens, home):
    # Persist a random machine-profile seed only for explicitly requested exports.
    # Neither this secret nor a name, machine id, email or path goes into the file.
    secret = home / "profile.key"
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not secret.exists():
        with os.fdopen(os.open(secret, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(secrets.token_bytes(32))
    key = secret.read_bytes()
    if len(key) != 32:
        raise ValueError("Invalid local profile. Restore your original profile key.")
    participant = hmac.new(key, f"{FORMAT}:{year}".encode(), hashlib.sha256).hexdigest()
    report = dict(format=FORMAT, year=year, through=through.isoformat(),
                  participant=participant, tokens=tokens)
    report["checksum"] = checksum(report)
    validate(report, year)
    return report


_SUFFIXES = {"codex": (".jsonl", ".jsonl.zst"), "claude": (".jsonl",), "cursor": (".csv",)}


def _source_files(root, suffixes):
    return (p for suffix in suffixes for p in root.rglob("*" + suffix)
            if p.is_file() and not p.is_symlink())


def files(roots, *suffixes):
    paths = set()
    formats = " or ".join(suffixes)
    for root in roots:
        root = root.expanduser()
        if root.is_file() and root.name.lower().endswith(suffixes):
            paths.add(root.resolve())
        elif root.is_dir():
            items = {p.resolve() for p in _source_files(root, suffixes)}
            if not items:
                raise ValueError(f"No {formats} files in one selected directory.")
            paths.update(items)
        else:
            raise ValueError(f"Select a valid {formats} file or directory.")
    return sorted(paths)


LABELS = {"codex": "Codex", "claude": "Claude Code", "antigravity": "Antigravity",
          "kimi": "Kimi Code", "gemini": "Gemini CLI", "opencode": "OpenCode", "cursor": "Cursor"}


def discover():
    from . import antigravity, native
    base = Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))
    projects = Path.home() / ".claude" / "projects"
    roots = {"codex": [base / "sessions", base / "archived_sessions"], "claude": [projects]}
    result = {key: [p for p in candidates if p.is_dir() and not p.is_symlink()
                    and next(_source_files(p, _SUFFIXES[key]), None)] for key, candidates in roots.items()}
    result["antigravity"] = antigravity.discover()
    result.update(native.discover())
    return {key: value for key, value in result.items() if value}


def write_private(path, text):
    fd = os.open(path.expanduser(), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(text)


def _recover(args, year, end, measured, stats):
    """Use dated fallback counts only for gaps in the same tool's primary data."""
    active, recovery = set(), {}
    added = 0

    def fill(name, counts, models=None):
        nonlocal added
        missing = {d: n for d, n in counts.items() if n and d not in measured[name]}
        for day, count in missing.items():
            split = (models or {}).get(day) or {None: count}
            if sum(split.values()) != count:
                raise ValueError("Model totals do not match the recovered day.")
            for model, n in split.items():
                if n:
                    stats.add(name, date.fromisoformat(day), n, model)
            added += count
        return missing

    if getattr(args, "codex_cloud", False):
        from .cloud import UsageUnavailable, codex_account
        try:
            cloud = codex_account(year, end)
        except UsageUnavailable as exc:
            print(f"Codex account · {exc}")
        else:
            missing = fill("Codex", cloud)
            print(f"Codex account · {sum(cloud.values()):,} tokens returned · "
                  f"added {sum(missing.values()):,} on {len(missing)} dates without local Codex counts.")
            recovery.update(codexCloud=cloud, codexLocal=measured["Codex"])
    if getattr(args, "include_activity", False):
        from .activity import collect_activity
        from .claude_summary import partial_usage
        cursor_counts, models = {}, {}
        active = collect_activity(year, end.isoformat(), cursor_partial=cursor_counts)
        partial, cache = partial_usage(Path.home() / ".claude", year, end.isoformat(),
                                       set(measured["Claude Code"]), models=models)
        for name, counts in (("Claude Code", partial), ("Cursor", cursor_counts)):
            missing = fill(name, counts, models if name == "Claude Code" else None)
            if missing:
                recovery.setdefault("partial", {})[name] = missing
                print(f"{name} · added {sum(missing.values()):,} input/output tokens on "
                      f"{len(missing)} dates. Cache coverage may be incomplete.")
        if cache:
            recovery["claudeCache"] = cache
            # This interval may straddle months. Never assign its cache to a day.
            if not any(cache["start"] <= d <= cache["end"] for d in measured["Claude Code"]):
                recovery["undatedCache"] = cache["cacheRead"] + cache["cacheWrite"]
    return active, recovery, added


def scan(args, home):
    from . import antigravity, claude, codex, cursor, external, native
    from .insights import Summary, render
    from .profile import profile_fields

    year = args.year if args.year is not None else today().year
    if not 2020 <= year <= today().year:
        raise ValueError("Choose a valid reporting year.")
    end = args.through or min(date(year, 12, 31), today())
    if end.year != year or end > today():
        raise ValueError("Choose a date in the selected year, no later than today (UTC).")
    if args.card and args.card.suffix.lower() != ".html":
        raise ValueError("Choose a .html file for your private card.")
    if args.card_name is not None and (not args.card or not re.fullmatch(r"[\w. -]{1,32}", args.card_name)):
        raise ValueError("Use --card with a short card name.")
    outputs = [p.expanduser().resolve() for p in (args.out, args.card) if p]
    if len(set(outputs)) != len(outputs) or any(p.exists() for p in outputs):
        raise FileExistsError
    profile = profile_fields(args) if args.card else {}
    imports = {}
    canonical = {label.casefold(): label for label in LABELS.values()}
    for pair in args.usage or []:
        label, sep, source = pair.partition("=")
        if not sep or not source or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,29}", label):
            raise ValueError("Provide a short tool name and export file as --usage LABEL=FILE.")
        label = canonical.get(label.strip().casefold(), label)
        imports.setdefault(label, []).append(Path(source).expanduser())
    selected = {key: getattr(args, key) for key in LABELS if getattr(args, key)}
    if args.auto or not (selected or imports):
        selected = {**discover(), **selected}
    native_names = {LABELS[key].casefold() for key in selected}
    if any(name.strip().casefold() in native_names for name in imports):
        raise ValueError("Choose either the native source or its overlapping usage export.")
    print(f"Personal scan · {year}-01-01 to {end} UTC · available records only")
    stats = Summary()
    measured = defaultdict(Counter)

    total = 0

    def add(label, day, count, model):
        stats.add(label, day, count, model)
        if count and label in ("Codex", "Claude Code", "Cursor"):
            measured[label][day.isoformat()] += count

    def record(label, result):
        nonlocal total
        count, events = result
        print(f"{label}: {count:,} tokens in {events:,} events")
        total += count

    # Each named source replaces its automatic roots. Source types are not additive
    # when they cover the same requests, so never auto-import arbitrary exports.
    for key, label in LABELS.items():
        roots = selected.get(key)
        if not roots:
            continue
        def capture(day, count, model, label=label):
            add(label, day, count, model)
        callback = capture if args.card else None
        if key in ("codex", "claude", "cursor"):
            parser = {"codex": codex, "claude": claude, "cursor": cursor}[key]
            result = parser.collect(files(roots, *_SUFFIXES[key]), year, end, on_event=callback)
        elif key == "antigravity":
            result = antigravity.collect(roots, year, end, on_event=callback)
        else:
            result = native.collect(key, roots, year, end, on_event=callback)
        record(label, result)
    for label, result in external.collect(imports, year, end, on_event=add if args.card else None).items():
        record(label, result)
    active, recovery, added = _recover(args, year, end, measured, stats)
    total += added
    if not 0 <= total <= MAX_COUNT:
        raise ValueError("Invalid token total.")
    if not total:
        if args.card and (active or recovery.get("undatedCache")):
            # There is evidence to inspect but no score, ID, shareable card or rank.
            data = dict(year=year, through=end.isoformat(), days={}, activeOnly=sorted(active),
                        tools=[], models=[], recovery=recovery, referenceOnly=True)
            write_private(args.card, render(data))
            print("Private coverage saved. No eligible local total. Skipping rank, PNG and JSON export.")
            return
        raise ValueError("No eligible total. Check the selected sources and dates.")
    print(f"Total: {total:,} tokens. Nothing has been submitted.")
    if recovery.get("undatedCache"):
        print(f"Recorded including undated cache: {total + recovery['undatedCache']:,}. "
              "Only dated tokens count for ranking.")
    if args.card:
        data = stats.export(year, end, total, args.card_name or "")
        extra = sorted(active - data["days"].keys())
        if extra:
            data["activeOnly"] = extra
        if getattr(args, "include_activity", False):
            print(f"Activity · {len(data['days'])} measured days · {len(extra)} more with activity only (no tokens added).")
        if recovery:
            data["recovery"] = recovery
        data.update(profile)
        write_private(args.card, render(data))
        print("Models · " + " · ".join(f"{model} {count:,}" for model, count in data["models"]))
        peak = max(data["days"], key=data["days"].get)
        print(f"Private card saved. {len(data['days']) + len(extra)} active days · Peak {peak} UTC ({data['days'][peak]:,} tokens).")
    if args.out:
        report = make_report(year, end, total, home)
        write_private(args.out, json.dumps(report, indent=2) + "\n")
        print("Personal report saved. Review the totals before deciding whether to share.")
