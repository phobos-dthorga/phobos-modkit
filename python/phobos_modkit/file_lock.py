"""One lock file shared by separate runs of the kit, so two runs never change the same thing at once (1.70.2). Game-free.

A lock is a file created only if it is not there; whoever created it holds it until it is deleted. A run waits up to `wait_s` for
another to let go, and breaks a lock older than `stale_s`, which a run that stopped without letting go left behind. The file says
which process holds it, so a lock whose process has ended is broken at once (1.175.1): D'thorga Companion ends its own reading
tools as it closes, and the next run would otherwise wait on one that is gone. Since 1.363.0 that holds for a build's lock too, which
names its process as JSON: a stopped gate used to hold every later one up for a quarter of an hour. The claims
board, safe copies' destinations, the build of the kit's C# tools and a repository's builds (build_lock, 1.103.0) each hold one.

A run that waits says so on its progress lines, every few seconds, with the process it waits for (1.309.0): a program watching it can
then tell a run that waits its turn from one that is stuck, and which run is in the way.
"""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import sys
import threading
import time

from . import this_pc
from .progress import Progress

POLL_S = 0.05
# A run says it waits once it has waited this long, and again each time this long passes.
SAY_EVERY_S = 3.0
# Windows can refuse a rename or a delete for a moment while a virus scanner or the indexer holds a file just written.
HELD_TRIES = 50
HELD_WAIT_S = 0.02
# What a lock file of an older kit starts with, before the process holding it. Since 1.384.0 it is JSON, as build_lock's always was, which kits from
# 1.363.0 on read too, and names the PC: another PC's process is never looked for here. A lock that says anything else is judged by its age alone.
HOLDER = "process "
# How many polls between two looks at whether the holder still runs.
POLLS_A_LOOK = 20
# How a name from `own_name` ends, its last ending aside: the process and the thread.
OWN_NAME = re.compile(r"\.(\d+)-\d+$")


class LockBusy(RuntimeError):
    """Another run held the lock for longer than this one would wait."""


def patiently(step, sleep=time.sleep, tries=HELD_TRIES):
    """Runs a file step, trying again (for up to a second, unless told otherwise) while Windows says another program holds the file."""
    for attempt in range(tries):
        try:
            return step()
        except PermissionError:
            if attempt == tries - 1:
                raise
            sleep(HELD_WAIT_S)
    return None


def own_name(target, ending=".building"):
    """A name beside `target` that no other run or thread uses, to make something under before it is moved into place."""
    target = Path(target)
    return target.with_name(f"{target.name}.{os.getpid()}-{threading.get_ident()}{ending}")


def abandoned(path, stale_s, now=time.time):
    """Whether something made under `own_name` was left by a run that ended, or, when its name says no process, is older than
    `stale_s`."""
    path = Path(path)
    try:
        since = path.stat().st_mtime
    except OSError:
        return False
    own = OWN_NAME.search(path.stem)
    if own:
        return not running(int(own.group(1)), since)
    return now() - since > stale_s


def _look_windows(pid):
    """(whether the process is there, when it began in seconds or None)."""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel.GetProcessTimes.argtypes = (wintypes.HANDLE,) + (ctypes.POINTER(wintypes.FILETIME),) * 4
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    limited_information, no_such_process, still_active = 0x1000, 87, 259
    handle = kernel.OpenProcess(limited_information, False, pid)
    if not handle:
        return ctypes.get_last_error() != no_such_process, None    # there, but not ours to ask: it runs
    try:
        code = wintypes.DWORD()
        if kernel.GetExitCodeProcess(handle, ctypes.byref(code)) and code.value != still_active:
            return False, None
        times = [wintypes.FILETIME() for _ in range(4)]
        if kernel.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
            return True, ((times[0].dwHighDateTime << 32) + times[0].dwLowDateTime) / 1e7 - 11644473600
        return True, None
    finally:
        kernel.CloseHandle(handle)


def _began_linux(pid, proc=Path("/proc")):
    """When a process began, from Linux's own files; None without them (macOS)."""
    try:
        since_boot = int((proc / str(pid) / "stat").read_text(encoding="utf-8", errors="replace").rpartition(")")[2].split()[19])
        boot = next(int(line.split()[1]) for line in (proc / "stat").read_text(encoding="utf-8").splitlines() if line.startswith("btime "))
        return boot + since_boot / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration, AttributeError):
        return None


