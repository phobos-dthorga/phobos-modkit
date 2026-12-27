"""Large files kept small in place: the tools' indexes and the newest save copies, by the disk's own compression (1.341.0; cg-s8.1 of
phobos-rimworld, CG38 and CG39). Game-free.

    safe-copies small                  each place, the room it takes, and what would be kept small or why not
    safe-copies small --apply          does it, on the owner's press; from then on the daily run keeps up
    safe-copies small --off            the daily run leaves them alone again; what is small stays so until it is written again

The owner's cards: "Caches and the newest save copies" (23 Dec 2026), and "only the big files" (27 Dec 2026).

- **Which places** is data (small-files.json), and so is each file system's way (file_compression.py does it).
- **Never** a game's own folder, a Workshop folder, a folder that looks synced or shared, or a file a program has open for writing.
- **Nothing is done until the owner has pressed once.** After it, the daily run takes only what was written since, for a few minutes,
  never while a game runs and never on battery.
- **The figures keep their say**: a file that shrinks by less than a quarter is made plain again and left, with how much it was.
- **Nothing is lost when it fails**: the file reads as before. A copy is hashed before and after, since it may be the last one.
"""
from __future__ import annotations

from contextlib import nullcontext
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from . import file_compression as fc, packed, safe_copies as sc, safe_copies_packing as packing
from .files import is_link
from .paths import cache_root, companion_data
from .progress import silent
from .report import Bullets, Report, Table

FORMAT = 1
WORTH = 0.75                 # a file, or a place's files together, above this share of its length is left plain (the design's quarter)
DAILY_LIMIT_S = 10 * 60      # what one daily run may spend on it (agent default)
SETTLED_S = 120              # a file written this recently waits for the next run
IN_USE = ("-wal", "-journal")


def book_path(environ=None):
    return companion_data(environ) / "safe-copies" / "small.json"


