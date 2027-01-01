"""The crashes of one game that left a file on this PC, each as a time and a plain sentence, for a timeline (1.394.0).

Two places are looked in: where the game leaves its own (`crashes` in `games/<game>/extras.json`, game_extras.py), and Windows' own folder
of crash dumps, where one counts as the game's only when the program that failed ran from the game's own folder: that needs no row for the
game. Copies of one crash, written within two minutes by the game and by Windows, are one crash.

**A crash beside an unexpected shutdown says so** (power_cut.py): when the PC itself stopped, the game may only have been the first to
notice. What a dump says is kept in the kit's cache by the file's name, size and time, as opening one may take seconds. Read only.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import struct

from . import cache as derived, power_cut
from .crash_report import LIBRARY_PREFIXES, CrashReportError
from .crashdump import HEAP_CORRUPTION, STACK_OVERFLOW, DumpError, main_program, read_dump
from .crashdump_cli import SAME_CRASH_NS, opened
from .files import atomic_write
from .game_extras import NAMESPACE, place_of, table_for
from .report import Bullets, Report, Table

READINGS = "crash-readings.json"
READINGS_KEPT = 400
LISTED = 200
SAME_CRASH = timedelta(seconds=SAME_CRASH_NS / 1e9)
#: How near Windows' last note that it was running a crash has to be: the PC stopped a little after that note.
BEFORE_CUT, AFTER_CUT = timedelta(seconds=60), timedelta(seconds=120)
METHOD_LENGTH = 120

SAYS = {
    STACK_OVERFLOW: "its calls went deeper than there was room for (stack overflow)",
    0xC0000005: "it used memory that was not its own (access violation)",
    0xC0000409: "it stopped itself on finding something badly wrong (fail-fast)",
    0xC0000602: "it stopped itself on finding something badly wrong (fail-fast)",
    HEAP_CORRUPTION: "its memory was found damaged, by something that may have run earlier (heap corruption)",
    0xC000001D: "it met an instruction this processor does not know (illegal instruction)",
    0xC0000094: "it divided a number by zero",
    0xC0000006: "Windows could not read part of a file it was using (in-page error)",
    0x80131623: "an error in its own code made it stop itself (.NET fail-fast)",
    0xE06D7363: "an error in its own code was never caught (C++ exception)",
    0xE0434352: "an error in its own code was never caught (.NET exception)",
    0x80000003: "it stopped at a breakpoint, as a program may when its own checks fail",
}
NOT_SAID = "its crash file does not say what failed"
UNREADABLE = "its crash file could not be read"
RAN_AWAY = "a chain of calls never ended and filled its room (stack overflow)"


def _method(crash):
    """The innermost of the game's own methods the crash was inside (else of .NET's), where .NET's crash report names one."""
    named = [frame.name for frame in (crash.crashed.managed if crash and crash.crashed else []) if frame.name]
    own = next((name for name in named if not name.startswith(LIBRARY_PREFIXES)), named[0] if named else "")
    return re.split(r"\(|\[\[", own, maxsplit=1)[0][:METHOD_LENGTH]


def says(code, loop=False, method=""):
    """What failed, in words that finish "the game crashed: ..."."""
    words = RAN_AWAY if code == STACK_OVERFLOW and loop else NOT_SAID if code is None else \
        SAYS.get(code) or f"it failed with the code 0x{code:08X}, which has no plain name here"
    return f"{words}, while in {method}" if method else words


def read_crash(path):
    """{"time" (UTC seconds, or None), "code", "says"} of one crash file."""
    try:
        with opened(path) as (dump, crash):
            summary = read_dump(dump) if dump else None
            code = summary.exception_code if summary else crash.exception_code if crash else None
            return {"time": summary.timestamp if summary and summary.timestamp > 0 else None, "code": code,
                    "says": says(code, bool(summary and summary.loop), _method(crash))}
    except (DumpError, CrashReportError, OSError, ValueError, struct.error):
        return {"time": None, "code": None, "says": UNREADABLE}


