"""A loopback-only, personal board. One browser can hold one entry per year."""

import hashlib
import json
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .entries import Problem, initialize, save_entry

WEB = Path(__file__).with_name("web")
ASSETS = {"/": "index.html", "/index.html": "index.html", "/app.js": "app.js",
          "/style.css": "style.css", "/usage.js": "usage.js", "/card.js": "card.js"}
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}
API = "/api/board"
COOKIE = "bw_owner"


def leaders(db, year):
    if not db.exists() or db.stat().st_size == 0:
        return []
    with closing(sqlite3.connect(db)) as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='personal_entries'").fetchone():
            return []
        return conn.execute("""
            SELECT name, tokens FROM personal_entries
            WHERE year = ? AND tokens = (SELECT MAX(tokens) FROM personal_entries WHERE year = ?)
            ORDER BY name_key
        """, (year, year)).fetchall()


def read_board(conn, year, owner):
    rows = conn.execute("""
        SELECT RANK() OVER (ORDER BY tokens DESC), name, tokens, owner = ?, anonymous, through
        FROM personal_entries WHERE year = ? ORDER BY tokens DESC, name_key
    """, (owner, year))
    return {"year": year, "entries": [
        {"rank": rank, "name": name, "tokens": tokens,
         "mine": bool(mine), "anonymous": bool(anonymous), "through": through}
        for rank, name, tokens, mine, anonymous, through in rows
    ]}


def unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise Problem("Duplicate fields.")
    return obj


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # Never write request paths, names or payloads to access logs.
        pass

    def send_body(self, body, content_type, status=200, cookie=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if cookie:
            self.send_header("Set-Cookie", f"{COOKIE}={cookie}; Path={API}; Max-Age=31536000; HttpOnly; SameSite=Strict")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, obj, status=200, cookie=None):
        self.send_body(json.dumps(obj).encode(), "application/json", status, cookie)

    def read_json(self):
        if self.headers.get_content_type() != "application/json":
            raise Problem("Expected application/json.", 415)
        lengths = self.headers.get_all("Content-Length", [])
        if (len(lengths) != 1 or "Transfer-Encoding" in self.headers
                or not re.fullmatch("[0-9]+", lengths[0])):
            raise Problem("Expected a single content length.")
        if len(lengths[0]) > 4 or int(lengths[0]) > 4096:
            raise Problem("Request too large.", 413)
        try:
            data = json.loads(self.rfile.read(int(lengths[0])).decode(), object_pairs_hook=unique_fields)
        except (ValueError, RecursionError):
            raise Problem("Invalid JSON.") from None
        if not isinstance(data, dict):
            raise Problem("Expected an object.")
        return data

    def api(self, query):
        if self.command == "GET":
            match = re.fullmatch(r"year=([0-9]{4})", query)
            data = {"year": int(match[1])} if match else {}
        else:
            if query:
                raise Problem("Use the request body only.")
            data = self.read_json()
        year = data.get("year")
        if type(year) is not int or not 2020 <= year <= datetime.now(timezone.utc).year:
            raise Problem(f"Choose a year from 2020 to {datetime.now(timezone.utc).year}.")

        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE)
        except CookieError:
            cookie = None
        secret = cookie.value if cookie and re.fullmatch("[0-9a-f]{64}", cookie.value) else None
        issued = secrets.token_hex(32) if not secret and self.command == "POST" else None
        secret = secret or issued
        owner = hashlib.sha256(f"{year}:{secret}".encode()).hexdigest() if secret else None
        with closing(sqlite3.connect(self.server.db)) as conn, conn:
            if self.command != "GET":
                conn.execute("PRAGMA secure_delete = ON")
                conn.execute("BEGIN IMMEDIATE")
            if self.command == "POST":
                save_entry(conn, data, owner)
            elif self.command == "DELETE":
                if data.keys() != {"year"}:
                    raise Problem("Send only the year to withdraw.")
                conn.execute("DELETE FROM personal_entries WHERE year=? AND owner=?", (year, owner))
            result = read_board(conn, year, owner)
        self.send_json(result, cookie=issued)

    def dispatch(self):
        try:
            host = self.headers.get("Host")
            port = self.server.server_port
            if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                raise Problem("Invalid host.", 403)
            if self.headers.get("Origin", f"http://{host}") != f"http://{host}":
                raise Problem("Origin not allowed.", 403)
            path, _, query = self.path.partition("?")
            if path == API:
                return self.api(query)
            if self.command == "GET" and path in ASSETS:
                file = WEB / ASSETS[path]
                return self.send_body(file.read_bytes(), TYPES[file.suffix])
            raise Problem("Not found.", 404)
        except Problem as exc:
            self.send_json({"error": str(exc)}, exc.status)
        except FileNotFoundError:
            self.send_json({"error": "Not found."}, 404)
        except sqlite3.Error:
            self.send_json({"error": "Board unavailable. Please retry."}, 503)

    do_GET = do_POST = do_DELETE = dispatch


def create_server(db, port=8767):
    db = Path(db)
    initialize(db)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.db = db
    return server
