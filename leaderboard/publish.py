"""Opt-in no-login publishing. Never submit a local scan, its path or its keys."""

import hashlib
import hmac
from http.client import HTTPSConnection, HTTPException
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from urllib.parse import quote, urlencode

from .personal import FORMAT, today, validate
from .profile import profile_fields
from .remote import DOCUMENTS, URL, sync, valid_name
from .shared import read_card

SITE = "rook.build"
AUTH = "identitytoolkit.googleapis.com"
REFRESH = "securetoken.googleapis.com"
DB = "firestore.googleapis.com"


def request(host, path, method="GET", data=None, bearer=None):
    """Fixed HTTPS destinations with standard certificate checks and no redirects."""
    if host not in (SITE, AUTH, REFRESH, DB) or (bearer and host != DB):
        raise ValueError("Unexpected leaderboard destination.")
    headers = {"Accept": "application/json"}
    body = None
    if data is not None:
        if host == REFRESH:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            body = urlencode(data).encode()
        else:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data).encode()
    if bearer:
        headers["Authorization"] = "Bearer " + bearer
    conn = HTTPSConnection(host, timeout=20)
    try:
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        if host == DB and method == "GET" and response.status == 404:
            return None
        if response.status == 429:
            raise ValueError("Temporary service limit. Try again later.")
        if response.status >= 500:
            raise ValueError("Service temporarily unavailable. Check the board before retrying.")
        if response.status != 200:
            if host == DB and response.status in (400, 403, 409, 412):
                raise ValueError("Check the nickname and scan date. If you already joined, use the original browser or CLI profile.")
            raise ValueError("The leaderboard rejected the request. Keep your local profile and try again.")
        result = json.loads(response.read(65537))
        if not isinstance(result, dict):
            raise ValueError("Unexpected response from the leaderboard.")
        return result
    except (OSError, HTTPException, json.JSONDecodeError, UnicodeError):
        raise ValueError("Could not reach the leaderboard. Check the public board before retrying.") from None
    finally:
        conn.close()


def private_bytes(path, limit):
    # Reject shared files or symlinks before reading local credentials.
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    if path.is_symlink():
        raise ValueError("A private file cannot be a symlink.")
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_size > limit or
                (os.name == "posix" and (info.st_uid != os.getuid() or info.st_mode & 0o077))):
            raise ValueError("Check the permissions and size of your private file.")
        return stream.read(limit + 1)