def _look(pid):
    """(whether the process is there, when it began in seconds, or None where that cannot be told)."""
    try:
        if sys.platform == "win32":
            return _look_windows(pid)
        os.kill(pid, 0)
    except ProcessLookupError:
        return False, None
    except (OSError, AttributeError, ValueError, OverflowError):
        return True, None
    return True, _began_linux(pid)


def began(pid):
    """When a running process began, in seconds, or None when it has gone or cannot be told (1.364.0)."""
    return _look(pid)[1]


def running(pid, since=None):
    """Whether the process is still there and, on Windows and Linux, began before `since` (seconds), since numbers are used again.
    True whenever that cannot be told."""
    if pid == os.getpid():
        return True
    there, start = _look(pid)
    # Begun after `since`: another process was given its number. Linux counts its boot time in whole seconds, so two are allowed.
    return there and (since is None or start is None or start <= since + 2)


def _left_behind(lock):
    """Whether the process a lock names has ended. False when the lock names none, or is gone."""
    try:
        said, since = lock.read_text(encoding="utf-8"), lock.stat().st_mtime
    except (OSError, ValueError):
        return False
    pid = _named(said)
    if pid is None or this_pc.elsewhere(_pc(said)) or running(pid, since):
        return False
    try:
        return lock.read_text(encoding="utf-8") == said            # still the same one, not a new holder's
    except (OSError, ValueError):
        return False


def holder(lock):
    """The number of the process a lock names, or None."""
    try:
        return _named(Path(lock).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _named(said):
    """The number of the process a lock's words name, or None: written by `_take`, or as `pid` by build_lock."""
    if said.startswith(HOLDER):
        number = said[len(HOLDER):].strip()
        return int(number) if number.isdecimal() else None
    try:
        pid = json.loads(said).get("pid")
    except (ValueError, AttributeError):
        return None
    return pid if isinstance(pid, int) else None


def _pc(said):
    """The PC a lock's words name, or None."""
    try:
        return json.loads(said).get("pc")
    except (ValueError, AttributeError):
        return None


def _take(lock):
    handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.write(handle, (json.dumps({"pid": os.getpid(), "pc": this_pc.identity()}) + "\n").encode("utf-8"))
    finally:
        os.close(handle)


@contextmanager
def held(lock, wait_s, stale_s, poll_s=POLL_S, clock=time.monotonic, now=time.time, sleep=time.sleep, busy=None, say=None):
    """Holds the lock file `lock` while the block runs; raises LockBusy when another run holds it past `wait_s`.

    `busy()`, when given, is called once, the first time this run has to wait, so a program can say why it is not moving
    (1.277.0: a progress bar sat still for minutes while another run held a lock, and the owner read it as stalled).
    `say` is the Progress a wait is told on, by default the program's own, which is silent unless someone asked for progress."""
    lock = Path(lock)
    lock.parent.mkdir(parents=True, exist_ok=True)
    began = clock()
    deadline, say_at, said = began + wait_s, began + SAY_EVERY_S, False
    say = say or Progress()
    polls = 0
    while True:
        try:
            _take(lock)
            break
        except (FileExistsError, PermissionError):
            # Windows answers PermissionError, not FileExistsError, while a lock just let go is still being deleted: busy either way.
            try:
                if now() - lock.stat().st_mtime > stale_s or (polls % POLLS_A_LOOK == 0 and _left_behind(lock)):
                    lock.unlink(missing_ok=True)
                    continue
            except OSError:
                continue
            if clock() >= deadline:
                raise LockBusy(str(lock)) from None
            if busy and polls == 0:
                busy()
            if clock() >= say_at:
                say.waiting(holder(lock), f"waited {clock() - began:.0f} s for another run to finish")
                say_at, said = clock() + SAY_EVERY_S, True
            polls += 1
            sleep(poll_s)
    if said:
        say.waiting(None)
    try:
        yield
    finally:
        patiently(lambda: lock.unlink(missing_ok=True), sleep)
