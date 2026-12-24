"""Packing the safe copies' earlier copies (1.336.0; cg-s5.2 of phobos-rimworld, CG16 and CG17). Game-free.

    safe-copies pack                   what would be packed, of every list, and about how much room it would free
    safe-copies pack --apply           packs them, on the owner's press; from then on the daily run keeps up with new ones

A save changes a little and is copied whole each time, so its earlier copies fill a disk: 27.8 GB for one game on 23 Dec 2026, of
which zstd keeps about a twentieth. The owner's choice that day: earlier copies are packed, **the newest copy of every file stays
plain**. A list's set says so with `packEarlier`; the others stay as they are.

- **Each file is packed on its own** (packed.py, the one codec): `earlier/<time>/<copy>` becomes `<copy>.zst` beside it, checked by
  reading it back before the plain one goes. Its size, time and SHA-256 are kept in `_safe-copies/earlier.json`, which `verify`
  checks it against.
- **Nothing is packed until the owner has pressed once** (`started` in that file). After it, the daily run packs what is new.
- **Never while a game runs, and never on battery**; one file at a time, one thread, at low priority, and only for so long in one
  run. A run that stops early is taken up by the next.
- **The runs' own records** beyond the newest few are packed too. `state.json` stays plain: every run reads and writes it.
"""
from __future__ import annotations

from dataclasses import dataclass
import ctypes
import json
import os
from pathlib import Path
import sys
import time

from . import packed
from .files import is_link
from .progress import silent

BOOK = "earlier.json"
NOTE = "HOW TO OPEN A PACKED COPY.txt"
FORMAT = 1
LEVEL = 10                   # with a long window; the owner's card of 23 Dec 2026: "a stronger setting". 48 MB of a save: 28 times smaller, 21 at 3
SMALL = 4096                 # a file below a disk cluster frees nothing
RECORDS_PLAIN = 100          # the newest run records stay plain (agent default)
DAILY_LIMIT_S = 20 * 60      # what one daily run may spend packing (agent default)
LOOK_EVERY_S = 20            # how often it asks again whether a game runs or the power went
WRITE_EVERY_S = 5            # how often the record is written while packing; a stop in between is made good by `adopt`
SAMPLE = 16 * 1024 * 1024    # what a preview packs, in memory, to say about how small the rest would be
NOTE_TEXT = """Files here that end in .zst are earlier copies, packed to take less room. The newest copy of every file is never packed.

To put one back, in PowerShell or any terminal:

  python -m phobos_modkit safe-copies restore --set SET --earlier TIME --to FOLDER

Without the kit, any program that opens zstd files will do, such as 7-Zip (version 24.01 or later), PeaZip or the zstd program:

  zstd -d "FILE.zst"

The file that comes out is the copy as it was, byte for byte. ../earlier.json holds each one's size and SHA-256.
"""


# ---------------------------------------------------------------- the two forms of an earlier copy

def read_book(area):
    """What the packing keeps beside the copies: whether the owner started it, and each packed copy's size, time and SHA-256."""
    try:
        data = json.loads((Path(area) / BOOK).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    files = data.get("files")
    return {"format": FORMAT, "started": data.get("started"), "files": files if isinstance(files, dict) else {}}


def write_book(area, book):
    path = Path(area) / BOOK
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + packed.PARTIAL)
    with open(partial, "w", encoding="utf-8", newline="\n") as out:
        json.dump(book, out, indent=1, ensure_ascii=False, sort_keys=True)
        out.write("\n")
        packed.to_disk(out)
    os.replace(partial, path)


def form_of(moment, key, known=()):
    """The file that holds a copy in one earlier folder, plain or packed, or None. `known` is every copy's name: a source file that
    itself ends in .zst is a file of its own, never another one packed."""
    plain = Path(moment) / key
    if plain.is_file() and not is_link(plain):
        return plain
    small = packed.packed_of(plain)
    if key + packed.SUFFIX not in known and small.is_file() and not is_link(small):
        return small
    return None


def remove(area, moment, key, known=()):
    """Lets one earlier copy go, in whichever form it is held (both, after a stopped pack), its record first. Returns the bytes."""
    area, freed = Path(area), 0
    root = (area / "earlier").resolve()
    while (copy := form_of(moment, key, known)) is not None and copy.resolve().is_relative_to(root):
        if packed.is_packed(copy) and copy.name != Path(key).name:
            book = read_book(area)
            if book["files"].pop(f"{Path(moment).name}/{key}", None) is not None:
                write_book(area, book)
        freed += copy.stat().st_size
        copy.unlink()
    return freed


