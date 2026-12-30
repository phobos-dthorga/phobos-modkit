"""Which agent session a command runs in, and whether a session seen earlier still runs (1.364.0; phobos-companion's
docs/session-coordination.md, SC12 to SC16). Game-free.

An agent program says which session a command belongs to in environment variables. Which ones is data, agent-programs.json: a row for
each program. A session is kept as plain data: {"program", "id", "pid" when the program gives its process number, "seen" in UTC}.

A session is never said to have ended, since a closed one can be resumed days later. It is one of three:
- **running**: its process is there, and began before the session was last seen (a number given to another program is told apart).
- **notRunning**: its process has gone, or the same process has since been seen with another session (Claude Code's /clear does that).
- **unknown**: no process number, or nothing was written down, as by an older kit.
"""
from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
import json
import os
from pathlib import Path

from . import file_lock

TABLE = Path(__file__).with_name("agent-programs.json")
RUNNING, NOT_RUNNING, UNKNOWN = "running", "notRunning", "unknown"
MAX_ID = 200


@lru_cache(maxsize=1)
def programs():
    """The rows of agent-programs.json."""
    return tuple(json.loads(TABLE.read_text(encoding="utf-8"))["programs"])


def name_of(session):
    """The program's name in words, for a session as it is kept."""
    program = (session or {}).get("program")
    return next((p["name"] for p in programs() if p["id"] == program), program)


def current(environ=None, now=None):
    """The session this command runs in, or None outside every agent program the table knows."""
    environ = os.environ if environ is None else environ
    for program in programs():
        identity = str(environ.get(program["session"]) or "").strip()
        if not identity or len(identity) > MAX_ID:
            continue
        found = {"program": program["id"], "id": identity}
        number = str(environ.get(program.get("process") or "") or "").strip()
        if number.isdecimal() and int(number) > 0:
            found["pid"] = int(number)
        found["seen"] = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")
        return found
    return None


def seconds(when):
    """A kept time as seconds, or None when it cannot be read."""
    try:
        return datetime.fromisoformat(when).timestamp()
    except (TypeError, ValueError):
        return None


def same(a, b):
    """Whether two kept sessions are one: True or False by their IDs, None when either has none."""
    if not (isinstance(a, dict) and isinstance(b, dict) and a.get("id") and b.get("id")):
        return None
    return (a.get("program"), a["id"]) == (b.get("program"), b["id"])


def state(session, others=(), running=file_lock.running):
    """Whether a kept session runs now: running, notRunning or unknown. `others` are sessions seen elsewhere, which show when its
    process went on to another session."""
    pid = session.get("pid") if isinstance(session, dict) else None
    if not isinstance(pid, int):
        return UNKNOWN
    seen = seconds(session.get("seen"))
    if not running(pid, seen):
        return NOT_RUNNING
    for other in others:
        if (isinstance(other, dict) and other.get("pid") == pid and same(session, other) is False
                and (seconds(other.get("seen")) or 0) > (seen or 0)):
            return NOT_RUNNING
    return RUNNING
