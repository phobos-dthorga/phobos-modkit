"""Whether a game's Steam library still has what uploading through the Steam client needs (1.275.0). Game-free; reads only.

RimWorld's update of 17 Dec 2026 brought a steam_api64.dll whose ISteamUtils accessor is v011, and D'thorga Companion's Publish
page stopped on "none of the interface versions the tools know" (the owner's screen note, "I have no idea what's going on ;_;";
their wish the same day: "add the update-check warning too"). client.py now tries any version; this says beforehand, from the
library's file and never by loading it, what the next upload will meet:

- `missing`: a function the uploader binds that the library does not export. Publish will stop on it: a fault for the kit.
- `newer`: an accessor newer than the tools were last checked with (client.READ_WITH). Publish should still work, since every
  function is bound by its own unversioned name; the first upload confirms it, then READ_WITH moves up.
- `none`: no accessor of a family at all. Publish will stop.
- `ok`: what the tools were checked with.

Which functions the uploader binds is learned from client.Library itself, by handing it a recorder in place of the library, so
the list here cannot drift from the code. Export names are found as the null-ended strings of the file's name table (a Mach-O
library writes them with a leading underscore), not by parsing the executable format, which no check here needs.

A game's own tool calls `check(client.library_path(game_folder))`: rimworld-update-check's `steam` answer is the first. A next
game needs only its game folder.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re

from . import client

ACCESSOR = re.compile(rb"SteamAPI_Steam(UGC|Utils)_v(\d{3})(?=\x00)")
FAMILIES = {"UGC": "SteamUGC", "Utils": "SteamUtils"}
ACCESSOR_NAME = re.compile(r"^SteamAPI_Steam(UGC|Utils)_v\d{3}$")


class _Recorder:
    """Stands in for a loaded library: every name asked for is noted and answered with a function that does nothing."""

    def __init__(self):
        self.asked = []

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        self.asked.append(name)
        return _Nothing()


class _Nothing:
    restype = argtypes = None

    def __call__(self, *args):
        return None


def bound_functions():
    """Every function the Steam client tools bind, by name, accessors left out: (required, optional)."""
    recorder = _Recorder()
    client.Library(None, dll=recorder).bind_upload().bind_gallery()
    names = list(dict.fromkeys(n for n in recorder.asked if not ACCESSOR_NAME.match(n)))
    return [n for n in names if n not in client.OPTIONAL], [n for n in names if n in client.OPTIONAL]


def exports(data):
    """The accessor versions a library's bytes offer, newest first, by family: {"SteamUGC": [21], "SteamUtils": [11]}."""
    found = {family: set() for family in FAMILIES.values()}
    for kind, number in ACCESSOR.findall(data):
        found[FAMILIES[kind.decode()]].add(int(number))
    return {family: sorted(numbers, reverse=True) for family, numbers in found.items()}


def _has(data, name):
    encoded = name.encode()
    return b"\x00" + encoded + b"\x00" in data or b"\x00_" + encoded + b"\x00" in data


def check(path, read_with=None):
    """What an upload through this library would meet. `path` None: the game's library was not found."""
    read_with = client.READ_WITH if read_with is None else read_with
    if path is None or not Path(path).is_file():
        return {"status": "absent", "path": str(path) if path else None, "detail": "The game's Steam library was not found: "
                "is the game installed through Steam? Uploading through the Steam client needs it; SteamCMD does not."}
    path = Path(path)
    data = path.read_bytes()
    offered = exports(data)
    required, optional = bound_functions()
    missing = [n for n in required if not _has(data, n)]
    newer = {family: numbers[0] for family, numbers in offered.items() if numbers and numbers[0] > read_with[family]}
    empty = [family for family, numbers in offered.items() if not numbers]
    status = "missing" if missing else "none" if empty else "newer" if newer else "ok"
    changed = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%d %H:%M")
    words = {
        "ok": "Every function an upload needs is there, at the versions the tools were checked with.",
        "newer": "Every function an upload needs is there, but Steam's library is newer than the tools were checked with ("
                 + ", ".join(f"{f} v{n:03d}, checked with v{read_with[f]:03d}" for f, n in sorted(newer.items()))
                 + "). Publish should still work; **the first upload confirms it**.",
        "none": f"The library offers no {' or '.join(empty)} accessor at all: **Publish through the Steam client will stop**. "
                "SteamCMD still works.",
        "missing": f"The library lacks {len(missing)} function{'s' if len(missing) != 1 else ''} an upload needs ("
                   + ", ".join(missing) + "): **Publish through the Steam client will stop** until the kit is fixed. "
                   "SteamCMD still works.",
    }
    return {"status": status, "path": str(path), "changed": changed, "offered": offered,
            "chosen": {f: (n[0] if n else None) for f, n in offered.items()}, "readWith": dict(read_with),
            "newer": newer, "missing": missing, "optionalMissing": [n for n in optional if not _has(data, n)],
            "functions": len(required), "detail": words[status]}