def check(area, progress=None):
    """Hashes every packed earlier copy against its record; returns (checked, problems)."""
    area, problems = Path(area), []
    files = read_book(area)["files"]
    for number, (name, record) in enumerate(sorted(files.items()), 1):
        if progress:
            progress("Checking earlier copies", number, len(files), name)
        path = area / "earlier" / name
        shown = f"earlier/{name}"
        if path.is_file():
            path_sha = packed.sha256_of(path)
        elif packed.packed_of(path).is_file():
            try:
                path_sha = packed.packed_sha256(packed.packed_of(path))
            except (packed.PackError, OSError, EOFError, packed.zstd.ZstdError):
                path_sha = None
        else:
            problems.append({"path": shown, "problem": "missing"})
            continue
        if path_sha != record.get("sha256"):
            problems.append({"path": shown, "problem": "damaged: its hash differs"})
    return len(files), problems


# ---------------------------------------------------------------- whether now is a time to pack

def on_battery():
    """Whether this PC runs on its battery now; False when it has none or nothing says."""
    if sys.platform == "win32":
        class Status(ctypes.Structure):
            _fields_ = [("line", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte), ("saver", ctypes.c_ubyte),
                        ("life", ctypes.c_ulong), ("full", ctypes.c_ulong)]
        status = Status()
        return bool(ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status))) and status.line == 0
    supplies = Path("/sys/class/power_supply")
    mains = []
    for supply in supplies.iterdir() if supplies.is_dir() else ():
        try:
            if (supply / "type").read_text().strip() == "Mains":
                mains.append((supply / "online").read_text().strip())
        except OSError:
            continue
    return bool(mains) and "1" not in mains


def low_priority():
    """Gives way to everything else on the PC from here on. A run already at low priority stays as it is."""
    try:
        if sys.platform == "win32":
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.GetCurrentProcess.restype = ctypes.c_void_p
            kernel.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_ulong)
            kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x00004000)      # BELOW_NORMAL_PRIORITY_CLASS
        elif os.nice(0) < 10:
            os.nice(10)
    except OSError:
        pass


def games_running():
    """The names of any known game's processes running now."""
    from . import games
    from .installs import game_running
    return game_running(games.processes())


def why_not_now(running=games_running, battery=on_battery):
    """Why packing waits, in words, or None."""
    found = running()
    if found:
        return f"a game is running ({', '.join(found)})"
    return "the PC is on battery" if battery() else None


# ---------------------------------------------------------------- what waits, and packing it

@dataclass
class Waiting:
    moment: Path
    key: str
    size: int

    @property
    def name(self):
        return f"{self.moment.name}/{self.key}"


def waiting(area, game, sets, state=None):
    """The plain earlier copies of a game's sets that would be packed, largest gain first: a stopped run has then done the most."""
    earlier, found = Path(area) / "earlier", []
    for moment in sorted(earlier.iterdir()) if earlier.is_dir() else ():
        if not moment.is_dir() or is_link(moment):
            continue
        for name in sets:
            folder = moment / game / name
            for path in folder.rglob("*") if folder.is_dir() and not is_link(folder) else ():
                if path.suffix in (packed.SUFFIX, packed.PARTIAL) or is_link(path) or not path.is_file():
                    continue
                size = path.stat().st_size
                key = path.relative_to(moment).as_posix()
                if size >= SMALL and key + packed.SUFFIX not in (state or ()):
                    found.append(Waiting(moment, key, size))
    return sorted(found, key=lambda one: (-one.size, one.name))


def estimate(found):
    """About how many bytes these would take packed: from the first part of the largest, packed in memory. None with nothing to
    look at. A guess for a preview, shown as one."""
    if not found:
        return None
    with open(found[0].moment / found[0].key, "rb") as plain:
        piece = plain.read(SAMPLE)
    share = len(packed.zstd.compress(piece, options=packed.options(LEVEL, True))) / len(piece)
    return round(sum(one.size for one in found) * share)


