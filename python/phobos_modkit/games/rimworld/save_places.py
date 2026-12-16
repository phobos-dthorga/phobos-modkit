"""RimWorld's half of place-trips' history (1.274.0): the places a repository puts away, read from each save of a series through the
save index, as the game-free snapshots `place_trips.history` follows.

**Where a place's record sits is the repository's data**, in `config/place-trips.json` (found as save checks find theirs: named, here,
or in RimWorld's repositories on the games list). Each entry says how one kind of place is saved, with the paths a save check reads:

    {"schemaVersion": 1, "places": [
      {"kind": "room", "select": {"component": "Phobos.Framework.Rooms.GameComponent_PhobosRooms", "list": "PhobosRooms_Ledgers"},
       "name": ["PhobosRoom_Host", "PhobosRoom_Key"], "state": "PhobosRoom_Closed", "away": ["True"],
       "states": {"True": "closed", "False": "open"}, "since": "PhobosRoom_ClosedAt",
       "held": "PhobosRoom_Held/innerList/li[*]/id", "written": "PhobosRoom_HeldCount"}]}

`name` is one path or several, joined by a space; `state` is read and shown through `states`; the place is away while its state is
one of `away`; `since`, `held` and `written` are optional. The ids held are counted across the whole save (every thing the index
holds, held ones included), so a thing also standing elsewhere is seen.
"""
from __future__ import annotations

from contextlib import closing
import fnmatch
import json
from pathlib import Path

from ... import games_list
from ... import place_trips
from ...report import Table
from . import save as saves
from .save_checks import SaveReader, list_items, read_values, select_components

PLACES_FILE = Path("config") / "place-trips.json"
SCHEMA = 1
TICKS_PER_DAY = 60000            # RimWorld: one in-game day
CHUNK = 500                      # ids counted in one query


class PlacesError(ValueError):
    """What is wrong with a places file, in words."""


def places_files(explicit=None, environ=None, cwd=None):
    """The places files to read: the one named; else config/place-trips.json here; else that file in every RimWorld repository on
    the games list. PlacesError when there are none."""
    if explicit:
        return [Path(explicit)]
    here = Path(cwd or Path.cwd()) / PLACES_FILE
    if here.is_file():
        return [here]
    try:
        listed = games_list.entries(games_list.games_file(None, environ))
    except games_list.GamesListError:
        listed = []
    found = [e.folder / PLACES_FILE for e in listed if e.game == "rimworld" and (e.folder / PLACES_FILE).is_file()]
    if not found:
        raise PlacesError(f"No places file was named, there is none at {PLACES_FILE.as_posix()} here, and no RimWorld repository on "
                          "the games list has one. Name one with --places.")
    return found


def load_places(paths):
    """Every kind of place the files describe, checked."""
    kinds = []
    for path in paths:
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as problem:
            raise PlacesError(f"{Path(path).name} cannot be read: {problem}") from None
        if not isinstance(data, dict) or data.get("schemaVersion") != SCHEMA or not isinstance(data.get("places"), list):
            raise PlacesError(f"{Path(path).name} must hold schemaVersion {SCHEMA} and a list of places.")
        for one in data["places"]:
            for key in ("kind", "select", "name", "state"):
                if not one.get(key):
                    raise PlacesError(f"{Path(path).name}: a place lacks {key!r}: {one}")
            if not isinstance(one["select"], dict) or not one["select"].get("component"):
                raise PlacesError(f"{Path(path).name}: {one['kind']}'s select must name a component, and a list in it")
            names = one["name"] if isinstance(one["name"], list) else [one["name"]]
            kinds.append({"kind": one["kind"], "select": one["select"], "name": [str(n) for n in names], "state": one["state"],
                          "away": [str(a) for a in one.get("away") or []], "states": dict(one.get("states") or {}),
                          "since": one.get("since"), "held": one.get("held"), "written": one.get("written")})
    return kinds


