"""Store only opt-in personal entries. Never accept a free-form score."""

import hashlib
import re
import secrets
import sqlite3
from contextlib import closing

from .personal import validate


class Problem(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def initialize(db):
    db.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    db.touch(mode=0o600, exist_ok=True)
    with closing(sqlite3.connect(db)) as conn:
        # Never promote a legacy self-reported row to a scanned score.
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS personal_entries (
                year INTEGER NOT NULL,
                owner TEXT NOT NULL,
                subject TEXT NOT NULL,
                through TEXT NOT NULL,
                name TEXT NOT NULL,
                name_key TEXT NOT NULL,
                anonymous INTEGER NOT NULL,
                tokens INTEGER NOT NULL CHECK (tokens BETWEEN 1 AND 9007199254740991),
                PRIMARY KEY (year, owner),
                UNIQUE (year, subject),
                UNIQUE (year, name_key)
            );
        """)


def save_entry(conn, data, owner):
    """A new score requires a scan. An existing owner can change just visibility."""
    visibility = data.get("visibility")
    anonymous = visibility == "anonymous"
    keys = {"year", "visibility", "consent", "personal"}
    if not anonymous:
        keys.add("name")
    if "report" in data:
        keys.add("report")
    if data.keys() != keys or visibility not in ("anonymous", "named"):
        raise Problem("Use a personal scan. Manual scores cannot join the board.")
    if data["consent"] is not True or data["personal"] is not True:
        raise Problem("Confirm the report includes only your own usage and you want to join.")
    year = data["year"]
    previous = conn.execute("""
        SELECT subject, through, tokens, name, anonymous FROM personal_entries
        WHERE year=? AND owner=?
    """, (year, owner)).fetchone()
    if "report" in data:
        report = data["report"]
        try:
            validate(report, year)
        except ValueError as e:
            raise Problem(str(e)) from None
        subject = hashlib.sha256(report["participant"].encode()).hexdigest()
        through, tokens = report["through"], report["tokens"]
        if previous and previous[0] != subject:
            raise Problem("This browser already manages another personal profile for this year.", 409)
        if previous and previous[1] > through:
            raise Problem("This report ends before your current entry. Scan again.", 409)
    elif previous:
        subject, through, tokens = previous[:3]
    else:
        raise Problem("Import your personal scan before joining.")
    if anonymous:
        name = previous[3] if previous and previous[4] else "Anon-" + secrets.token_hex(4).upper()
    else:
        name = data["name"].strip() if isinstance(data["name"], str) else ""
        if not re.fullmatch(r"[\w. -]{1,32}", name) or name.casefold().startswith("anon-"):
            raise Problem("Use 1–32 letters, numbers, spaces, periods, underscores or hyphens. Anon- is reserved.")
    try:
        conn.execute("""
            INSERT INTO personal_entries (year, owner, subject, through, name, name_key, anonymous, tokens)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (year, owner) DO UPDATE SET
                name=excluded.name, name_key=excluded.name_key,
                anonymous=excluded.anonymous, tokens=excluded.tokens, through=excluded.through
        """, (year, owner, subject, through, name, name.casefold(), anonymous, tokens))
    except sqlite3.IntegrityError:
        raise Problem("That profile or name is already on the board.", 409) from None
