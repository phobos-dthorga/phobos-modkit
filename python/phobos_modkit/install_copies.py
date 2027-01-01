"""The copies D'thorga Companion's installer makes before each install (1.390.0): listed, kept once, and thinned.

The installer copies the Companion's folder, plain, into `Documents\\Dthorga Companion records\\Before installs\\<local time>`. By
1 Jan 2027 the owner had 61 of them in 11.45 GB, of which each new copy held 6 to 12 MB nobody had yet. The owner's cards of that
day: each repeated file kept once by the Companion, "A setting, off at first"; old copies thinned "Asked for and typed"; "Newest 5 +
daily, 2 weeks" always kept. **Nothing here is ever run by an installer.**

- `fold` keeps every file of a plain copy in `store/` beside it, writes the copy's list, reads every kept file back, and only then
  removes the plain folder. **It leaves nothing out**: a folder with a link, or a file that came meanwhile, stays as it is.
- `thin` deletes the copies `plan` named, and no other, once their number was typed and the newest copy was read whole.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

from . import __version__, records
from .game_places import folder_of
from .packed import PackError, Store, sha256_of

FOLDER = (*records.DEFAULT_FOLDER[1:], "Before installs")
# What the installer writes last (0.249.0 of the Companion): whether everything was copied. `[copy]`, `whole=yes` or `no`.
DONE = "copy.ini"
# The owner's card of 1 Jan 2027: the newest 5, and the last of each day for two weeks.
NEWEST, DAYS = 5, 14
# A copy with no DONE may still be being written: it is left alone until its name is this old.
SETTLED = timedelta(hours=1)
STAMP = "%Y%m%d-%H%M%S"
FOLDED_FROM = "before-install"


def folder(explicit=None, environ=None):
    """Where the installer puts its copies: in Documents, where Windows keeps it."""
    return Path(explicit) if explicit else folder_of("documents", environ=environ).joinpath(*FOLDER)


def _long(path):
    """The path with no limit to its length, on Windows: a file past 260 letters must never be overlooked before its folder goes."""
    full = os.path.abspath(path)
    return full if sys.platform != "win32" or full.startswith("\\\\") else "\\\\?\\" + full


def _when(name):
    return datetime.strptime(name[:15], STAMP)


def _walk(path):
    """([(path inside, full path, bytes)], links) of everything in a folder, in a stable order."""
    files, links, waiting = [], [], [(_long(path), "")]
    while waiting:
        here, inside = waiting.pop()
        with os.scandir(here) as entries:
            for entry in entries:
                name = f"{inside}{entry.name}"
                if entry.is_symlink() or entry.is_junction():
                    links.append(name)
                elif entry.is_dir():
                    waiting.append((entry.path, name + "/"))
                else:
                    files.append((name, entry.path, entry.stat().st_size))
    return sorted(files), links


def _said_whole(path):
    """What the installer said of a plain copy: True, False, or None when it said nothing (before 0.249.0)."""
    try:
        words = (path / DONE).read_text(encoding="ascii", errors="ignore").replace(" ", "").lower()
    except OSError:
        return None
    return "whole=yes" in words


def copies(where):
    """The copies, newest first: name, form (`folder` or `store`), files, bytes (as the files were), and whether the installer called
    it whole. A copy that is both a list and a folder (a fold cut short) is still a folder."""
    found = {}
    if not Path(where).is_dir():
        return []
    for child in Path(where).iterdir():
        if child.is_dir() and records.COPY_NAME.match(child.name):
            files, _ = _walk(child)
            found[child.name] = {"name": child.name, "form": records.FOLDER_FORM, "files": len(files),
                                 "bytes": sum(size for *_, size in files), "whole": _said_whole(child)}
        elif (read := records._read_copy(child)) is not None and read[0] not in found:
            name, form, made = read
            found[name] = {"name": name, "form": form, "files": made.get("files", 0), "bytes": made.get("bytes", 0),
                           "whole": made.get("whole")}
    return sorted(found.values(), key=lambda c: c["name"], reverse=True)


def kept_names(names, now=None):
    """{name: why} of the copies thinning never takes: the newest 5, and the last of each of the last 14 days."""
    today = (now or datetime.now()).date()
    kept, days = {}, set()
    for place, name in enumerate(sorted(names, reverse=True)):
        day = _when(name).date()
        if place < NEWEST:
            kept[name] = "newest"
        elif day not in days and today - day < timedelta(days=DAYS):
            kept[name] = "day"
        days.add(day)
    return kept


def _token(names):
    return hashlib.sha256("\n".join(sorted(names)).encode()).hexdigest()[:16]


def _named(where, names):
    """{sha256} of the kept files that the lists of these copies name."""
    found = set()
    for name in names:
        listing = Path(where) / (name + records.COPY_SUFFIX)
        if listing.is_file():
            found.update(e["sha256"] for e in json.loads(listing.read_text(encoding="utf-8")).get("entries", []))
    return found


def plan(explicit=None, environ=None, now=None):
    """The copies, which of them thinning would take, the room that gives back, and the plan's own name, for `thin`."""
    where = folder(explicit, environ)
    made = copies(where)
    kept = kept_names([c["name"] for c in made], now)
    going = [c["name"] for c in made if c["name"] not in kept]
    for copy in made:
        copy["kept"] = kept.get(copy["name"])
    store = Store(where / records.STORE).kept()
    only = _named(where, going) - _named(where, kept)
    return {"folder": str(where), "copies": made, "going": going, "plan": _token(going) if going else None,
            "bytes": sum(c["bytes"] for c in made if c["form"] == records.FOLDER_FORM) + sum(store.values()),
            "frees": sum(c["bytes"] for c in made if c["form"] == records.FOLDER_FORM and c["name"] in going)
            + sum(store.get(sha, 0) for sha in only),
            "plain": sum(1 for c in made if c["form"] == records.FOLDER_FORM), "newest": NEWEST, "days": DAYS}