def read_book(environ=None):
    """Whether the owner started it, and the files that would not shrink ({path: [size, time, share]}), so none is tried every night."""
    try:
        data = json.loads(book_path(environ).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    stays = data.get("stays")
    return {"format": FORMAT, "started": data.get("started"), "stays": stays if isinstance(stays, dict) else {}}


# ---------------------------------------------------------------- the places

def _lists(environ, games):
    """Every list on the games list, read; one that will not read is the daily run's to report."""
    from . import safe_copies_daily as daily
    found = []
    try:
        repositories = daily.repositories(daily.games_file(games, environ))
    except sc.SafeCopiesError:
        return []
    for repository in repositories:
        for root, game in daily.lists_in(repository) if Path(repository).is_dir() else ():
            try:
                found.append((root, sc.load_config(root, game)))
            except sc.SafeCopiesError:
                continue
    return found


def why_never(folder, sources=()):
    """Why a folder is never touched, in words, or None: a game's or Steam's own, one that is synced, or one the copies are made from."""
    folder = Path(folder).resolve()
    if "steamapps" in (part.casefold() for part in folder.parts):
        return "it is inside Steam's own folder"
    signs = sc.shared_signs(folder)
    if signs:
        return f"it looks synced or shared ({signs[0]})"
    if any(folder == source or folder.is_relative_to(source) for source in sources):
        return "it is one of the folders the copies are made from"
    return None


def _files(folder, patterns=None):
    """(path, stat) of every large file under a folder that a pattern takes, links left out, largest first."""
    found, stack = [], [Path(folder)]
    while stack:
        try:
            with os.scandir(stack.pop()) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            if not is_link(entry.path):
                                stack.append(Path(entry.path))
                            continue
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if info.st_size < fc.LARGE or not entry.is_file(follow_symlinks=False):
                        continue
                    path = Path(entry.path)
                    if patterns is None or sc.matches(path.relative_to(folder).as_posix(), patterns):
                        found.append((path, info))
        except OSError:
            continue
    return sorted(found, key=lambda one: (-one[1].st_size, str(one[0])))


def places(environ=None, games=None, rows=None, run=subprocess.run):
    """Each place of the table as it stands: its folders and large files, the file system and what it can do, or why it is left alone."""
    rows = rows or fc.table()
    lists = _lists(environ, games)
    sources = [Path(base).resolve() for root, config in lists for spec in config.sets
               if (base := sc.set_base(spec, root, environ)) is not None]
    local = next(d for d in sc.destinations(environ) if d.name == "local")
    found = []
    for row in rows["places"]:
        place = {"name": row["name"], "kind": row["kind"], "folders": [], "files": [], "way": None, "fileSystem": None, "why": None,
                 "says": None, "row": None}
        if row["kind"] == "cache":
            folder = cache_root(environ=environ) / row["folder"] if row["folder"] else cache_root(environ=environ)
            place["folders"] = [folder] if folder.is_dir() else []
        elif local.problem:
            place["why"] = f"the safe copies' folder is {local.problem}"
        else:
            place["folders"] = [folder for _, config in lists for spec in config.sets if spec.pack_earlier
                                and (folder := local.path / config.game / spec.name).is_dir() and not is_link(folder)]
        place["folders"] = list(dict.fromkeys(place["folders"]))
        if place["folders"]:
            place["why"] = next((why for folder in place["folders"] if (why := why_never(folder, sources))), None)
            place["fileSystem"] = fc.file_system(place["folders"][0], run)
            way = fc.way_of(place["fileSystem"], rows=rows)
            place.update(row=way, way=way["way"], says=way["says"])
            place["files"] = [one for folder in place["folders"] for one in _files(folder, row.get("match"))]
        elif not place["why"]:
            place["why"] = "nothing is there yet"
        found.append(place)
    return found


# ---------------------------------------------------------------- what waits, and doing it

def _in_use(path):
    return any(path.with_name(path.name + end).exists() for end in IN_USE)


def _waits(path, info, stays, now):
    """Whether this file would be tried now: plain on the disk, at rest, and not one that would not shrink as it is."""
    if stays.get(str(path), [None, None])[:2] == [info.st_size, info.st_mtime_ns]:
        return False
    return (fc.disk_size(path, info.st_size) >= info.st_size and now - info.st_mtime >= SETTLED_S and not _in_use(path))


def _figures(place, stays, now):
    """What a place holds and takes. On a file system that will not say how small it keeps a file, the room is left unknown."""
    files = place["files"]
    plain = sum(info.st_size for _, info in files)
    told = place["way"] != "mark"
    small = [(path, info) for path, info in files if told and fc.disk_size(path, info.st_size) < info.st_size]
    left = [stays[str(path)] for path, info in files if stays.get(str(path), [None, None])[:2] == [info.st_size, info.st_mtime_ns]]
    waiting = ([info.st_size for path, info in files if _waits(path, info, stays, now)]
               if place["way"] == "windows" and not place["why"] else [])
    return {"files": len(files), "bytes": plain,
            "disk": sum(fc.disk_size(path, info.st_size) for path, info in files) if told else None,
            "small": len(small) if told else None, "waiting": len(waiting), "waitingBytes": sum(waiting),
            "stays": len(left), "staysShare": round(sum(one[0] * one[2] for one in left) / sum(one[0] for one in left), 2)
            if left else None}


def _shown(place, stays, now):
    return {"name": place["name"], "kind": place["kind"], "folders": [str(folder) for folder in place["folders"]],
            "fileSystem": (place["row"] or {}).get("name") or place["fileSystem"], "way": None if place["why"] else place["way"],
            "why": place["why"] or (None if place["way"] else place["says"]), "says": place["says"], **_figures(place, stays, now)}


def _one(path, info, kind):
    """Makes one file small; returns the bytes it takes. A copy must read back the same."""
    before = packed.sha256_of(path) if kind == "copy" else None
    size = fc.shrink(path)
    if size > info.st_size * WORTH:
        fc.make_plain(path)
        return size
    if before is not None and packed.sha256_of(path) != before:
        fc.make_plain(path)
        raise fc.CompressionError("it did not read back the same, so check it with safe-copies verify")
    return size


def _windows(place, book, now, over, progress):
    done = {"files": 0, "bytes": 0, "disk": 0, "stayed": 0, "failed": []}
    for number, (path, info) in enumerate(place["files"], 1):
        if over():
            break
        if not _waits(path, info, book["stays"], now):
            continue
        progress("Keeping large files small", number, len(place["files"]), path.name)
        try:
            size = _one(path, info, place["kind"])
        except fc.CompressionError as error:
            if str(error) == fc.NOT_WORTH_IT:
                size = info.st_size
            else:
                if str(error) != fc.OPEN_ELSEWHERE:
                    done["failed"].append({"path": str(path), "error": str(error)})
                continue
        except OSError as error:
            done["failed"].append({"path": str(path), "error": error.strerror or str(error)})
            continue
        if size > info.st_size * WORTH:
            book["stays"][str(path)] = [info.st_size, info.st_mtime_ns, round(size / info.st_size, 3)]
            done["stayed"] += 1
            continue
        done["files"] += 1
        done["bytes"] += info.st_size
        done["disk"] += size
    return done


def _marked(place, over, run):
    """Marks a place's folders for the file system to do the rest. Whether it was already marked is asked of it where it can say."""
    done = {"marked": 0, "failed": []}
    for base in place["folders"]:
        inside = [path for path, _ in place["files"] if path.is_relative_to(base)]
        for folder in fc.folders_to_mark(base, inside):
            if over():
                return done
            if fc.is_marked(place["row"], folder, run):
                continue
            try:
                fc.mark(place["row"], folder, run)
                done["marked"] += 1
            except fc.CompressionError as error:
                done["failed"].append({"path": str(folder), "error": str(error)})
    return done


def _held(place, environ):
    """The copies' own lock while their files are worked on, so no run of the copies changes one meanwhile."""
    if place["kind"] != "copy":
        return nullcontext()
    return sc._locked(next(d for d in sc.destinations(environ) if d.name == "local").path)


def _free(place):
    try:
        return shutil.disk_usage(place["folders"][0]).free if place["folders"] else None
    except OSError:
        return None


def small(environ=None, games=None, apply=False, daily=False, now=None, limit_s=None, progress=None, blocked=None, rows=None,
          run=subprocess.run, clock=time.monotonic):
    """Every place, and with `apply` its large files made small. With `daily`, nothing until the owner has started it once.
    Returns {applied, started, refused, stopped, wait, places}."""
    blocked, progress = blocked or packing.why_not_now, progress or silent()
    moment = now or datetime.now(timezone.utc)
    book = read_book(environ)
    answer = {"applied": False, "started": book["started"], "refused": None, "stopped": None, "wait": None, "places": []}
    if daily and not book["started"]:
        return answer
    if apply:
        answer["refused"] = blocked()
        if answer["refused"]:
            return answer
    found = places(environ, games, rows, run)
    dones = []
    if apply:
        packing.low_priority()
        book["started"] = book["started"] or sc._iso(moment)
        sc._write_json(book_path(environ), book)
        start = looked = clock()

        def over():
            nonlocal looked
            now_s = clock()
            if answer["stopped"]:
                return True
            if limit_s is not None and now_s - start >= limit_s:
                answer["stopped"] = "its time for one run is up"
            elif now_s - looked >= packing.LOOK_EVERY_S:
                looked, answer["stopped"] = now_s, blocked()
            return bool(answer["stopped"])

        for place in found:
            before = _free(place)
            if place["why"] or not place["way"]:
                done = None
            else:
                try:
                    with _held(place, environ):
                        done = (_windows(place, book, moment.timestamp(), over, progress) if place["way"] == "windows"
                                else _marked(place, over, run))
                except sc.SafeCopiesError as busy:
                    done = {"files": 0, "bytes": 0, "disk": 0, "stayed": 0, "failed": [{"path": place["name"], "error": str(busy)}]}
            if done is not None:
                done.update(freeBefore=before, freeAfter=_free(place))
            dones.append(done)
        book["stays"] = {path: seen for path, seen in book["stays"].items() if Path(path).exists()}
        sc._write_json(book_path(environ), book)
        answer.update(applied=True, started=book["started"])
    else:
        answer["wait"] = blocked()
    for number, place in enumerate(found):
        answer["places"].append({**_shown(place, book["stays"], moment.timestamp()), **({"done": dones[number]} if apply else {})})
    return answer


def off(environ=None):
    """The daily run leaves these files alone from now on. Returns whether it was on."""
    book = read_book(environ)
    was = bool(book["started"])
    if was:
        sc._write_json(book_path(environ), {**book, "started": None})
    return was


# ---------------------------------------------------------------- in words

def report(done):
    size = sc._size
    if done["refused"]:
        return Report(f"Nothing was changed: {done['refused']}")
    if done["applied"]:
        worked = [row["done"] for row in done["places"] if row.get("done")]
        files, before, after = (sum(one.get(name, 0) for one in worked) for name in ("files", "bytes", "disk"))
        marked = sum(one.get("marked", 0) for one in worked)
        title = Report(f"Kept {files} large files small: {size(before)} now takes {size(after)}" if files
                       else f"Marked {marked} folders for the file system to keep small" if marked
                       else "Nothing is waiting to be kept small")
        if done["stopped"]:
            title.lines.append(f"It stopped early: {done['stopped']}. The daily run goes on from there.")
    else:
        waiting = sum(row["waiting"] for row in done["places"])
        title = Report(f"Would keep {waiting} large files small ({size(sum(row['waitingBytes'] for row in done['places']))} now); add "
                       "--apply" if waiting else "Nothing is waiting to be kept small")
        if done["wait"]:
            title.lines.append(f"It would wait now: {done['wait']}.")
        title.lines.append("The daily run keeps up with new ones." if done["started"]
                           else "The daily run leaves them alone until this has been done once with --apply.")
    title.section("Places", Table(["Place", "Disk", "Large files", "Size", "Room on the disk", "Waiting", "How, or why not"],
                                  [[row["name"], row["fileSystem"] or "", row["files"], size(row["bytes"]),
                                    size(row["disk"]) if row["disk"] is not None else "the file system does not say", row["waiting"],
                                    row["why"] or row["says"] or ""] for row in done["places"]]))
    left = [f"{row['name']}: {row['stays']} left plain, as they take {row['staysShare']:.0%} of their size when kept small"
            for row in done["places"] if row["stays"]]
    if left:
        title.section("Not worth it", Bullets(left))
    failed = [f"{one['path']}: {one['error']}" for row in done["places"] if row.get("done") for one in row["done"]["failed"]]
    if failed:
        title.section("Problems", Bullets(failed[:sc.SHOWN]))
    return title
