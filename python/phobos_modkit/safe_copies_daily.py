"""Safe copies of everything, every day (1.71.0; the owner's word of 22 Nov 2026). Game-free.

`run-all` runs every list in every repository on the owner's games list (D'thorga Companion's games.json): each repository's own
list (config/safe-copies.json) and every game's list it keeps (config/safe-copies/<game>.json), so a new game or repository joins
the daily run by being on the list, with nothing to add here. With `--settle`, files written in the last two minutes wait for the
next run, as a game may be saving; with `--verify`, every copy is hashed again afterwards. What it did is kept for the Companion
in its folder (safe-copies/last-run-all.json).

`schedule` sets the daily run as a Windows scheduled task of the owner's own (no administrator, no password): at the time they
choose, caught up at the next sign-in when the PC was off, never two at once, at low priority and with no window. It runs this
copy of the kit, with the Python that set it.

**Several runs a day, if the owner wants** (1.270.0; the owner, 16 Dec 2026: "there needs to be a sub-setting for it to run
multiple times a day, for if the user desires"): `schedule --at HH:MM --times N` runs it N times a day, evenly from that time (N one
of TIMES), through the task's own repetition. A run of several a day checks every copy (`--verify-daily`) only when the last check
is 20 hours old or more, since hashing every copy takes long on the Workshop sets.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from xml.etree import ElementTree

from . import __version__, games_list, safe_copies as sc, safe_copies_packing as packing
from .games_list import GAMES, games_file  # noqa: F401  (kept here for the callers that import them from this module)
from .paths import companion_data
from .progress import silent

TASK = "D'thorga Safe Copies"
TIME = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
LIMIT = "PT3H"                        # a run that has not ended in three hours is stopped; the next day's starts afresh
TASK_NS = "http://schemas.microsoft.com/windows/2004/02/mit/task"
NO_WINDOW = 0x08000000
TIMES = (1, 2, 3, 4, 6, 8, 12)       # runs a day: each divides the day into whole hours (agent default)
VERIFY_EVERY_H = 20                  # --verify-daily checks every copy when the last check is this old (agent default)
INTERVAL = re.compile(r"^PT(\d+)H$")


class DailyError(sc.SafeCopiesError):
    """A request about the daily run this module refuses, with the reason in words."""


def repositories(path):
    """Every repository folder on a games list, each once, in the list's order (games_list, since 1.109.0)."""
    try:
        return games_list.repositories(path)
    except games_list.GamesListError as error:
        raise DailyError(str(error)) from None


def lists_in(repository):
    """(repository, game) for each list a repository keeps: None for its own, else the game's name."""
    found = [(repository, None)] if sc.list_path(repository).is_file() else []
    folder = Path(repository) / sc.LISTS
    if folder.is_dir():
        found += [(repository, path.stem) for path in sorted(folder.glob("*.json")) if sc.NAME.match(path.stem)]
    return found


def daily_record(environ=None):
    return companion_data(environ) / "safe-copies" / "last-run-all.json"


def verify_due(environ=None, now=None):
    """Whether the last run-all's check of every copy is VERIFY_EVERY_H hours old or more (or never ran), and when it was."""
    last = (last_run_all(environ) or {}).get("verified")
    try:
        age = (sc._now(now) - datetime.fromisoformat(last)).total_seconds() / 3600 if last else None
    except (TypeError, ValueError):
        age = None
    return age is None or age >= VERIFY_EVERY_H, last


