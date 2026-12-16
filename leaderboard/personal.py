"""Local personal scans. The checksum catches mistakes, not deliberate forgery."""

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


def files(roots, suffix):
    paths = set()
    for root in roots:
        root = root.expanduser()
        if root.is_file() and root.suffix.lower() == suffix:
            paths.add(root.resolve())
        elif root.is_dir():
            items = {p.resolve() for p in root.rglob("*" + suffix) if p.is_file() and not p.is_symlink()}
            if not items:
                raise ValueError(f"No {suffix} files in one selected directory.")
            paths.update(items)
        else:
            raise ValueError(f"Select a valid {suffix} file or directory.")
    return sorted(paths)


def scan(args, home):
    from . import codex, claude, cursor

    year = args.year if args.year is not None else today().year
    if not 2020 <= year <= today().year:
        raise ValueError("Choose a valid reporting year.")
    end = args.through or min(date(year, 12, 31), today())
    if end.year != year or end > today():
        raise ValueError("Choose a date in the selected year, no later than today (UTC).")
    if not (args.codex or args.claude or args.cursor):
        base = Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))
        args.codex = [p for p in (base / "sessions", base / "archived_sessions")
                      if p.is_dir() and next(p.rglob("*.jsonl"), None)]
        projects = Path.home() / ".claude" / "projects"
        args.claude = [projects] if projects.is_dir() and next(projects.rglob("*.jsonl"), None) else []
    print(f"Personal scan · {year}-01-01 to {end} UTC · available records only")
    total = 0
    sources = (("Codex", codex, args.codex, ".jsonl"),
               ("Claude Code", claude, args.claude, ".jsonl"),
               ("Cursor", cursor, args.cursor, ".csv"))
    for name, parser, roots, suffix in sources:
        if not roots:
            print(f"{name}: not included")
            continue
        count, events = parser.collect(files(roots, suffix), year, end)
        if not events or not count:
            print(f"{name}: no eligible usage in this window")
            continue
        print(f"{name}: {count:,} tokens in {events:,} events")
        total += count
    if not 0 < total <= MAX_COUNT:
        raise ValueError("No eligible total. Check the selected sources and dates.")
    print(f"Total: {total:,} tokens. Nothing has been submitted.")
    if args.out:
        report = make_report(year, end, total, home)
        with os.fdopen(os.open(args.out.expanduser(), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            json.dump(report, f, indent=2)
            f.write("\n")
        print("Personal report saved. Review it in the board before you decide whether to join.")

