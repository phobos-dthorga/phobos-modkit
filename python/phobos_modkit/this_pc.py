"""Which PC wrote a record (1.384.0; phobos-companion's docs/linux-and-servers.md, slice cc-s22 of phobos-rimworld's list). Game-free.

Every record the kit keeps of sessions (a claim, a run, a landing, a message, a lock) names the PC that wrote it, so several PCs can be told apart
once anything reads more than one's.

- **The ID is worked out, never kept in a file**: a folder two PCs share would hold one PC's file for both. It is a sum of the system's own number for
  this installation, so that number itself is written nowhere.
- **A process's number means something only on the PC that gave it.** So a session, a run or a lock of another PC is never called ended here because no
  such process runs on this one. That is a belt beside the braces: **the folder of records is still not to be shared between two PCs.**
- **A record with no PC in it is this one's**: an older kit wrote it here.
"""
from __future__ import annotations

from functools import lru_cache
import hashlib
import os
from pathlib import Path
import platform
import subprocess
import sys

VARIABLE = "PHOBOS_THIS_PC"         # another ID, for tests and for two systems on one PC that must be told apart
MAX_NAME = 60


def _windows():
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
        return winreg.QueryValueEx(key, "MachineGuid")[0]


def _mac():
    told = subprocess.run(["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"], capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL).stdout
    return next((line.split('"')[3] for line in told.splitlines() if "IOPlatformUUID" in line), "")


def _linux(files=("/etc/machine-id", "/var/lib/dbus/machine-id")):
    for file in files:
        try:
            told = Path(file).read_text(encoding="ascii").strip()
        except (OSError, ValueError):
            continue
        if told:
            return told
    return ""


@lru_cache(maxsize=1)
def _own():
    try:
        number = {"win32": _windows, "darwin": _mac}.get(sys.platform, _linux)()
    except (OSError, IndexError, ValueError, subprocess.SubprocessError):
        number = ""
    # The system's number is never passed on, as systemd asks of its own: only a sum of it with words of ours.
    return hashlib.sha256(f"dthorga-pc:{number or platform.node()}".encode("utf-8")).hexdigest()[:12]


def identity(environ=None):
    """This PC's ID: twelve letters and digits, the same at every start."""
    return (os.environ if environ is None else environ).get(VARIABLE) or _own()


def name():
    """What this PC is called on its network."""
    return " ".join(platform.node().split())[:MAX_NAME] or "this PC"


def record(environ=None):
    """What a record keeps of the PC that wrote it."""
    return {"id": identity(environ), "name": name()}


def elsewhere(pc, environ=None):
    """Whether an ID, or what `record` gave, is another PC's. None, as an older kit left it, is this one's."""
    pc = pc.get("id") if isinstance(pc, dict) else pc
    return isinstance(pc, str) and bool(pc) and pc != identity(environ)


def other_name(pc, environ=None):
    """The name of the PC a record came from, where it is another one; else None."""
    if not elsewhere(pc, environ):
        return None
    return (pc.get("name") if isinstance(pc, dict) else None) or "another PC"
