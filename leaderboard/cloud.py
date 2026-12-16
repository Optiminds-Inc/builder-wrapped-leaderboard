"""Opt-in account totals from the official Codex CLI, for dates missing from local usage."""

from datetime import date
import json
import subprocess
import tempfile
from threading import Timer

from .personal import MAX_COUNT


class UsageUnavailable(ValueError):
    """An error safe to print without any server response or account details."""


def _call(process, request_id, method, params):
    request = {"id": request_id, "method": method, "params": params}
    process.stdin.write(json.dumps(request) + "\n")
    process.stdin.flush()
    # Ignore unrelated server notifications. Never log account or server payloads.
    for _ in range(128):
        line = process.stdout.readline(1024 * 1024)
        if not line.endswith("\n"):
            break
        reply = json.loads(line)
        if not isinstance(reply, dict) or "method" in reply or reply.get("id") != request_id:
            continue
        if "error" in reply or not isinstance(reply.get("result"), dict):
            break
        return reply["result"]
    raise UsageUnavailable("Codex account usage unavailable. Check the installed CLI and its sign-in.")


def _request():
    # Use a neutral directory, the existing CLI login and a private stdio connection.
    # This never opens a port, starts a model turn or requests an access token.
    with tempfile.TemporaryDirectory() as work, subprocess.Popen(
        ["codex", "app-server", "--listen", "stdio://"], cwd=work,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, encoding="utf-8",
    ) as process:
        timer = Timer(30, process.kill)
        timer.daemon = True
        timer.start()
        try:
            _call(process, 1, "initialize", {
                "clientInfo": {"name": "builder_wrapped", "title": "Builder Wrapped", "version": "0.1.0"},
                "capabilities": {"experimentalApi": True},
            })
            process.stdin.write('{"method":"initialized"}\n')
            return _call(process, 2, "account/usage/read", {})
        finally:
            timer.cancel()
            try:
                process.stdin.close()
                process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                process.kill()


def _daily(response, year, through):
    # The account service does not guarantee UTC alignment, tool isolation or
    # a complete history. Keep bucket labels exactly as supplied.
    buckets = response.get("dailyUsageBuckets")
    if buckets is None:
        raise UsageUnavailable("Codex returned no daily breakdown. Lifetime totals are excluded.")
    if not isinstance(buckets, list):
        raise ValueError
    days = {}
    for bucket in buckets:
        day, count = bucket["startDate"], bucket["tokens"]
        stamp = date.fromisoformat(day)
        if stamp.isoformat() != day or type(count) is not int or not 0 <= count <= MAX_COUNT:
            raise ValueError
        if stamp.year == year and stamp <= through and days.setdefault(day, count) != count:
            raise ValueError
    if sum(days.values()) > MAX_COUNT:
        raise ValueError
    return dict(sorted(days.items()))


def codex_account(year, through):
    """Return per-date account counts only. Never substitute a lifetime estimate."""
    try:
        return _daily(_request(), year, through)
    except UsageUnavailable:
        raise
    except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError):
        raise UsageUnavailable("Could not verify daily Codex account usage. Continuing locally.") from None