class Readings:
    """What each crash file said, kept in the kit's cache, so a dump is opened once."""

    def __init__(self, environ=None):
        self.path = derived.folder(NAMESPACE, None, environ) / READINGS
        try:
            self.kept = dict(json.loads(self.path.read_text(encoding="utf-8"))["files"])
        except (OSError, ValueError, KeyError, TypeError):
            self.kept = {}
        self.changed = False

    def of(self, path, stat):
        key = f"{path.name}|{stat.st_size}|{stat.st_mtime_ns}"
        if key not in self.kept:
            self.kept[key], self.changed = read_crash(path), True
        return self.kept[key]

    def save(self):
        if self.changed:
            newest = dict(list(self.kept.items())[-READINGS_KEPT:])
            try:
                atomic_write(self.path, json.dumps({"schemaVersion": 1, "files": newest}).encode("utf-8"))
            except OSError:
                pass                                # only a memory: the next look opens them again


def windows_folder(environ=None):
    """Windows' own folder of crash dumps, or None."""
    environ = os.environ if environ is None else environ
    if environ.get("PHOBOS_CRASH_DUMPS"):
        return Path(environ["PHOBOS_CRASH_DUMPS"])
    return Path(environ["LOCALAPPDATA"]) / "CrashDumps" if environ.get("LOCALAPPDATA") else None


def inside_folder(folder, path):
    """Whether a Windows path a dump names is inside a folder, by its letters alone: the program may be gone by now."""
    within = str(folder).replace("/", "\\").rstrip("\\").casefold() + "\\"
    return str(path).replace("/", "\\").casefold().startswith(within)


def _files(table, data, install, environ):
    """[(crash file, its stat, whether the game left it itself)], each once."""
    found = {}
    for row in table.get("crashes", ()):
        place = place_of(row["place"], data, install, environ)
        for path in place.glob(row["files"]) if place and place.is_dir() else ():
            found[path] = True
    windows = windows_folder(environ) if install else None
    for path in windows.glob("*.dmp") if windows and windows.is_dir() else ():
        if path not in found and inside_folder(install, main_program(path)):
            found[path] = False
    answer = []
    for path, own in found.items():
        try:
            if path.is_file():
                answer.append((path, path.stat(), own))
        except OSError:
            continue
    return answer


def _near(when, cuts):
    """The unexpected shutdown a crash came beside, or None."""
    return next((cut["lastRunning"] for cut in cuts if cut["lastRunning"] - BEFORE_CUT <= when <= cut["lastRunning"] + AFTER_CUT), None)


def _iso(when):
    return when.isoformat(timespec="seconds")


def crashes(name, app_id=None, data=None, install=None, without=(), environ=None, root=None, cuts=None):
    """(the report, its data) of every crash of one game with a file on this PC, newest first. `cuts` stands for power_cut.cuts."""
    game, table = table_for(name, app_id, without, environ, root)
    title = table["game"]["title"] if game else name
    readings, seen = Readings(environ), []
    for path, stat, own in _files(table, data, install, environ):
        read = readings.of(path, stat)
        when = datetime.fromtimestamp(read["time"] or stat.st_mtime, timezone.utc)
        seen.append({"time": when, "file": path.name, "path": str(path), "bytes": stat.st_size, "code": read["code"],
                     "says": f"{title} crashed: {read['says']}.", "rank": (read["says"] != UNREADABLE, ", while in " in read["says"], own)})
    readings.save()
    found = []
    for one in sorted(seen, key=lambda crash: (crash["time"], crash["file"])):
        if found and one["time"] - found[-1]["time"] <= SAME_CRASH:
            if one["rank"] > found[-1]["rank"]:
                found[-1] = {**one, "time": found[-1]["time"]}
            continue
        found.append(one)
    cuts = (cuts or power_cut.cuts)() if found else []
    for one in found:
        near = _near(one["time"], cuts)
        one["nearShutdown"] = _iso(near) if near else None
        if near:
            one["says"] += " Windows stopped without warning within a minute or two of it, so the PC may be the cause and not the game."
        one["time"] = _iso(one["time"])
        del one["rank"]
    found.reverse()
    answer = {"name": name, "game": game, "crashes": found[:LISTED], "count": len(found)}
    report = Report(f"{title}: {len(found)} crash{'' if len(found) == 1 else 'es'} left a file on this PC")
    if found:
        report.section("Newest first", Table(["When", "What failed", "File"], [[one["time"], one["says"], one["file"]] for one in found[:LISTED]],
                                             total=len(found)))
    else:
        report.section("None", Bullets(["No crash file of this game's was found. One that left no file is not known here."]))
    return report, answer