def run_all(environ=None, games=None, settle=False, verify=False, push=True, now=None, progress=None, runner=None,
            verify_daily=False):
    """Runs every list on the games list, one after another, then checks every copy if asked (with verify_daily, only when the
    last check is VERIFY_EVERY_H hours old). A list that is refused, or a repository that is not there, is a row of its own; the
    others still run."""
    progress = progress or silent()
    verified = None
    if verify_daily and not verify:
        verify, verified = verify_due(environ, now)
    path = games_file(games, environ)
    rows = []
    for repository in repositories(path):
        if not Path(repository).is_dir():
            rows.append({"repository": Path(repository).name, "game": None, "ok": False, "problem": "not on this PC"})
            continue
        for root, game in lists_in(repository):
            row = {"repository": Path(root).name, "game": game, "ok": True, "copied": 0, "bytes": 0, "failed": 0, "notes": []}
            try:
                collection, results = sc.run(root, environ, push=push, now=now, progress=progress, runner=runner, game=game,
                                             settle=settle)
            except sc.SafeCopiesError as refused:
                row.update(ok=False, problem=str(refused))
            else:
                row.update(game=collection.game, notes=collection.notes[:sc.SHOWN],
                           copied=sum(len(r["copied"]) for r in results),
                           bytes=sum(c["bytes"] for r in results for c in r["copied"]),
                           failed=sum(len(r["failed"]) + len(r["warnings"]) for r in results))
                row["ok"] = not row["failed"]
            rows.append(row)
    packed = pack_all(environ, games, apply=True, now=now, progress=progress, limit_s=packing.DAILY_LIMIT_S, daily=True)
    old = put_away_old(environ, packed, now)
    small = keep_small(environ, games, now, progress)
    checked = sc.verify(environ, None, progress) if verify else None
    summary = {"time": sc._iso(now), "kit": __version__, "games": str(path), "lists": rows, "settled": settle,
               "packed": packed, "putAway": old, "small": small, "checked": checked, "verified": sc._iso(now) if verify else verified,
               "ok": all(r["ok"] for r in rows) and not any(c["problems"] for c in checked or [])}
    sc._write_json(daily_record(environ), summary)
    return summary


def _game_of(root):
    """The game a repository's own list names, or None when the list does not read (pack_earlier then says why)."""
    try:
        return sc.load_config(root).game
    except sc.SafeCopiesError:
        return None


def pack_all(environ=None, games=None, apply=False, root=None, game=None, now=None, progress=None, limit_s=None, daily=False,
             blocked=None):
    """Packs earlier copies for every list whose sets say so (1.336.0), or one repository's, or one game's. `limit_s` is for all of
    them together. Returns {applied, refused, freedRecords, lists}; a list packing nothing is left out."""
    rows, start, refused, last = [], time.monotonic(), None, None
    for repository in [Path(root)] if root else repositories(games_file(games, environ)):
        for at, name in lists_in(repository) if Path(repository).is_dir() else ():
            if refused:
                break
            if game and name != game and (name or _game_of(at)) != game:
                continue
            left = None if limit_s is None else max(0, limit_s - (time.monotonic() - start))
            try:
                found = sc.pack_earlier(at, environ, name, apply, now, progress, left, daily, blocked)
            except sc.SafeCopiesError as error:
                rows.append({"repository": Path(at).resolve().name, "game": name, "problem": str(error)})
                continue
            if found is not None:
                rows.append({"repository": Path(at).resolve().name, **found})
                refused = found["refused"]
                last = at
    freed = sc.pack_run_records(last, environ) if apply and last and not refused else 0
    return {"applied": apply and not refused, "refused": refused, "freedRecords": freed, "lists": rows}


def put_away_old(environ, packed, now=None, blocked=packing.why_not_now):
    """Keeps old recordings smaller (cleanup.put_away, 1.336.0) after the copies are packed: only once the owner has started packing,
    and by the same rules on when. Never fails the run."""
    from . import cleanup
    started = any(row.get("started") for row in packed["lists"])
    if not started or packed["refused"] or blocked():
        return []
    try:
        return cleanup.put_away(environ, now=now.timestamp() if now else None, blocked=blocked)
    except (OSError, ValueError, RuntimeError):
        return []


def keep_small(environ=None, games=None, now=None, progress=None):
    """Keeps large files written since the last run small in place (safe_copies_small, 1.341.0), once the owner has started that.
    Never fails the run."""
    from . import safe_copies_small as small
    try:
        return small.small(environ, games, apply=True, daily=True, now=now, limit_s=small.DAILY_LIMIT_S, progress=progress)
    except (OSError, ValueError, RuntimeError) as error:
        return {"applied": False, "refused": str(error), "places": []}


