"""Share a minimal annual score using the same atomic writes as the web app."""

import hashlib
import re
import secrets

from .personal import today, validate
from .profile import validate_profile
from .shared import activity_strip, encode_details

DOCUMENTS = "projects/rook-build-home/databases/(default)/documents"
URL = "https://rook.build/wrapped/"


def valid_name(name):
    """Match the public board's non-reserved display name format."""
    return (isinstance(name, str) and name == name.strip()
            and name not in (".", "..") and not name.lower().startswith("anon-")
            and not re.fullmatch(r"__.*__", name)
            and bool(re.fullmatch(r"[\w. -]{1,32}", name)))


def _put(path, fields, previous=None):
    condition = {"updateTime": previous["updateTime"]} if previous else {"exists": False}
    return {"update": {"name": DOCUMENTS + path, "fields": fields}, "currentDocument": condition}


def _delete(path, previous=None):
    condition = {"updateTime": previous["updateTime"]} if previous else {"exists": True}
    return {"delete": DOCUMENTS + path, "currentDocument": condition}


def _strings(**values):
    return {key: {"stringValue": value} for key, value in values.items()}


def _sync(call, uid, year, report, name, extras):
    base = f"/wrappedYears/{year}"
    owner_path = f"{base}/owners/{uid}"
    user = call("GET", owner_path)
    old = key = None
    if user is not None:
        details = user["fields"]
        score_id = details["id"]["stringValue"]
        subject = details["profile"]["stringValue"]
        key = details["nameKey"]["stringValue"]
        if (user["name"] != DOCUMENTS + owner_path
                or not re.fullmatch("[a-f0-9]{32}", score_id)
                or not re.fullmatch("[a-f0-9]{64}", subject)):
            raise ValueError("Invalid board profile.")
        score_path = f"{base}/scores/{score_id}"
        old = call("GET", score_path)
        if not old or old["name"] != DOCUMENTS + score_path:
            raise ValueError("The board entry changed. Please retry.")
        old_name = old["fields"]["name"]["stringValue"]
        if (not (valid_name(old_name) or re.fullmatch("Anon-[A-F0-9]{8}", old_name))
                or old_name.lower() != key):
            raise ValueError("The board entry changed. Please retry.")
    elif report is None:
        raise ValueError("This installation has no published entry for that year.")
    else:
        score_id = secrets.token_hex(16)
        score_path = f"{base}/scores/{score_id}"

    if report is None:
        call("POST", ":commit", {"writes": [
            _delete(score_path, old), _delete(f"{base}/profiles/{subject}"),
            _delete(f"{base}/names/{key}"), _delete(owner_path, user),
        ]})
        if call("GET", owner_path) is not None or call("GET", score_path) is not None:
            raise ValueError("Could not confirm removal. Check the board before trying again.")
        return None

    fingerprint = f"wrapped|{year}|{report['participant']}".encode()
    profile = hashlib.sha256(fingerprint).hexdigest()
    anonymous = name is None
    if old:
        if subject != profile:
            raise ValueError("This installation already manages a different profile for that year.")
        fields = old["fields"]
        if report["through"] < fields["through"]["timestampValue"][:10]:
            raise ValueError("Use a scan at least as recent as your last one.")
        if anonymous and fields["anonymous"]["booleanValue"]:
            name = fields["name"]["stringValue"]
    if name is None:
        name = "Anon-" + secrets.token_hex(4).upper()
    new_key = name.lower()
    # Always derive search fields from the current public values, never from a
    # prior profile. The full replacement also removes any withdrawn handles.
    handles = {key + "Key": extras[key].lower() for key in ("x", "tiktok") if key in extras}
    score = {
        **_strings(name=name, nameKey=new_key, **extras, **handles),
        "anonymous": {"booleanValue": anonymous},
        "tokens": {"integerValue": str(report["tokens"])},
        "through": {"timestampValue": report["through"] + "T00:00:00Z"},
    }
    writes = [_put(score_path, score, old)]
    if not user:
        writes.append(_put(f"{base}/profiles/{profile}", _strings(uid=uid)))
    if key != new_key:
        if key is not None:
            writes.append(_delete(f"{base}/names/{key}"))
        writes.append(_put(f"{base}/names/{new_key}", _strings(uid=uid)))
        writes.append(_put(owner_path, _strings(id=score_id, profile=profile, nameKey=new_key), user))
    call("POST", ":commit", {"writes": writes})
    saved = call("GET", score_path)
    if not saved or saved["name"] != DOCUMENTS + score_path or saved["fields"] != score:
        raise ValueError("Could not confirm the saved score. Check the board before trying again.")
    return {"name": name, "tokens": report["tokens"], "through": report["through"],
            "url": f"{URL}?year={year}&id={score_id}"}


def sync(call, uid, year, report, name, *, profile=None, details=None):
    """Publish or update an entry. A missing report explicitly requests withdrawal."""
    if type(year) is not int or not 2020 <= year <= today().year:
        raise ValueError("Choose a valid year.")
    if not isinstance(uid, str) or not re.fullmatch("[a-zA-Z0-9_-]{1,128}", uid):
        raise ValueError("Invalid board session.")
    if name is not None and (not valid_name(name) or report is None):
        raise ValueError("Choose a valid public display name.")
    if profile is None:
        profile = {}
    validate_profile(profile)
    if profile and name is None:
        raise ValueError("Only a named public entry can include profile fields.")
    if report is not None:
        validate(report, year)
    if details is not None:
        if name is None or report is None:
            raise ValueError("Only a named public entry can share usage details.")
        encoded = encode_details(details, report)
        profile = {**profile, "details": encoded,
                   "activity": activity_strip(details["days"], report["through"], details.get("activeOnly", ()))}
    try:
        return _sync(call, uid, year, report, name, profile)
    except (KeyError, TypeError, AttributeError, IndexError):
        raise ValueError("Unexpected board response. Check your entry before retrying.") from None
