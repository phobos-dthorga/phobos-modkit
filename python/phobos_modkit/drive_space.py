"""drive-space: what fills a drive, opened level by level, what changed since the last look, and how full each drive is (1.385.0). Game-free.

    drive-space drives                 every drive of this PC: its room, what is free, whether it is getting full, when it was last looked at
    drive-space look D:                read the whole drive now, keep the answer, and show its first level
    drive-space open D: --at "Videos"  one folder's level from the kept answer, at once
    drive-space changed D:             what grew and shrank between the last two looks

It only reads, and deletes nothing: what may go stays with `cleanup` and the person. A look keeps its answer in the tool kit's cache, a few
megabytes, with the drive's earlier ones so it can say what changed. The names it shows are the person's own, so no report of this command is
offered to AI programs (mcp), and nothing here goes online.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import ctypes
from datetime import datetime
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import time

from . import cache, drive_kinds, drive_walk, file_lock, native
from . import __version__
from .manifest import READS
from .paths import cache_root
from .progress import Progress
from .report import Bullets, Fact, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
FOLDER = "drive-space"
FORMAT = 1
WINDOWS = sys.platform == "win32"
MB, GB = 1024 ** 2, 1024 ** 3                 # as Windows' own windows count them
DAY = 24 * 60 * 60
#: When a drive is getting full, and nearly full: whichever is less of so many bytes or such a share (the owner's card, 31 Dec 2026, "Two steps").
LOW, NEARLY = (50 * GB, 0.10), (20 * GB, 0.05)
FINE, IS_LOW, IS_NEARLY = "fine", "low", "nearly"
#: Kept looks: the newest few, then one a week.
NEWEST, WEEKS = 7, 8
#: A change smaller than this between two looks is not named.
WORTH_NAMING = 100 * MB
#: What the drive says is taken and the look did not find is said at the top from this many bytes and this share of it.
GAP = (10 * GB, 0.03)
#: A folder holding this share of the one it is in is passed through on the way to where the room divides.
ALONE = 0.9
WAIT_S, STALE_S = 30 * 60, 60 * 60

CACHE_POLICIES = [{"folder": FOLDER, "keep": "earlier looks at your drives say what changed, and cannot be made again; only the newest few are kept"}]


class DriveError(RuntimeError):
    pass


# ---------------------------------------------------------------- the drives of this PC

class Drive:
    """One drive: its `root`, a `name` to show, an `id` that stays when its letter changes, and its figures in bytes."""

    def __init__(self, root, name, ident, label="", system="", total=0, free=0, used=None, one_name=False, fixed=True):
        self.root, self.name, self.id, self.label, self.system = str(root), name, ident, label, system
        self.total, self.free, self.one_name, self.fixed = total, free, one_name, fixed
        self.told = used        # Linux keeps some room back for the system: neither free nor used

    @property
    def used(self):
        return self.total - self.free if self.told is None else self.told

    @property
    def state(self):
        return state(self.total, self.free)


def state(total, free):
    """fine, low or nearly: how full a drive is."""
    for (room, part), name in ((NEARLY, IS_NEARLY), (LOW, IS_LOW)):
        if total and free < min(room, total * part):
            return name
    return FINE


def _figures(root):
    try:
        use = shutil.disk_usage(root)
    except OSError:
        return None
    return use.total, use.free, use.used


_FIXED, _REMOVABLE, _HARD_LINKS = 3, 2, 0x00400000


def _windows_drive(root, fixed=True):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    label, system = ctypes.create_unicode_buffer(261), ctypes.create_unicode_buffer(261)
    number, flags = ctypes.c_ulong(), ctypes.c_ulong()
    figures = _figures(root)
    if figures is None or not kernel.GetVolumeInformationW(ctypes.c_wchar_p(root), label, 261, ctypes.byref(number), None,
                                                           ctypes.byref(flags), system, 261):
        return None
    return Drive(root, root.rstrip("\\"), f"{number.value:08x}", label.value, system.value, *figures,
                 one_name=not flags.value & _HARD_LINKS, fixed=fixed)


def _windows_drives():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    letters, found = kernel.GetLogicalDrives(), []
    for at in range(26):
        root = f"{chr(65 + at)}:\\"
        if letters >> at & 1 and kernel.GetDriveTypeW(ctypes.c_wchar_p(root)) in (_FIXED, _REMOVABLE):
            found.append(_windows_drive(root, kernel.GetDriveTypeW(ctypes.c_wchar_p(root)) == _FIXED))
    return [drive for drive in found if drive]


# File systems that are not a person's drive: a program's own picture of a disc, and the small one a PC starts from.
_NOT_DRIVES = ("squashfs", "iso9660", "erofs")
_NO_HARD_LINKS = ("vfat", "exfat", "msdos")


def _unescaped(text):
    """A mount point as /proc writes it, with its spaces back."""
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), text)


def _linux_ids(folder=Path("/dev/disk/by-uuid")):
    try:
        return {str(link.resolve()): link.name for link in folder.iterdir()}
    except OSError:
        return {}


def linux_drives(mounts, ids=None, figures=_figures):
    """The drives in the text of /proc/mounts: one for each device, at the shortest place it is mounted."""
    ids, places = _linux_ids() if ids is None else ids, {}
    for line in mounts.splitlines():
        part = line.split()
        if len(part) < 3 or not part[0].startswith("/dev/") or part[2] in _NOT_DRIVES:
            continue
        device, place, system = _unescaped(part[0]), _unescaped(part[1]), part[2]
        if place == "/boot" or place.startswith(("/boot/", "/efi", "/snap/")):
            continue
        if device not in places or len(place) < len(places[device][0]):
            places[device] = (place, system)
    found = []
    for device, (place, system) in places.items():
        size = figures(place)
        if size:
            ident = ids.get(str(Path(device).resolve())) or ids.get(device) or re.sub(r"[^\w]+", "-", device).strip("-")
            found.append(Drive(place, place, ident, "", system, *size, one_name=system in _NO_HARD_LINKS))
    return sorted(found, key=lambda d: d.root)


def drives():
    """Every drive inside this PC or plugged into it. One on the network is left out: asking after one that is away can hang."""
    if sys.platform == "win32":
        return _windows_drives()
    try:
        return linux_drives(Path("/proc/mounts").read_text(encoding="utf-8", errors="surrogateescape"))
    except OSError:
        figures = _figures("/")
        return [Drive("/", "/", "root", "", "", *figures)] if figures else []


def drive_of(text, known=None):
    """The drive a person means by "D", "D:", "/" or any folder on it."""
    known = drives() if known is None else known
    text = text.strip()
    if sys.platform == "win32" and re.fullmatch(r"[A-Za-z]:?[\\/]?", text):
        text = text[0].upper() + ":\\"
    place = os.path.normcase(os.path.abspath(text))
    fits = [d for d in known if os.path.normcase(d.root) == place or place.startswith(os.path.normcase(d.root).rstrip("\\/") + os.sep)]
    if not fits:
        raise DriveError(f"{text} is not on a drive of this PC that can be looked at. `drive-space drives` lists them.")
    return max(fits, key=lambda d: len(d.root))


# ---------------------------------------------------------------- keeping a look

_SCHEMA = """
CREATE TABLE item (id INTEGER PRIMARY KEY, parent INTEGER, name TEXT, folder INTEGER, room INTEGER, files INTEGER, folders INTEGER,
                   newest INTEGER, online INTEGER, kind TEXT);