def last_run_all(environ=None):
    """What the last run-all did, or None."""
    try:
        return json.loads(daily_record(environ).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------- the scheduled task (Windows)

def _windows():
    if sys.platform != "win32":
        raise DailyError("the daily run is a Windows scheduled task; elsewhere, run safe-copies run-all from cron")


def program(python=None):
    """The Python the task runs: the windowless pythonw.exe beside this one when there is one."""
    python = Path(python or sys.executable)
    quiet = python.with_name("pythonw.exe")
    return quiet if quiet.is_file() else python


def _times(times):
    if times not in TIMES:
        raise DailyError(f"{times!r} runs a day is not offered: choose one of {', '.join(map(str, TIMES))}")
    return times


def task_xml(at, games, python=None, folder=None, user=None, today=None, times=1):
    """The task's definition, as Task Scheduler reads it: once a day at `at`, or `times` a day, evenly from it."""
    match = TIME.match(at or "")
    if not match:
        raise DailyError(f"{at!r} is not a time of day as HH:MM, such as 04:00")
    times = _times(times)
    folder = Path(folder or Path(__file__).resolve().parents[1])
    start = datetime.combine(today or datetime.now().date(), datetime.min.time()).replace(hour=int(match[1]),
                                                                                            minute=int(match[2]))
    check = "--verify" if times == 1 else "--verify-daily"
    arguments = f'-m phobos_modkit safe-copies run-all --settle {check} --games "{games}"'
    repeat = ("" if times == 1 else f"\n      <Repetition><Interval>PT{24 // times}H</Interval><Duration>P1D</Duration>"
              "<StopAtDurationEnd>false</StopAtDurationEnd></Repetition>")
    user = user or os.environ.get("USERNAME", "")

    def text(value):
        return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="{TASK_NS}">
  <RegistrationInfo>
    <Author>{text(user)}</Author>
    <Description>Safe copies of what cannot be made again, every day (phobos-modkit {__version__}, safe-copies schedule).</Description>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>{start.isoformat(timespec="seconds")}</StartBoundary>{repeat}
      <Enabled>true</Enabled>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{text(user)}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <ExecutionTimeLimit>{LIMIT}</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{text(program(python))}</Command>
      <Arguments>{text(arguments)}</Arguments>
      <WorkingDirectory>{text(folder)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def _schtasks(*arguments, run=subprocess.run):
    return run(["schtasks", *arguments], capture_output=True, text=True, check=False,
               creationflags=NO_WINDOW if sys.platform == "win32" else 0)


def schedule_set(at, games, run=subprocess.run, python=None, folder=None, times=1):
    """Sets (or moves) the daily run to `at`, HH:MM local time, `times` a day."""
    _windows()
    definition = task_xml(at, games, python, folder, times=times)
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "task.xml"
        path.write_text(definition, encoding="utf-16")
        done = _schtasks("/Create", "/TN", TASK, "/XML", str(path), "/F", run=run)
    if done.returncode != 0:
        raise DailyError(f"Task Scheduler refused the daily run: {(done.stderr or done.stdout).strip()}")
    return schedule_read(run)


def schedule_off(run=subprocess.run):
    """Removes the daily run; nothing else. Copies already made stay."""
    _windows()
    if schedule_read(run)["set"]:
        done = _schtasks("/Delete", "/TN", TASK, "/F", run=run)
        if done.returncode != 0:
            raise DailyError(f"Task Scheduler would not remove the daily run: {(done.stderr or done.stdout).strip()}")
    return schedule_read(run)


def schedule_read(run=subprocess.run):
    """Whether the daily run is set, at what time, and what it runs."""
    if sys.platform != "win32":
        return {"set": False, "supported": False}
    done = _schtasks("/Query", "/TN", TASK, "/XML", run=run)
    if done.returncode != 0:
        return {"set": False, "supported": True}
    try:
        # schtasks prints the definition as text that still declares UTF-16: read it without the declaration.
        tree = ElementTree.fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", done.stdout or ""))
    except ElementTree.ParseError:
        return {"set": True, "supported": True, "at": None}
    ns = {"t": TASK_NS}
    start = tree.findtext(".//t:CalendarTrigger/t:StartBoundary", default="", namespaces=ns)
    interval = INTERVAL.match(tree.findtext(".//t:CalendarTrigger/t:Repetition/t:Interval", default="", namespaces=ns) or "")
    times = 24 // int(interval[1]) if interval and int(interval[1]) else 1
    enabled = tree.findtext(".//t:Settings/t:Enabled", default="true", namespaces=ns) == "true"
    return {"set": True, "supported": True, "enabled": enabled, "at": start[11:16] or None, "times": times,
            "command": tree.findtext(".//t:Exec/t:Command", default="", namespaces=ns),
            "arguments": tree.findtext(".//t:Exec/t:Arguments", default="", namespaces=ns),
            "folder": tree.findtext(".//t:Exec/t:WorkingDirectory", default="", namespaces=ns)}


def next_run(at, now=None, times=1):
    """When a run set at HH:MM, `times` a day, next starts, as local time."""
    now = now or datetime.now()
    hour, minute = (int(part) for part in at.split(":"))
    moment = now.replace(hour=hour, minute=minute, second=0, microsecond=0) - timedelta(days=1)
    step = timedelta(hours=24 // max(1, times))
    while moment <= now:
        moment += step
    return moment
