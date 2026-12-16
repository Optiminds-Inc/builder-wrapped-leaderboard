"""Scan personal records, run the local leaderboard or list the leaders."""

import argparse
from datetime import date
from pathlib import Path

from .personal import scan, today
from .server import create_server, leaders

HOME = Path.home() / ".local/share/builder-wrapped"


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--db", type=Path, default=HOME / "leaderboard.sqlite3")
    parser.add_argument("--port", type=int, default=8767, help="Loopback port (0 selects a free port)")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--scan", action="store_true", help="Read your local usage; no upload")
    actions.add_argument("--list-sources", action="store_true", help="List recognized local sources without opening usage records")
    actions.add_argument("--top", type=int, metavar="YEAR", help="Print all tied leaders and exit")
    actions.add_argument("--rank", type=Path, metavar="REPORT", help="Compare a personal report privately with the public board")
    actions.add_argument("--publish", type=Path, metavar="REPORT", help="Preview a personal report for rook.build")
    actions.add_argument("--withdraw", type=int, metavar="YEAR", help="Preview withdrawal of this CLI's public score")
    public = parser.add_argument_group("optional sharing")
    choices = public.add_mutually_exclusive_group()
    choices.add_argument("--name", help="Public display name for --publish")
    choices.add_argument("--anonymous", action="store_true", help="Use a random display name for --publish")
    public.add_argument("--confirm", action="store_true", help="Authorize public sharing of your own score or removal")
    public.add_argument("--share-details", type=Path, metavar="FILE.html",
                        help="With --publish --name, share activity dates, daily totals and tool/model breakdowns "
                             "from the matching private card. Omit to remove previous details.")
    profile = parser.add_argument_group(
        "optional profile",
        "Private with --scan --card. Public with --publish --name --confirm. "
        "Each publish replaces previous profile fields. Anonymous entries cannot include them.")
    profile.add_argument("--avatar", type=Path, metavar="FILE",
                         help="Local JPEG, PNG or WebP. Requires Pillow. Only a 160px thumbnail is used.")
    profile.add_argument("--x", metavar="HANDLE", help="X handle, with or without @")
    profile.add_argument("--tiktok", metavar="HANDLE", help="TikTok handle, with or without @")
    group = parser.add_argument_group("personal scan")
    group.add_argument("--year", type=int, help="UTC calendar year (default: current)")
    group.add_argument("--through", type=date.fromisoformat, help="Last UTC day, YYYY-MM-DD")
    for source in ("codex", "claude", "cursor"):
        kind = "CSV" if source == "cursor" else "JSONL"
        group.add_argument("--" + source, type=Path, action="append", metavar="PATH",
                           help=f"Personal {kind} file or directory. Can be repeated.")
    for source in ("antigravity", "kimi", "gemini", "opencode"):
        group.add_argument("--" + source, type=Path, action="append", metavar="PATH",
                           help=f"Select personal {source} records. Can be repeated.")
    group.add_argument("--usage", action="append", metavar="LABEL=FILE", help="Personal coding events in CSV, JSON or JSONL")
    group.add_argument("--codex-cloud", action="store_true",
                       help="With --scan --auto --card, fill missing Codex dates from the signed-in personal CLI account")
    group.add_argument("--auto", action="store_true", help="Keep automatic sources alongside selected imports")
    group.add_argument("--include-activity", action="store_true",
                       help="With --auto --card, include local activity and recover dated Cursor and Claude input/output")
    group.add_argument("--card", type=Path, metavar="FILE.html", help="Make a private offline card with PNG download")
    group.add_argument("--card-name", help="Local card display name only")
    group.add_argument("--out", type=Path, help="Write a new, private leaderboard JSON file")
    args = parser.parse_args()
    if args.codex_cloud and not (args.scan and args.card and args.auto):
        parser.error("Use --codex-cloud only with --scan --auto --card for a personal account.")
    if args.include_activity and not (args.scan and args.card and args.auto):
        parser.error("Use --include-activity only with --scan --auto --card after checking the personal scope.")
    if args.publish is not None and args.name is None and not args.anonymous:
        parser.error("Choose --name NICKNAME or --anonymous.")
    if args.publish is None and (args.name is not None or args.anonymous):
        parser.error("Use --name or --anonymous with --publish.")
    if args.share_details is not None and not (args.publish and args.name):
        parser.error("Use --share-details only with --publish and --name.")
    if args.confirm and args.publish is None and args.withdraw is None:
        parser.error("Use --confirm only with --publish or --withdraw.")
    if any(value is not None for value in (args.avatar, args.x, args.tiktok)):
        if not ((args.scan and args.card) or (args.publish and args.name)):
            parser.error("Use --avatar, --x or --tiktok only with --scan --card or --publish --name.")
    db = args.db.expanduser()
    if args.scan:
        try:
            scan(args, HOME)
        except FileExistsError:
            parser.error("Output already exists. Choose another file.")
        except (OSError, UnicodeError):
            parser.error("Could not access the selected files. Check permissions and encoding.")
        except ValueError as error:
            parser.error(str(error))
        return
    if args.auto or any(value is not None for value in (
            args.year, args.through, args.codex, args.claude, args.cursor, args.out, args.card,
            args.card_name, args.antigravity, args.kimi, args.gemini, args.opencode, args.usage)):
        parser.error("Use --scan with personal scan options.")
    if args.list_sources:
        from .personal import discover, LABELS
        labels = [LABELS[k] for k in discover()]
        print("Detected local sources: " + (", ".join(labels) or "none"))
        print("Provide personal Cursor CSVs or other coding usage exports separately.")
        return
    if args.rank is not None:
        from .publish import read_report
        from .ranking import show_rank
        try:
            show_rank(read_report(args.rank, HOME))
        except (OSError, UnicodeError):
            parser.error("Cannot access the report or board. Check your local CLI profile and connection.")
        except ValueError as error:
            parser.error(str(error))
        return
    if args.publish is not None or args.withdraw is not None:
        from .publish import run
        try:
            run(args, HOME)
        except (OSError, UnicodeError):
            parser.error("Cannot access the report or local identity. Use the original CLI profile.")
        except ValueError as error:
            parser.error(str(error))
        return
    if args.top is not None:
        if not 2020 <= args.top <= today().year:
            parser.error(f"Choose a year from 2020 to {today().year}.")
        winners = leaders(db, args.top)
        if not winners:
            print(f"No entries for {args.top}.")
        for name, tokens in winners:
            print(f"#1  {name}  {tokens:,} tokens")
        return
    if not 0 <= args.port <= 65535:
        parser.error("Port must be between 0 and 65535.")
    with create_server(db, args.port) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
