"""Where a game keeps its files, said the same on every PC (1.173.0): a kind of place (its data, saves, screenshots or log), a home every
PC has (LocalLow, Documents, the game's own folder...) and a path inside it. A program that knows a game says it so, as a plugin for
D'thorga Companion does, and never by a full path of somebody's own.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import sys

from .plugins import form

DOCUMENTS = "PHOBOS_DOCUMENTS"
SHELL_FOLDERS = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
DATA, LOG, INSTALL = "data", "log", "install"
PLACES = (DATA, "saves", "screenshots", LOG)
LOGS = (".log", ".txt")
HOMES = ("locallow", "local", "roaming", "documents", "saved-games", "home", INSTALL)
MAX_PLACE, MAX_STEPS = 240, 8
STEP = re.compile(r'(?![ .])[^<>:"/\\|?*]{1,80}(?<![ .])')


def documents_folder(environ=None):
    """The person's Documents folder where Windows keeps it, which may be moved off the home folder (the owner's is in their
    SynologyDrive, 20 Nov 2026, so Documents\\My Games was never found). PHOBOS_DOCUMENTS names it; else Windows' own record of
    it, read only for this process's environment; None when neither says."""
    environ = os.environ if environ is None else environ
    if environ.get(DOCUMENTS):
        return Path(environ[DOCUMENTS])
    if sys.platform != "win32" or environ is not os.environ:
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SHELL_FOLDERS) as key:
            value, _ = winreg.QueryValueEx(key, "Personal")
    except OSError:
        return None
    return Path(os.path.expandvars(value)) if value else None


def own_home(environ=None):
    environ = os.environ if environ is None else environ
    return Path(environ.get("USERPROFILE") or environ.get("HOME") or Path.home())


def plain_place(path):
    """Folder names one inside another, as a game may write them: spaces and any letters, and never a step up or a hidden folder."""
    steps = path.split("/") if isinstance(path, str) else [""]
    return len(path or "") <= MAX_PLACE and len(steps) <= MAX_STEPS and \
        all(STEP.fullmatch(step) and not form.HIDDEN.search(step) and not form.device(step) for step in steps)


def check(kind, home, path):
    """What is wrong with such a place, in words that finish "the place of its saves ..."; None for nothing."""
    if kind not in PLACES:
        return f"is of no kind there is; the kinds are {', '.join(PLACES)}"
    if not isinstance(home, str) or home not in HOMES:
        return f"is in {home!r}; it is one of {', '.join(HOMES)}"
    if not plain_place(path):
        return f"is {path!r}; it is plain folder names with / between them, such as Maker/Game"
    if kind == LOG and not path.lower().endswith(LOGS):
        return "is no log; that is a file ending .log or .txt"
    return None


def folder_of(home, install=None, environ=None):
    """The folder a home is on this PC, or None."""
    own = own_home(environ)
    if home == INSTALL:
        return Path(install) if install else None
    if home == "documents":
        return documents_folder(environ) or own / "Documents"
    return {"locallow": own / "AppData" / "LocalLow", "local": own / "AppData" / "Local", "roaming": own / "AppData" / "Roaming",
            "saved-games": own / "Saved Games", "home": own}[home]


def read(said, kind=None):
    """(kind, home, path) of "saves=locallow:Maker/Game/Saves", or with a kind given of "locallow:Maker/Game"; raises ValueError."""
    given, between, place = said.partition("=") if kind is None else (kind, "=", said)
    home, colon, path = place.partition(":")
    wrong = "is not KIND=HOME:PATH" if not between or not colon else check(given, home, path)
    if wrong:
        raise ValueError(f"the place {said!r} {wrong}")
    return given, home, path


def there(said, install=None, environ=None):
    """{kind: path} of the places that are on this PC, the first of each kind; `said` as `read` takes it."""
    found = {}
    for kind, home, path in map(read, said or ()):
        folder = folder_of(home, install, environ)
        place = folder and folder.joinpath(*path.split("/"))
        if place and kind not in found and (place.is_file() if kind == LOG else place.is_dir()):
            found[kind] = place
    return found
