"""Which agent session a command runs in, and whether a session seen earlier still runs (1.364.0; phobos-companion's
docs/session-coordination.md, SC12 to SC16). Game-free.

An agent program says which session a command belongs to in environment variables. Which ones is data, agent-programs.json: a row for
each program. A session is kept as plain data: {"program", "id", "pid" when the program gives its process number, "seen" in UTC, and "pc" (this_pc.py), since a process number of another PC says nothing here}.

A session is never said to have ended, since a closed one can be resumed days later. It is one of three:
- **running**: its process is there, and began before the session was last seen (a number given to another program is told apart).
- **notRunning**: its process has gone, or the same process has since been seen with another session (Claude Code's /clear does that).
- **unknown**: no process number, a session of another PC, or nothing was written down, as by an older kit.

**A hook of ours answers only a program it knows** (1.381.0, slice cc-s21 of phobos-rimworld's list): others read Claude Code's hook files too,
and what an answer means, or silence, is each program's own. `asking` says which program a hook runs in, `at_start` the same for a line that
runs as a session starts, and claude-hooks/lib/guard.js asks as `asking` does, from the same table. **Silence is not "no" everywhere: in JetBrains
Junie a permission hook that says nothing approves.** So no program gets `hookSession` in the table before somebody has read what its silence means.
"""
from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
import json
import os
from pathlib import Path

from . import file_lock, paths, this_pc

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
        found["pc"] = this_pc.identity(environ)
        found["seen"] = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")
        return found
    return None


def asking(data, environ=None):
    """The row of the program whose hook this is, or None where ours have nothing to say. A program started from another's terminal holds that
    one's variables, so the ID in the hook's input must be the variable's own."""
    environ = os.environ if environ is None else environ
    if isinstance(data, dict):
        for program in programs():
            field = program.get("hookSession")
            identity = str(environ.get(program["session"]) or "").strip()
            if field and identity and data.get(field) == identity:
                return program
    return None


def at_start(environ=None):
    """The same for a line that runs as a session starts, which reads no input: by the variable alone."""
    found = current(environ)
    return next((p for p in programs() if found and p["id"] == found["program"] and p.get("hookSession")), None)


def note_files(environ=None):
    """[(the program, its folder of notes, a note)]: what agents wrote down for later sessions, where a program's row says it keeps such notes
    (1.394.0). The project's name in the path is the program's own way of writing its folder."""
    environ = os.environ if environ is None else environ
    home = Path(environ.get("USERPROFILE") or environ.get("HOME") or Path.home())
    found = []
    for program in programs():
        kept = program.get("notes")
        if kept:
            folder = Path(paths.resolve(kept["setting"], kept["variable"], home / kept["folder"], None, environ))
            found += [(program["id"], folder, file) for file in sorted(folder.glob(kept["files"])) if file.is_file()]
    return found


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
    if not isinstance(pid, int) or this_pc.elsewhere(session.get("pc")):
        return UNKNOWN
    seen = seconds(session.get("seen"))
    if not running(pid, seen):
        return NOT_RUNNING
    for other in others:
        if (isinstance(other, dict) and other.get("pid") == pid and same(session, other) is False
                and (seconds(other.get("seen")) or 0) > (seen or 0)):
            return NOT_RUNNING
    return RUNNING