def _number(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def read_places(conn, save, meta, kinds):
    """(the save's tick, its world seed, [place]) for one save: each place as place_trips' snapshot gives it, its seen counts
    still to fill."""
    reader = SaveReader(conn, save, meta)
    found = []
    for kind in kinds:
        read = {f"name{i}": path for i, path in enumerate(kind["name"])}
        read["state"] = kind["state"]
        for key in ("since", "held", "written"):
            if kind.get(key):
                read[key] = kind[key]
        try:
            components = select_components(conn, kind["select"])
        except ValueError as problem:
            raise saves.SaveError(f"place {kind['kind']}: {problem}") from None
        for component in components:
            saved = reader.component_values(component)
            items = list_items(saved, kind["select"]["list"]).values() if kind["select"].get("list") else [saved]
            for rows in items:
                values = read_values(rows, read)
                state = str(values.get("state") or "").strip()
                held = values.get("held") or []
                held = [held] if isinstance(held, str) else held
                found.append({"name": " ".join(str(values.get(f"name{i}") or "?").strip() for i in range(len(kind["name"]))),
                              "kind": kind["kind"], "state": kind["states"].get(state, state), "away": state in kind["away"],
                              "since": _number(values.get("since")), "held": [str(h).strip() for h in held],
                              "written": _number(values.get("written"))})
    row = conn.execute("SELECT ticks_game, world_seed FROM game").fetchone()
    tick = _number(row[0]) if row else None
    return tick, (row[1] if row else None), found


def seen_counts(conn, ids):
    """{id: how many things in the save carry it}, for the ids asked."""
    counts = {i: 0 for i in ids}
    ids = sorted(counts)
    for start in range(0, len(ids), CHUNK):
        part = ids[start:start + CHUNK]
        marks = ",".join("?" * len(part))
        for thing_id, count in conn.execute(f"SELECT thing_id, COUNT(*) FROM thing WHERE thing_id IN ({marks}) GROUP BY thing_id",
                                            part):
            counts[thing_id] = count
    return counts


def snapshots(save_paths, kinds, cache, indexer=None, environ=None, seed=None, progress=None):
    """The game-free snapshots of every save given, oldest first, and the saves passed over with why. A save of another world than
    `seed` (when given) is passed over."""
    read, skipped = [], []
    for number, path in enumerate(save_paths, 1):
        if progress:
            progress(f"Reading {path.name}", number, len(save_paths))
        try:
            index, _ = saves.ensure(path, cache, indexer, environ)
            with closing(saves.open_read_only(index)) as conn:
                tick, world, places = read_places(conn, path, saves.read_meta(index), kinds)
        except (saves.SaveError, OSError, ValueError) as problem:
            skipped.append((path.name, str(problem)))
            continue
        if seed is not None and world is not None and world != seed:
            skipped.append((path.name, "another world"))
            continue
        read.append((tick, path, index, places))
    read.sort(key=lambda r: (r[0] is None, r[0] or 0, r[1].name))
    out, previous = [], []
    for tick, path, index, places in read:
        wanted = {i for p in places for i in p["held"]} | {i for p in previous for i in p["held"]}
        with closing(saves.open_read_only(index)) as conn:
            seen = seen_counts(conn, wanted)
        out.append({"name": path.stem, "tick": tick, "places": places, "seen": seen})
        previous = places
    return place_trips.read_history(out), skipped


def report(save_paths, kinds, cache, indexer=None, environ=None, seed=None, top=30, progress=None):
    """rimworld-save places: the history report, with the snapshots for a program."""
    found_snapshots, skipped = snapshots(save_paths, kinds, cache, indexer, environ, seed, progress)
    found = place_trips.history(found_snapshots)
    rep = place_trips.report_history(found_snapshots, found, TICKS_PER_DAY, top)
    rep.lines.append("Read from each save's index, from frozen copies; a save read for the first time takes about a minute. "
                     "A finding is a state the rules say should not happen, not an in-game test.")
    if skipped:
        rep.section("Saves passed over", Table(["Save", "Why"], [list(s) for s in skipped]))
    rep.extra_data = {"snapshots": found_snapshots, **found}
    return rep


def chosen_saves(folder, pattern):
    """The saves in the folder whose names match the pattern (* and ?), newest written first."""
    return [p for p in saves.saves_in(folder) if fnmatch.fnmatch(p.stem.lower(), (pattern or "*").lower())]