CREATE INDEX item_parent ON item (parent, room);
CREATE TABLE kind (kind TEXT, room INTEGER);
CREATE TABLE unread (path TEXT, why TEXT);
CREATE TABLE mount (path TEXT);
"""


def _tidy(name):
    """A name as text that can be written anywhere: a drive may hold half of a character, which nothing else can."""
    try:
        name.encode("utf-8")
        return name
    except UnicodeEncodeError:
        return name.encode("utf-8", "replace").decode("utf-8")


def rows_of(tree, kinds, least=drive_walk.KEEP):
    """The rows worth keeping of a tree that is added up: every folder and file of `least` or more, largest first under each folder."""
    inside = {}
    for folder in range(1, len(tree.name)):
        if tree.room[folder] >= least:
            inside.setdefault(tree.parent[folder], []).append((-tree.room[folder], _tidy(tree.name[folder]), folder, None))
    for at, (folder, name, room, _) in enumerate(tree.large):
        if room >= least:
            inside.setdefault(folder, []).append((-room, _tidy(name), None, at))
    rows, waiting = [], [(0, 0)]
    rows.append((0, None, "", 1, tree.room[0], tree.files[0], tree.folders[0], tree.newest[0], tree.online[0], None))
    while waiting:
        folder, number = waiting.pop()
        for _, name, below, at in sorted(inside.get(folder, ()), key=lambda i: i[:2]):
            new = len(rows)
            if below is None:
                _, _, room, changed = tree.large[at]
                kind = None if kinds.closed(tree.near[folder]) else kinds.of_file(name, folder == 0)
                rows.append((new, number, name, 0, room, 1, 0, changed, 0, kind))
            else:
                rows.append((new, number, name, 1, tree.room[below], tree.files[below], tree.folders[below], tree.newest[below],
                             tree.online[below], tree.kind[below]))
                waiting.append((below, new))
    return rows


def write_look(path, meta, rows, kinds, unread, mounts):
    """Writes one look whole, or nothing."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    half = file_lock.own_name(path)
    try:
        with closing(sqlite3.connect(half)) as made:
            made.execute("PRAGMA journal_mode = OFF")
            made.executescript(_SCHEMA)
            made.executemany("INSERT INTO item VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
            made.executemany("INSERT INTO kind VALUES (?,?)", kinds)
            made.executemany("INSERT INTO unread VALUES (?,?)", unread)
            made.executemany("INSERT INTO mount VALUES (?)", [(m,) for m in mounts])
            cache.write_meta(made, meta)
            made.commit()
        file_lock.patiently(lambda: os.replace(half, path))
    finally:
        cache.remove(half)


class Look:
    """One kept look, open for reading."""

    def __init__(self, path):
        self.path = Path(path)
        self.meta = cache.read_meta(path)
        if self.meta.get("format") != str(FORMAT):
            raise DriveError(f"{self.path.name} is not a look this tool kit reads.")
        self.db = cache.open_read_only(path)
        self.db.row_factory = sqlite3.Row

    def close(self):
        self.db.close()

    def number(self, key):
        return int(self.meta.get(key) or 0)

    @property
    def at(self):
        return self.number("at")

    @property
    def root(self):
        return self.meta["root"]

    def one(self, number):
        return self.db.execute("SELECT * FROM item WHERE id = ?", (number,)).fetchone()

    def inside(self, number):
        return self.db.execute("SELECT * FROM item WHERE parent = ? ORDER BY room DESC, name", (number,)).fetchall()

    def find(self, at):
        """The rows from the drive down to a folder named from the drive's top. A name is taken as written, else whatever its capitals."""
        rows = [self.one(0)]
        for part in [p for p in re.split(r"[\\/]" if sys.platform == "win32" else "/", at or "") if p]:
            found = self.db.execute("SELECT * FROM item WHERE parent = ? AND folder = 1 AND name = ?", (rows[-1]["id"], part)).fetchone() \
                or next((r for r in self.inside(rows[-1]["id"]) if r["folder"] and r["name"].casefold() == part.casefold()), None)
            if found is None:
                raise DriveError(f"{part} is not among the folders of {drive_walk.KEEP // MB} MB or more the last look found there. "
                                 f"It may be smaller, or newer than that look.")
            rows.append(found)
        return rows

    def path_of(self, number):
        parts = []
        while number:
            row = self.one(number)
            parts.append(row["name"])
            number = row["parent"]
        return os.path.join(self.root, *reversed(parts))

    def largest_files(self, top):
        return self.db.execute("SELECT * FROM item WHERE folder = 0 ORDER BY room DESC, id LIMIT ?", (top,)).fetchall()


def looks(drive_id, environ=None):
    """The kept looks at one drive, newest first."""
    folder = cache.folder(FOLDER, environ=environ) / drive_id
    return sorted((p for p in folder.glob("*.sqlite") if re.fullmatch(r"\d+", p.stem)), key=lambda p: -int(p.stem)) if folder.is_dir() else []


def to_let_go(times, newest=NEWEST, weeks=WEEKS):
    """Which of a drive's looks to let go, given their times newest first: all but the newest few, and one a week before those."""
    gone, seen = [], set()
    for place, at in enumerate(times):
        week = at // (7 * DAY)
        if place < newest:
            seen.add(week)
        elif week in seen or len(seen) >= newest + weeks:
            gone.append(at)
        else:
            seen.add(week)
    return gone


def own_folders(environ=None):
    """The tool kit's own folders here, which Clean up knows."""
    found = []
    for folder in (lambda: cache_root(None, environ), lambda: native.build_dir(environ)):
        try:
            found.append(os.path.abspath(folder()))
        except (OSError, RuntimeError):
            continue
    return found


def take(drive, environ=None, progress=None, not_older=None):
    """Reads a drive whole and keeps the answer. Returns (its path, why it could not be kept or ""), or the newest look when it is no older
    than `not_older` seconds, or was taken by another run while this one waited. When it cannot be kept it is written to a temporary folder of
    its own instead, for this answer alone: `let_go` takes that away."""
    asked, folder = time.time(), cache.folder(FOLDER, environ=environ) / drive.id

    def recent(limit):
        found = looks(drive.id, environ)
        return found[0] if found and int(found[0].stem) >= limit else None

    if not_older is not None and (found := recent(asked - not_older)):
        return found, ""
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        return _take(drive, None, environ, progress, asked), _why(error)
    try:
        with file_lock.held(folder / "look.lock", WAIT_S, STALE_S):
            if found := recent(asked):
                return found, ""
            try:
                made = _take(drive, folder, environ, progress, time.time())
            except (OSError, sqlite3.Error) as error:
                return _take(drive, None, environ, progress, time.time()), _why(error)
            times = [int(p.stem) for p in looks(drive.id, environ)]
            for at in to_let_go(times):
                cache.remove(folder / f"{at}.sqlite")
            return made, ""
    except file_lock.LockBusy:
        raise DriveError(f"Another look at {drive.name} has been going for over {WAIT_S // 60} minutes. Try again once it has finished.") from None


def let_go(path):
    """Takes away an answer that could not be kept, with the folder made for it."""
    cache.remove(path)
    path.parent.rmdir()


def _why(error):
    return f"The answer could not be kept ({getattr(error, 'strerror', None) or error}), so the next look has nothing to compare with."


def _take(drive, folder, environ, progress, at):
    import tempfile
    kinds = drive_kinds.Kinds(own=own_folders(environ))
    tree = drive_walk.walk(drive.root, kinds, progress, drive.used, drive.one_name)
    totals = kinds.totals(tree)
    drive_walk.add_up(tree)
    meta = {"format": FORMAT, "kit_version": __version__, "at": int(at), "root": drive.root, "name": drive.name, "label": drive.label,
            "system": drive.system, "total": drive.total, "free": drive.free, "used": drive.used, "counted": tree.room[0], "seconds": round(tree.seconds, 1),
            "least": drive_walk.KEEP, "links": tree.links, "shared": tree.shared, "shared_room": tree.shared_room, "away": tree.away,
            "online": tree.online[0], "online_files": tree.online_files}
    rows = (meta, rows_of(tree, kinds), totals, [(_tidy(p), w) for p, w in tree.unread], [_tidy(m) for m in tree.mounts])
    if folder:
        write_look(path := folder / f"{int(at)}.sqlite", *rows)
        return path
    try:
        # A folder no other run has: the system's own is everybody's.
        alone = Path(tempfile.mkdtemp(prefix="drive-space-"))
    except OSError as error:
        raise DriveError(_no_room(error)) from None
    try:
        write_look(path := alone / f"{int(at)}.sqlite", *rows)
        return path
    except (OSError, sqlite3.Error) as error:
        alone.rmdir()
        raise DriveError(_no_room(error)) from None


def _no_room(error):
    return (f"The drive was read, but there is nowhere to put the answer, a few megabytes ({getattr(error, 'strerror', None) or error}). Make a "
            "little room on the drive the tool kit's cache is on, or on the one with your temporary files, and look again.")


# ---------------------------------------------------------------- what changed

def changes(before, after, least=WORTH_NAMING):
    """[{path, folder, before, after, change, kind}] between two looks at a drive, the largest change first.

    A change is told at the place that explains it: a folder whose own folders and files hold the change gives way to them, and one where it
    is spread over many small things is named itself."""
    found, waiting = [], [(0, 0, "")]
    while waiting:
        old, new, where = waiting.pop()
        olds = {(r["folder"], r["name"]): r for r in before.inside(old)} if old is not None else {}
        news = {(r["folder"], r["name"]): r for r in after.inside(new)} if new is not None else {}
        told = 0
        for key in sorted(olds.keys() | news.keys()):
            was, now = olds.get(key), news.get(key)
            change = (now["room"] if now else 0) - (was["room"] if was else 0)
            if abs(change) < least:
                continue
            told += change
            path = os.path.join(where, key[1])
            row = {"path": path, "folder": bool(key[0]), "before": was["room"] if was else 0, "after": now["room"] if now else 0,
                   "change": change, "kind": (now or was)["kind"]}
            if key[0] and was and now:
                waiting.append((was["id"], now["id"], path))
            else:
                found.append(row)
        if where:
            was, now = before.one(old), after.one(new)
            rest = now["room"] - was["room"] - told
            if abs(rest) >= least:
                found.append({"path": where, "folder": True, "before": was["room"], "after": now["room"], "change": rest, "kind": now["kind"]})
    return sorted(found, key=lambda f: (-abs(f["change"]), f["path"]))


# ---------------------------------------------------------------- what a person or a program is shown

def gigabytes(value):
    """Sizes in one unit, so a column of them can be sorted and compared."""
    return f"{value / GB:,.1f} GB"


def signed(value):
    return ("+" if value > 0 else "") + gigabytes(value)


def moment(at):
    return datetime.fromtimestamp(at).strftime("%d %b %Y, %H:%M") if at else ""


def day(at):
    return datetime.fromtimestamp(at).strftime("%Y-%m-%d") if at else ""


STATES = {FINE: "", IS_LOW: "getting full", IS_NEARLY: "nearly full"}


def drive_data(drive, environ=None):
    found = looks(drive.id, environ)
    return {"root": drive.root, "name": drive.name, "id": drive.id, "label": drive.label, "system": drive.system, "total": drive.total,
            "free": drive.free, "state": drive.state, "fixed": drive.fixed, "lastLook": int(found[0].stem) if found else None, "looks": len(found)}


def item_data(look, row, base, kinds, own):
    path = os.path.join(base, row["name"])
    here = os.path.normcase(path)
    return {"name": row["name"], "path": path, "folder": bool(row["folder"]), "bytes": row["room"], "files": row["files"], "folders": row["folders"],
            "newest": row["newest"] or None, "online": row["online"], "kind": row["kind"], "opens": bool(row["folder"]),
            "cleanup": any(o == here or o.startswith(here + os.sep) or here.startswith(o + os.sep) for o in own),
            **({"one": kinds[row["kind"]]["one"], "says": kinds[row["kind"]]["says"]} if row["kind"] in kinds else {})}


def branches_at(look, row, base):
    """Where the room in a folder first divides, when nearly all of it is some folders further down: {at, name, bytes}, or None."""
    down = None
    while True:
        first = next(iter(look.inside(row["id"])), None)
        if first is None or not first["folder"] or first["room"] < ALONE * row["room"]:
            break
        row, base = first, os.path.join(base, first["name"])
        down = {"at": os.path.relpath(base, look.root), "name": first["name"], "bytes": first["room"]}
    return down


def level_data(look, at, top, kinds, own):
    """One folder's level: the way down to it, what is in it, and what is too small to name."""
    way = look.find(at)
    here, base, crumbs = way[-1], look.root, []
    for row in way[1:]:
        base = os.path.join(base, row["name"])
        crumbs.append({"name": row["name"], "at": os.path.relpath(base, look.root)})
    rows = look.inside(here["id"])
    shown = rows[:top]
    return {"at": crumbs[-1]["at"] if crumbs else "", "path": base, "crumbs": crumbs, "bytes": here["room"], "files": here["files"],
            "folders": here["folders"], "kind": here["kind"], "items": [item_data(look, r, base, kinds, own) for r in shown],
            "more": len(rows) - len(shown), "moreBytes": sum(r["room"] for r in rows[top:]),
            "branchesAt": branches_at(look, here, base), "restBytes": here["room"] - sum(r["room"] for r in rows)}


def look_data(look, drive, environ, top, at="", since=None):
    table = drive_kinds.table()["kinds"]
    own = [os.path.normcase(folder) for folder in own_folders(environ)]
    used = look.number("used")
    gap = max(0, used - look.number("counted"))
    data = {"format": FORMAT, "drive": drive_data(drive, environ), "takenAt": look.at, "seconds": float(look.meta.get("seconds") or 0),
            "least": look.number("least"), "counted": look.number("counted"), "usedThen": used,
            "online": look.number("online"), "onlineFiles": look.number("online_files"), "away": look.number("away"),
            "gap": gap, "gapMatters": gap >= max(GAP[0], GAP[1] * used),
            "links": look.number("links"), "shared": look.number("shared"), "sharedBytes": look.number("shared_room"),
            "level": level_data(look, at, top, table, own)}
    if not at:
        data["kinds"] = [{"kind": k, "label": table[k]["label"] if k in table else "Everything else", "says": table.get(k, {}).get("says", ""),
                          "bytes": room} for k, room in look.db.execute("SELECT kind, room FROM kind")]
        data["largest"] = [item_data(look, r, os.path.dirname(look.path_of(r["id"])), table, own) for r in look.largest_files(top)]
        data["unread"] = [{"path": p, "why": w} for p, w in look.db.execute("SELECT path, why FROM unread LIMIT 200")]
        data["unreadCount"] = look.db.execute("SELECT count(*) FROM unread").fetchone()[0]
        data["mounts"] = [p for (p,) in look.db.execute("SELECT path FROM mount LIMIT 50")]
        data["changed"] = changed_data(look, drive, environ, top, since)
    return data


def changed_data(look, drive, environ, top, since=None):
    """What changed since the look before, or since the newest one at least `since` days older; None with nothing to compare."""
    for path in looks(drive.id, environ):
        at = int(path.stem)
        if at >= look.at or (since and look.at - at < since * DAY):
            continue
        try:
            before = Look(path)
        except DriveError:
            continue
        with closing(before):
            found = changes(before, look)
            return {"since": at, "free": look.number("free") - before.number("free"), "counted": look.number("counted") - before.number("counted"),
                    "items": [{**f, "path": os.path.join(look.root, f["path"])} for f in found[:top]], "more": max(0, len(found) - top)}
    return None


# ---- the reports

def _facts(report, data):
    drive = data["drive"]
    report.facts.append(Fact("Drive", f"{drive['name']} {drive['label']}".strip()))
    report.facts.append(Fact("Free now", f"{gigabytes(drive['free'])} of {gigabytes(drive['total'])}"))
    report.facts.append(Fact("Looked at", f"{moment(data['takenAt'])}, in {data['seconds']:.0f} s"))


def _warning(drive):
    if drive["state"] == FINE:
        return None
    return f"**{drive['name']} is {STATES[drive['state']]}: {gigabytes(drive['free'])} free of {gigabytes(drive['total'])}.**"


def _level(report, heading, level, whole):
    rows = [(i["name"] + (os.sep if i["folder"] else ""), gigabytes(i["bytes"]), f"{100 * i['bytes'] / whole:.1f}%" if whole else "",
             f"{i['files']:,}" if i["folder"] else "", day(i["newest"]),
             "; ".join(filter(None, (i.get("one"), "cleanup knows it, or part of it" if i["cleanup"] else ""))))
            for i in level["items"]]
    report.section(heading, Table(["Name", "Room", "Of the drive", "Files", "Last changed", "What it is"], rows, total=len(rows) + level["more"]))
    if level["branchesAt"]:
        report.sections[-1].blocks.append(f"Nearly all of it is further down: `--at \"{level['branchesAt']['at']}\"` shows where it divides.")
    if level["restBytes"] > 0:
        report.sections[-1].blocks.append(f"Smaller things here, each under {drive_walk.KEEP // MB} MB: {gigabytes(level['restBytes'])}.")


def _changed(report, changed):
    if changed is None:
        report.section("What changed", "This is the first look at this drive that was kept. The next one says what changed.")
        return
    free = changed["free"]
    said = f"Since {moment(changed['since'])}: {gigabytes(abs(free))} {'more' if free >= 0 else 'less'} free."
    if not changed["items"]:
        report.section("What changed", said + f" No one place changed by {WORTH_NAMING // MB} MB or more.")
        return
    report.section("What changed", said, Table(["Place", "Change", "Then", "Now"], [
        (c["path"], signed(c["change"]), gigabytes(c["before"]), gigabytes(c["after"])) for c in changed["items"]],
        total=len(changed["items"]) + changed["more"]))


def _limits(data):
    lines = []
    if data["gap"] and not data["gapMatters"]:
        lines.append(f"{gigabytes(data['gap'])} of what the drive says is taken is not in the list: the file system's own records, and what could "
                     f"not be read.")
    if data["online"]:
        lines.append(f"{data['onlineFiles']:,} files are kept online only, or partly. The {gigabytes(data['online'])} not on this drive is not counted.")
    if data["away"]:
        lines.append(f"{data['away']:,} folders are listed online, wholly or partly. Only what is on this drive was read, so nothing was fetched.")
    if data["shared"]:
        lines.append(f"{data['shared']:,} names are second names of a file already counted. Each such file counts once.")
    if data.get("mounts"):
        lines.append(f"{len(data['mounts']):,} folders hold another drive, which is not part of this one.")
    lines.append(f"Room on the disk is counted, not a file's length, and 1 GB is 1,024 MB. What is under {data['least'] // MB} MB stands in its folder's total.")
    return lines


def report_drives(found):
    low = [d for d in found if d["state"] != FINE]
    report = Report("Drives: " + (f"{len(low)} getting full" if low else "none is getting full"))
    report.lines += [line for d in low if (line := _warning(d))]
    report.section("Drives", Table(["Drive", "Name", "Size", "Free", "Free share", "State", "Last looked at"], [
        (d["name"], d["label"], gigabytes(d["total"]), gigabytes(d["free"]), f"{100 * d['free'] / d['total']:.1f}%" if d["total"] else "",
         STATES[d["state"]] or "fine", moment(d["lastLook"])) for d in found]))
    report.section("Limits", Bullets([
        f"Getting full is under {LOW[0] // GB} GB or {LOW[1]:.0%} free, whichever is less; nearly full is under {NEARLY[0] // GB} GB or {NEARLY[1]:.0%}.",
        "Drives on the network are not listed."]))
    return report


def report_look(data, not_kept=""):
    drive, level = data["drive"], data["level"]
    where = level["path"] if level["at"] else drive["name"]
    report = Report(f"What fills {where}: {gigabytes(level['bytes'])} in {level['files']:,} files")
    _facts(report, data)
    if warning := _warning(drive):
        report.lines.append(warning)
    if not_kept:
        report.lines.append(not_kept)
    if data["gapMatters"]:
        report.lines.append(f"**{gigabytes(data['gap'])} could not be told apart**: most likely it is in the folders this account may not open, "
                            f"listed below." + (" Windows keeps its restore points and Store apps in such folders. An administrator's window reads "
                                                "more of them." if WINDOWS else ""))
    _level(report, "In this folder" if level["at"] else "At the top of the drive", level, data["counted"])
    if not level["at"]:
        report.section("What it is, by kind", Table(["Kind", "Room", "What is known of it"], [
            (k["label"], gigabytes(k["bytes"]), k["says"]) for k in data["kinds"] if k["bytes"] >= WORTH_NAMING]))
        report.section("Largest files", Table(["File", "Room", "Last changed", "What it is"], [
            (i["path"], gigabytes(i["bytes"]), day(i["newest"]), i.get("one", "")) for i in data["largest"]], more="raise --top to see more"))
        _changed(report, data["changed"])
        if data["unread"]:
            report.section("Could not be read", Table(["Folder", "Why"], [(u["path"], u["why"]) for u in data["unread"][:20]], total=data["unreadCount"]))
    report.section("Limits", Bullets(_limits(data)))
    report.lines.append("Nothing was deleted, and nothing here says a thing may go. `cleanup` lists what the tools left behind.")
    return report


def report_changed(data):
    changed = data["changed"]
    report = Report(f"What changed on {data['drive']['name']}")
    _facts(report, data)
    _changed(report, changed)
    return report


# ---------------------------------------------------------------- the command

def _parser():
    p = argparse.ArgumentParser(prog="drive-space", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", required=True)

    def add(name, words, drive=True):
        c = sub.add_parser(name, help=words)
        if drive:
            c.add_argument("drive", help="the drive, such as D: or /home, or any folder on it")
            c.add_argument("--top", type=int, default=25, help="rows in each table (default 25)")
        c.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        c.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
        return c

    add("drives", "every drive: its room, what is free, whether it is getting full, and when it was last looked at", drive=False)
    look = add("look", "read a whole drive now, keep the answer and show its first level")
    look.add_argument("--if-older-than", type=float, metavar="HOURS", help="only when the kept answer is older than this; else show that one")
    add("open", "one folder's level from the kept answer, largest first").add_argument(
        "--at", default="", metavar="FOLDER", help="the folder, from the drive's top (default: the top itself)")
    add("changed", "what grew and shrank since the look before").add_argument(
        "--days", type=float, help="compare with the newest look at least this many days older")
    return p


def main(argv=None, environ=None, out=None, progress=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()

    def answer(report, data):
        out.write((envelope_text("drive-space", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
        return EXIT_OK

    if args.report == "drives":
        found = [drive_data(d, environ) for d in drives()]
        return answer(report_drives(found), {"format": FORMAT, "drives": found})
    try:
        drive, not_kept = drive_of(args.drive), ""
        if args.report == "look":
            older = args.if_older_than
            path, not_kept = take(drive, environ, progress or Progress(environ), None if older is None else older * 3600)
        else:
            kept = looks(drive.id, environ)
            if not kept:
                raise DriveError(f"{drive.name} has not been looked at yet: `drive-space look {drive.name}` reads it.")
            path = kept[0]
        try:
            with closing(Look(path)) as look:
                data = look_data(look, drive, environ, args.top, getattr(args, "at", ""), getattr(args, "days", None))
        finally:
            if not_kept:
                let_go(path)
        if not_kept:
            data["notKept"] = not_kept
    except DriveError as error:
        print(redact(str(error)), file=sys.stderr)
        return EXIT_FAILED
    return answer(report_changed(data) if args.report == "changed" else report_look(data, not_kept), data)


# No report here is offered to AI programs: each would show the names of a person's own files.
MANIFEST = {"game": None, "parser": _parser, "effect": READS, "offered": False,
            "note": "shows the names of your own files and folders, so it is never offered to AI programs"}


if __name__ == "__main__":
    sys.exit(main())
