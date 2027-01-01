"""What one game has beside its saves and screenshots, where it has it: how long it takes to start, and what the person made in it (1.394.0).

Which game has which is data: `games/<game>/extras.json`, in the kit or in a game's own tools when they came apart (game_packages.py), so a
game with no row has no extra, and a next game needs only its rows. game_crashes.py reads the same file for where a game leaves its crashes.

**A start that could not be timed is said to be so, never guessed.** Games keep few of their starts or only the last, so each is kept in the
kit's cache from the first look on; `since` says when that record begins. Read only: nothing of the game's is ever changed.
"""
from __future__ import annotations

from datetime import datetime, timezone
import html
from importlib import import_module
import json
import os
from pathlib import Path
import re
from statistics import median

from . import cache as derived, game_packages, game_places, games
from .files import atomic_write
from .report import Bullets, Chart, ChartLine, ChartSeries, Report, Table

FILE = "extras.json"
NAMESPACE = "game-files"
IN_DATA = "data"
STARTS_KEPT = 500
STARTS_DRAWN = 60
MADE_LISTED = 500
NAME_BYTES = 64 * 1024      # how far into a file its own name is looked for
LOG_BYTES = 4 * 1024 * 1024
TAG = re.compile(r"</?[a-zA-Z][^<>]{0,40}>")
LOG_TIME = "%Y-%m-%d %H:%M:%S"


class ExtrasError(ValueError):
    """A game's extras.json says something this cannot read."""