def held(area, game, sets):
    """What is packed already: {files, plain (bytes before), packed (bytes now)}."""
    totals = {"files": 0, "plain": 0, "packed": 0}
    for name, record in read_book(area)["files"].items():
        parts = name.split("/")
        if len(parts) >= 4 and parts[1] == game and parts[2] in sets:
            totals["files"] += 1
            totals["plain"] += int(record.get("size") or 0)
            totals["packed"] += int(record.get("packed") or 0)
    return totals


def _pack_one(one):
    """Packs one copy; returns its record. A packed file beside the plain one, from a stopped run, is kept only if it is the same."""
    plain = one.moment / one.key
    target = packed.packed_of(plain)
    found = plain.stat()
    sha = packed.sha256_of(plain)
    if target.exists():
        try:
            same = packed.packed_sha256(target) == sha
        except (OSError, EOFError, packed.zstd.ZstdError):
            same = False
        (plain if same else target).unlink()
    if plain.exists():
        packed.pack(plain, LEVEL, long=True)
    return {"size": found.st_size, "mtime_ns": found.st_mtime_ns, "sha256": sha, "packed": target.stat().st_size}


def adopt(area, game, sets, state=None):
    """Records packed copies the book does not name: a run was stopped between packing one and writing it down. Returns how many."""
    area, book, added = Path(area), read_book(area), 0
    earlier = area / "earlier"
    for moment in sorted(earlier.iterdir()) if earlier.is_dir() else ():
        for name in sets:
            folder = moment / game / name
            for path in folder.rglob(f"*{packed.SUFFIX}") if folder.is_dir() and not is_link(folder) else ():
                key = path.relative_to(moment).as_posix()
                plain = key[:-len(packed.SUFFIX)]
                if key in (state or ()) or f"{moment.name}/{plain}" in book["files"] or not path.is_file() \
                        or path.with_name(path.name[:-len(packed.SUFFIX)]).exists():
                    continue
                try:
                    sha, size = packed.packed_sum(path)
                except (OSError, EOFError, packed.zstd.ZstdError):
                    continue                # not whole: `verify` and a look at the folder are for that, never a guess here
                found = path.stat()
                book["files"][f"{moment.name}/{plain}"] = {"size": size, "mtime_ns": found.st_mtime_ns, "sha256": sha,
                                                           "packed": found.st_size}
                added += 1
    if added:
        write_book(area, book)
    return added


def pack(area, found, when, limit_s=None, progress=None, blocked=why_not_now, clock=time.monotonic):
    """Packs the copies in `found`, one after another, and marks the packing as started. Stops, leaving the rest for a later run,
    when a game starts, the power goes or `limit_s` seconds have passed. Returns {files, plain, packed, left, stopped, failed}."""
    area, progress = Path(area), progress or silent()
    done = {"files": 0, "plain": 0, "packed": 0, "left": len(found), "stopped": None, "failed": []}
    book = read_book(area)
    if not book["started"]:
        book["started"] = when
        write_book(area, book)
    note = area / "earlier" / NOTE
    if found and not note.is_file():
        note.write_text(NOTE_TEXT, encoding="utf-8")
    packed.sweep(area / "earlier")
    start = looked = written = clock()
    for number, one in enumerate(found, 1):
        now = clock()
        if limit_s is not None and now - start >= limit_s:
            done["stopped"] = "its time for one run is up"
        elif now - looked >= LOOK_EVERY_S:
            looked, done["stopped"] = now, blocked()
        if done["stopped"]:
            break
        progress("Packing earlier copies", number, len(found), one.key)
        try:
            record = _pack_one(one)
        except (OSError, packed.PackError) as error:
            done["failed"].append({"path": f"earlier/{one.name}", "error": str(error)})
            continue
        finally:
            done["left"] -= 1
        book["files"][one.name] = record
        if clock() - written >= WRITE_EVERY_S:
            write_book(area, book)
            written = clock()
        done["files"] += 1
        done["plain"] += record["size"]
        done["packed"] += record["packed"]
    if done["files"]:
        write_book(area, book)
    return done


def pack_records(area, keep=RECORDS_PLAIN):
    """Packs the oldest run records, keeping the newest `keep` plain; returns the bytes freed."""
    freed = 0
    for path in sorted((Path(area) / "runs").glob("*.json"))[:-keep]:
        size = path.stat().st_size
        try:
            freed += size - packed.pack(path).stat().st_size
        except (OSError, packed.PackError):
            continue
    return freed