def save_session(file, uid, token, first):
    # Store a per-year refresh token. Never overwrite a concurrent first sign-up.
    fd, temp = tempfile.mkstemp(dir=file.parent, prefix=".wrapped-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump({"uid": uid, "token": token}, out)
            out.flush()
            os.fsync(out.fileno())
        if first:
            try:
                os.link(temp, file)
            except FileExistsError:
                raise ValueError("Another publish started. Retry using the saved CLI identity.") from None
        else:
            os.replace(temp, file)
    finally:
        Path(temp).unlink(missing_ok=True)


def session(home, year, create):
    file = home / f"identity-{year}.json"
    previous = None
    try:
        previous = json.loads(private_bytes(file, 16384))
        if (not isinstance(previous, dict) or not isinstance(previous.get("token"), str)
                or not previous["token"] or not isinstance(previous.get("uid"), str)):
            raise ValueError("Invalid local publishing identity.")
    except FileNotFoundError:
        if not create:
            raise ValueError("No CLI identity for that year. Use the profile you joined with.") from None
    config = request(SITE, "/wrapped/config.json")
    key = config.get("apiKey")
    if config.get("projectId") != DOCUMENTS.split("/")[1] or not isinstance(key, str) or not re.fullmatch(r"[\w-]{20,100}", key):
        raise ValueError("Unexpected project configuration.")
    if previous:
        result = request(REFRESH, "/v1/token?key=" + key, "POST",
                         {"grant_type": "refresh_token", "refresh_token": previous["token"]})
        uid, access, refresh = (result.get(k) for k in ("user_id", "id_token", "refresh_token"))
        if uid != previous["uid"]:
            raise ValueError("Unexpected publishing identity.")
    else:
        result = request(AUTH, "/v1/accounts:signUp?key=" + key, "POST", {"returnSecureToken": True})
        uid, access, refresh = (result.get(k) for k in ("localId", "idToken", "refreshToken"))
    if (not all(isinstance(v, str) and v for v in (uid, access, refresh)) or
            not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", uid)):
        raise ValueError("Could not verify your publishing session.")
    if not previous or previous["token"] != refresh:
        save_session(file, uid, refresh, previous is None)
    return uid, access


def read_report(path, home):
    try:
        with path.expanduser().open("rb") as fp:
            raw = fp.read(4097)
        if len(raw) > 4096:
            raise ValueError("Choose a personal scan under 4 KB.")
        report = json.loads(raw)
    except (json.JSONDecodeError, UnicodeError):
        raise ValueError("Choose a valid personal scan file.") from None
    year = report.get("year") if isinstance(report, dict) else None
    if type(year) is not int or not 2020 <= year <= today().year:
        raise ValueError("Invalid report year.")
    validate(report, year)
    key = private_bytes(home / "profile.key", 32)
    subject = hmac.new(key, f"{FORMAT}:{year}".encode(), hashlib.sha256).hexdigest()
    if len(key) != 32 or not hmac.compare_digest(report["participant"], subject):
        raise ValueError("Choose a scan generated by this local CLI profile.")
    return report


def run(args, home):
    profile = {}
    details = None
    card = getattr(args, "share_details", None)
    if card is not None and not (args.publish and args.name):
        raise ValueError("Only a named public entry can share usage details.")
    if args.publish is not None:
        if args.name is not None and not valid_name(args.name):
            raise ValueError("Choose a nickname of 1–32 letters, digits, spaces, dots, underscores or hyphens. Anon- is reserved.")
        report = read_report(args.publish, home)
        year = report["year"]
        profile = profile_fields(args)
        if card is not None:
            details = read_card(card, report)
        print(f"Public on {URL}  {args.name or 'Random alias'} · {report['tokens']:,} tokens through {report['through']} UTC")
        extras = []
        if "avatar" in profile:
            extras.append("160px avatar")
        for key, label in (("x", "X"), ("tiktok", "TikTok")):
            if key in profile:
                extras.append(f"{label} @{profile[key]}")
        print("Public profile · " + (" · ".join(extras) or "No avatar or social handles"))
        if details is not None:
            print(f"Public details · Exact daily UTC token counts for {len(details['days'])} measured days.")
            if details.get("activeOnly"):
                print(f"Public activity · {len(details['activeOnly'])} additional dates with unknown token counts.")
            for key in ("tools", "models"):
                print("Public " + key + " · " + " · ".join(f"{label} {n:,}" for label, n in details[key]))
        else:
            print("No daily, tool or model breakdown will be shared.")
        print("Publishing replaces the previous profile and usage details. Omitted fields will be removed.")
        if args.anonymous:
            print("Switching to a random alias keeps the same public link. Earlier names may still be linkable.")
        print("A private yearly profile hash prevents duplicate entries. Keep your CLI identity to edit or leave.")
    else:
        year, report = args.withdraw, None
        if not 2020 <= year <= today().year:
            raise ValueError("Choose a valid year.")
        print(f"Remove the {year} score submitted by this CLI profile from {URL}")
    if not args.confirm:
        print("Preview only. No network request. Add --confirm to approve this action.")
        return
    uid, access = session(home, year, report is not None)

    def call(method, path, data=None):
        if not (path == ":commit" or path.startswith(f"/wrappedYears/{year}/")):
            raise ValueError("Unexpected resource path.")
        return request(DB, "/v1/" + DOCUMENTS + quote(path, safe="/:"), method, data, access)

    result = sync(call, uid, year, report, args.name, profile=profile, details=details)
    if result is None:
        print(f"No public CLI entry remains for {year}.")
    else:
        print(f"Published {result['name']} · {result['tokens']:,} tokens")
        print(f"Your public ranking · {result['url']}")
