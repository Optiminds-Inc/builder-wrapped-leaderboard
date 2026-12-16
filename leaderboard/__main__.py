"""Scan personal records, run the local leaderboard or list the leaders."""

import argparse
from datetime import date
from pathlib import Path

from .personal import scan, today
from .server import create_server, leaders

HOME = Path.home() / ".local/share/builder-wrapped"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=HOME / "leaderboard.sqlite3")
    parser.add_argument("--port", type=int, default=8767, help="Loopback port (0 selects a free port)")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--scan", action="store_true", help="Read your local usage; no upload")
    actions.add_argument("--top", type=int, metavar="YEAR", help="Print all tied leaders and exit")
    group = parser.add_argument_group("personal scan")
    group.add_argument("--year", type=int, help="UTC calendar year (default: current)")
    group.add_argument("--through", type=date.fromisoformat, help="Last UTC day, YYYY-MM-DD")
    for source in ("codex", "claude", "cursor"):
        kind = "CSV" if source == "cursor" else "JSONL"
        group.add_argument("--" + source, type=Path, action="append", metavar="PATH",
                           help=f"Personal {kind} file or directory. Can be repeated.")
    group.add_argument("--out", type=Path, help="Write a new, private leaderboard JSON file")
    args = parser.parse_args()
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
    if any(value is not None for value in (args.year, args.through, args.codex, args.claude, args.cursor, args.out)):
        parser.error("Use --scan with personal scan options.")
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