def _plain(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").casefold().replace("&", "and"))


def tables(environ=None, root=None):
    """{kit's name of a game: what its extras.json says}, from the kit and from the game tools in use."""
    roots = [Path(root)] if root else [game_packages.GAMES, *(one / "games" for one in game_packages.folders(environ))]
    found = {}
    for folder in roots:
        for path in sorted(folder.glob(f"*/{FILE}")):
            found.setdefault(path.parent.name, json.loads(path.read_text(encoding="utf-8")))
    return found


def table_for(name, app_id=None, without=(), environ=None, root=None):
    """(the kit's name of the game, its table) by Steam app ID, else by name; (None, {}) for a game with none, or one in `without`."""
    for game, table in tables(environ, root).items():
        said = table["game"]
        if game not in without and ((app_id and said.get("appId") == int(app_id)) or _plain(name) == _plain(said["title"])):
            return game, table
    return None, {}


def place_of(said, data=None, install=None, environ=None):
    """The folder or file `said` names ("data:Crashes", "install:", "documents:My Games/Zed"); None when its home is not on this PC."""
    home, colon, path = said.partition(":")
    if not colon or home not in (IN_DATA, *game_places.HOMES) or (path and not game_places.plain_place(path)):
        raise ExtrasError(f"{said!r} is no place: HOME:PATH, with HOME one of {', '.join((IN_DATA, *game_places.HOMES))}")
    folder = (Path(data) if data else None) if home == IN_DATA else game_places.folder_of(home, install, environ)
    return folder.joinpath(*path.split("/")) if folder and path else folder


# ---------------------------------------------------------------- how long it takes to start

def log_start(path, spec):
    """The one start a game's log tells of, as [{"id", "ready", "seconds", "why", "mods"}]; empty when it holds no start at all."""
    stamp = re.compile(spec["time"])
    began = ready = None
    try:
        with open(path, encoding="utf-8", errors="replace") as log:
            for line in log.read(LOG_BYTES).splitlines():
                found = stamp.match(line)
                if not found:
                    continue
                if began is None and spec["begins"] in line:
                    began = datetime.strptime(found.group(1), LOG_TIME).astimezone()
                elif began is not None and spec["ready"] in line:
                    ready = datetime.strptime(found.group(1), LOG_TIME).astimezone()
                    break
    except (OSError, ValueError):
        return []
    if began is None:
        return []
    return [{"id": began.astimezone(timezone.utc).strftime("%Y%m%d-%H%M%S"), "ready": int((ready or began).timestamp()),
             "seconds": round((ready - began).total_seconds(), 1) if ready else None,
             "why": "" if ready else "the log ends before it was ready", "mods": None}]


def _starts_now(game, spec, data, install, environ, known):
    """What the game itself still holds of its starts; empty where its reader came apart from this kit or its place is not here."""
    log = spec.get("log")
    place = place_of(log["place"] if log else spec["place"], data, install, environ)
    if place is None or not place.exists():
        return []
    if log:
        return log_start(place, log)
    try:
        reader = import_module(f"{games.__name__}.{game}.{spec['module']}")
    except ImportError:
        return []
    return reader.starts(place, known)


def starts_file(game, environ=None):
    return derived.folder(NAMESPACE, None, environ) / f"starts-{game}.json"


def remember_starts(game, table, data=None, install=None, environ=None):
    """Every start of the game this kit has seen, oldest first, with those the game holds now added. One that could not be timed is
    looked at again next time: the game may have been starting still."""
    spec = table.get("starts")
    if not spec:
        return []
    path = starts_file(game, environ)
    try:
        kept = {one["id"]: one for one in json.loads(path.read_text(encoding="utf-8"))["starts"]}
    except (OSError, ValueError, KeyError, TypeError):
        kept = {}
    now = _starts_now(game, spec, data, install, environ, {key for key, one in kept.items() if one.get("seconds") is not None})
    fresh = [one for one in now if kept.get(one["id"]) != one]
    kept.update((one["id"], one) for one in fresh)
    ordered = sorted(kept.values(), key=lambda one: (one["ready"], one["id"]))[-STARTS_KEPT:]
    if fresh:
        try:
            atomic_write(path, json.dumps({"schemaVersion": 1, "starts": ordered}).encode("utf-8"))
        except OSError:
            pass                                    # only a memory: the next look tries again
    return ordered


def how_long(seconds):
    """"4 min 8 s", or "42 s"."""
    whole = round(seconds)
    return f"{whole // 60} min {whole % 60} s" if whole >= 60 else f"{whole} s"


def _local(seconds, form="%d %b %Y, %H:%M"):
    return datetime.fromtimestamp(seconds).strftime(form).lstrip("0")


def _iso(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="seconds")


def start_chart(title, starts):
    """The chart of the newest starts, or None with fewer than two timed: one dot is no picture."""
    drawn = starts[-STARTS_DRAWN:]
    timed = [one["seconds"] for one in drawn if one["seconds"] is not None]
    if len(timed) < 2:
        return None
    middle = median(timed)
    untimed = len(drawn) - len(timed)
    return Chart(f"How long {title} took to start",
                 f"The last {len(timed)} timed starts took from {how_long(min(timed))} to {how_long(max(timed))}; the newest took "
                 f"{how_long(timed[-1])}." + (f" A gap is a start that could not be timed ({untimed})." if untimed else ""),
                 [_local(one["ready"], "%d %b %H:%M") for one in drawn],
                 [ChartSeries("Time to start", [one["seconds"] for one in drawn], "observed")],
                 kind="line", unit="s", lines=[ChartLine("Half were quicker than this", round(middle, 1), "comparison")])


# ---------------------------------------------------------------- what the person made

def _own_name(path, pattern):
    """The name a file gives itself, or None."""
    if not pattern:
        return None
    try:
        with open(path, "rb") as file:
            text = file.read(NAME_BYTES).decode("utf-8-sig", "replace")
    except OSError:
        return None
    found = re.search(pattern, text, re.M)
    named = " ".join(TAG.sub("", html.unescape(found.group(1))).split())[:200] if found else ""
    return named or None


def _folder_size(folder):
    """(bytes, the newest time) of everything in a folder."""
    size, newest = 0, 0
    for inside, _, names in os.walk(folder):
        for name in names:
            try:
                stat = os.stat(os.path.join(inside, name))
            except OSError:
                continue
            size, newest = size + stat.st_size, max(newest, int(stat.st_mtime))
    return size, newest


def made_things(table, data=None, install=None, environ=None):
    """(everything the person made that this PC holds, newest first; the folders they are in)."""
    found, folders = [], []
    for row in table.get("made", ()):
        place = place_of(row["place"], data, install, environ)
        if place is None or not place.is_dir():
            continue
        holds, before = row.get("holds"), len(found)
        for path in sorted(place.iterdir() if holds else place.glob(row["files"])):
            try:
                if holds:
                    if not (path / holds).is_file():
                        continue
                    size, saved = _folder_size(path)
                elif path.is_file():
                    stat = path.stat()
                    size, saved = stat.st_size, int(stat.st_mtime)
                else:
                    continue
            except OSError:
                continue
            picture = path / row["picture"] if holds and row.get("picture") else None
            found.append({"id": row["id"], "kind": row["kind"], "name": _own_name(path / holds if holds else path, row.get("name"))
                          or (path.name if holds else path.stem), "file": path.name, "path": str(path), "folder": bool(holds),
                          "saved": _iso(saved), "bytes": size, "picture": str(picture) if picture and picture.is_file() else None})
        if len(found) > before and str(place) not in folders:
            folders.append(str(place))
    return sorted(found, key=lambda one: (one["saved"], one["name"]), reverse=True), folders


# ---------------------------------------------------------------- the report

def extras(name, app_id=None, data=None, install=None, without=(), environ=None, root=None):
    """(the report, its data): `starts` and `made`, each None where the game has no such extra here."""
    game, table = table_for(name, app_id, without, environ, root)
    title = table["game"]["title"] if game else name
    found = Report(f"{title}: how long it takes to start, and what you made in it")
    answer = {"name": name, "game": game, "starts": None, "made": None}
    starts = remember_starts(game, table, data, install, environ) if game else []
    if starts:
        spec = table["starts"]
        timed = [one for one in starts if one["seconds"] is not None]
        chart = start_chart(title, starts)
        since = _iso(starts[0]["ready"])
        answer["starts"] = {"measures": spec["measures"], "source": spec["source"], "since": since, "count": len(starts),
                            "timed": len(timed), "median": round(median([one["seconds"] for one in timed]), 1) if timed else None,
                            "list": [{**one, "ready": _iso(one["ready"])} for one in reversed(starts)]}
        words = [f"{spec['measures']} {spec['source']} The record here begins on {_local(starts[0]['ready'])}."]
        words += [chart] if chart else []
        words.append(Table(["Ready at", "Time to start", "Mods"],
                           [[_local(one["ready"]), how_long(one["seconds"]) if one["seconds"] is not None else f"not timed: {one['why']}",
                             one["mods"] or ""] for one in reversed(starts[-STARTS_DRAWN:])], total=len(starts)))
        found.section("How long it takes to start", *words)
    made, folders = made_things(table, data, install, environ) if game else ([], [])
    if made:
        answer["made"] = {"list": made[:MADE_LISTED], "count": len(made), "bytes": sum(one["bytes"] for one in made), "folders": folders}
        found.section("What you made", Table(["Name", "Kind", "Last saved", "Bytes"],
                                             [[one["name"], one["kind"], one["saved"][:16], one["bytes"]] for one in made[:50]], total=len(made)))
    if not starts and not made:
        found.section("Nothing here", Bullets([f"Neither is known for {name} on this PC."]))
    return found, answer