def _settled(path, now):
    return _said_whole(path) is not None or (now or datetime.now()) - _when(path.name) >= SETTLED


def _fold_one(where, store, name):
    """Folds one plain copy, or raises with why it was left as it is."""
    source = where / name
    before, links = _walk(source)
    if links:
        raise records.RecordsError(f"it holds a link ({links[0]})")
    entries = []
    for inside, path, _ in before:
        modified = os.stat(path).st_mtime_ns
        sha, size = store.put(path)
        entries.append({"path": inside, "sha256": sha, "bytes": size, "mtimeNs": modified})
    listing = where / (name + records.COPY_SUFFIX)
    resumed = listing.exists()
    if resumed:                # a fold cut short while its folder was going: what is left must be what the list says
        listed = {e["path"]: e["sha256"] for e in json.loads(listing.read_text(encoding="utf-8")).get("entries", [])}
        if any(listed.get(e["path"]) != e["sha256"] for e in entries):
            raise records.RecordsError("a list of this name is there already and says otherwise")
        shas = set(listed.values())
    else:
        time = _when(name).astimezone().astimezone(records.timezone.utc).isoformat(timespec="seconds")
        records._write_list(where, name, {
            "format": records.STORE_FORMAT, "time": time, "kit": __version__, "files": len(entries),
            "bytes": sum(e["bytes"] for e in entries), "whole": _said_whole(source), "packedFrom": FOLDED_FROM, "entries": entries})
        shas = {e["sha256"] for e in entries}
    # Read back only now, with the list in its place: from here on, tidying can take none of them.
    if bad := [sha for sha in shas if not store.check(sha)]:
        if not resumed:        # the list of a fold cut short is all that names what has gone from its folder
            listing.unlink()
        raise records.RecordsError(f"{len(bad)} kept files did not read back the same")
    after, links = _walk(source)
    if links or [(n, size) for n, _, size in after] != [(e["path"], e["bytes"]) for e in entries]:
        if not resumed:
            listing.unlink()
        raise records.RecordsError("something in it changed meanwhile")
    shutil.rmtree(_long(source))


def fold(explicit=None, environ=None, apply=False, now=None):
    """Keeps each plain copy's files once, and removes its folder only when every one of them reads back the same."""
    where = folder(explicit, environ)
    results = []
    for copy in reversed([c for c in copies(where) if c["form"] == records.FOLDER_FORM]):
        result = {"name": copy["name"], "files": copy["files"], "bytes": copy["bytes"], "folded": False}
        results.append(result)
        if not _settled(where / copy["name"], now):
            result["refusal"] = "it may still be being written; it is left for later"
        elif apply:
            try:
                _fold_one(where, Store(where / records.STORE), copy["name"])
                result["folded"] = True
            except (OSError, ValueError, KeyError, PackError) as error:
                result["refusal"] = f"{error}; the folder is left as it is"
    files, size = records.store_size(where)
    return {"folder": str(where), "apply": apply, "copies": results, "store": {"files": files, "bytes": size}}


def _unreadable(where, copy):
    """Why a copy cannot be counted on, or None: every file of it is read."""
    if copy["whole"] is False:
        return "the installer could not copy everything into it"
    if not copy["files"]:
        return "it is empty"
    try:
        if copy["form"] == records.FOLDER_FORM:
            for _, path, _ in _walk(where / copy["name"])[0]:
                sha256_of(path)
        else:
            store = Store(where / records.STORE)
            if bad := [sha for sha in _named(where, [copy["name"]]) if not store.check(sha)]:
                return f"{len(bad)} of its files do not read back"
    except OSError as error:
        return f"a file of it cannot be read ({error.strerror or error})"
    return None


def thin(token, typed, explicit=None, environ=None, now=None):
    """Deletes the copies `plan` named as going. Refuses, deleting nothing, when the copies have changed since, when the number typed
    is not theirs, or when the newest copy does not read whole."""
    where = folder(explicit, environ)
    found = plan(explicit, environ, now)
    going = found["going"]
    if not going:
        raise records.RecordsError("there is no copy to thin; nothing was deleted")
    if token != found["plan"]:
        raise records.RecordsError("the copies have changed since they were listed; look again. Nothing was deleted")
    if typed != len(going):
        raise records.RecordsError(f"{typed} was typed, and {len(going)} copies would go; nothing was deleted")
    if why := _unreadable(where, found["copies"][0]):
        raise records.RecordsError(f"the newest copy is not whole: {why}. Nothing was deleted")
    deleted, left = [], []
    for name in going:
        try:
            if (where / name).is_dir():
                shutil.rmtree(_long(where / name))
            (where / (name + records.COPY_SUFFIX)).unlink(missing_ok=True)
            deleted.append(name)
        except OSError as error:
            left.append({"name": name, "why": error.strerror or str(error)})
    records.tidy(str(where), environ, apply=True)
    after = plan(explicit, environ, now)
    return {"folder": str(where), "deleted": deleted, "left": left, "freed": max(0, found["bytes"] - after["bytes"])}
