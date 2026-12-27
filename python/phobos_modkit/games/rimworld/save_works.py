"""RimWorld's half of the works report (1.347.0): what a repository's mods build in stages, and what wears, read from one save through the
save index, as the game-free snapshot `works.report` takes.

**Where they are saved, and what each stage takes, is the repository's data**: its `config/works.json`, found as save checks find
theirs (named, here, or in RimWorld's repositories on the games list), and its own Defs (docs/works.md says the file's shape). Each
work's `save` names what holds it, and the keys it keeps:

- `select` (things, as a save check selects them) or `world` (world objects, by `def` and `class`, with * and ?);
- `when`: a key that must be true, for a thing that is only sometimes a work;
- `done`, `share`, `brought` and, where a stage's goods are paid at once, `paid`. RimWorld saves no value equal to its default, so one
  not saved is nothing done, nothing worked, nothing brought.

What was brought may be saved as a dictionary (a good to its count) or as a list of `thingDef` and `count`; both are read.
"""
from __future__ import annotations

from pathlib import Path
import re

from ... import bill_tree, games_list
from ... import works as works_core
from ...query import Filters
from . import bill_tree as rimworld_bills
from .save_checks import SaveReader, select_things, where_text
from .save_plans import _float, _int, _text

WORKS_FILE = bill_tree.CONFIG
_LEFT_OUT = 1      # the count the game does not save


def works_files(explicit=None, environ=None, cwd=None):
    """The works files to read: the one named; else config/works.json here; else that file in every RimWorld repository on the games
    list. BillsError when there are none."""
    if explicit:
        return [Path(explicit)]
    here = Path(cwd or Path.cwd()) / WORKS_FILE
    if here.is_file():
        return [here]
    try:
        listed = games_list.entries(games_list.games_file(None, environ))
    except games_list.GamesListError:
        listed = []
    found = [e.folder / WORKS_FILE for e in listed if e.game == "rimworld" and (e.folder / WORKS_FILE).is_file()]
    if not found:
        raise bill_tree.BillsError(f"No works file was named, there is none at {WORKS_FILE.as_posix()} here, and no RimWorld repository on "
                                   "the games list has one: no mod there builds in stages. Name one with --works.")
    return found


def _value(rows, key):
    return next((v for p, v in rows if p == key), None) if key else None


def brought(rows, key):
    """{good: count} of what was brought, from a saved dictionary (`Key[Steel]`) or a saved list of thingDef and count."""
    found, at = {}, None
    if not key:
        return found
    entry = re.compile(re.escape(key) + r"\[([^\]/]+)\]$")
    listed = re.compile(re.escape(key) + r"/li(?:\[\d+\])?/(thingDef|count)$")
    for path, value in rows:
        one = entry.match(path)
        if one:
            found[one.group(1)] = found.get(one.group(1), 0) + (_int(value) or 0)
            continue
        one = listed.match(path)
        if one and one.group(1) == "thingDef":      # the game leaves a count of 1 out
            at = _text(value)
            found[at] = found.get(at, 0) + _LEFT_OUT
        elif one and at:
            found[at] += (_int(value) or 0) - _LEFT_OUT
    return {good: count for good, count in found.items() if count}


class _World:
    """The save's world objects, their values and the names a person knows places by."""

    def __init__(self, conn):
        self.conn = conn
        self.names = {str(_int(oid)): name or def_ for oid, def_, name in conn.execute("SELECT object_id, def, name FROM world_object")}
        self.maps = {}
        for position, parent in conn.execute("SELECT position, world_object FROM map"):
            self.maps[position] = self.names.get(str(parent or "").rpartition("_")[2]) or f"map {position}"

    def objects(self, select):
        """(ID, def, name, its (path, value) rows) for each world object a `world` select names."""
        unknown = sorted(set(select) - {"def", "class"})
        if unknown:
            raise ValueError("a works file's world takes def and class, not " + ", ".join(unknown))
        filters = Filters()
        filters.text("w.def", select.get("def"))
        filters.text("w.class", select.get("class"))
        sql = "SELECT w.object_id, w.def, w.name, w.tile FROM world_object w" + filters.where + " ORDER BY w.id"
        for oid, def_, name, tile in self.conn.execute(sql, filters.params).fetchall():
            rows = self.conn.execute("SELECT path, value FROM world_object_value_view WHERE object_id = ? ORDER BY id", (oid,)).fetchall()
            yield oid, def_, name, tile, rows

    def where(self, thing):
        """The place of a thing's index row (as `select_things` gives it), in words."""
        place, map_ = thing[6], thing[7]
        return self.maps.get(map_, f"map {map_}") if place == "map" and map_ is not None else (place or "")


def _wearing(defs, def_type):
    """"System/quantity" -> what it is and what mends it, for each quantity a system shows as wear."""
    found = {}
    for name in defs.of(def_type):
        system = defs.get(def_type, name)
        service = system.find("service")
        for quantity in system.findall("quantities/li"):
            if _text(quantity.findtext("wearTrend")).lower() != "true":
                continue
            wears = _text(quantity.findtext("name"))
            mended = service is not None and wears in [_text(e.text) for e in service.findall("restores/li/quantity")]
            due = _float(service.findtext("dueAbove")) if mended and _text(service.findtext("dueQuantity")) == wears else None
            supplies = {c.tag: _int(c.text) or 0 for c in (service.find("supplies") if mended and service.find("supplies") is not None else [])
                        if isinstance(c.tag, str)}
            found[f"{name}/{wears}"] = {"name": defs.label(name, def_type), "due": due, "needs": supplies,
                                        "dock": mended and _text(service.findtext("inDock")).lower() == "true",
                                        "work": _float(service.findtext("work")) if mended else None}
    return found


def _named(rows, fallback):
    """What the player calls a thing: a vehicle's or a pawn's saved name, else its kind's label."""
    return next((v for p, v in rows if p in ("name/name", "name/nameInt", "name/nick") and v and v != "null"), None) or fallback


def read_snapshot(conn, save, meta, files):
    """The game-free snapshot of one save's works and wear, for `works.report`."""
    reader, world = SaveReader(conn, save, meta), _World(conn)
    snapshot = {"format": works_core.FORMAT, "works": [], "wear": [], "goods": {}, "notes": []}
    for path in files:
        path = Path(path)
        config = bill_tree.load_config(path.parent.parent, path)
        works = rimworld_bills.Works(path.resolve().parent.parent, config)
        per_day = float(config.get("benchWorkPerDay") or rimworld_bills.BENCH_WORK_PER_DAY)
        for work in works.works:
            keys = work.get("save")
            if not keys:
                continue
            found = []
            if keys.get("world"):
                for oid, def_, name, tile, rows in world.objects(keys["world"]):
                    found.append((f"{oid}", def_, name or works.defs.label(def_, work["defs"]), f"tile {tile}", f"tile {tile}", True, rows))
            else:
                for thing in select_things(conn, keys.get("select") or {}):
                    rows = reader.values(thing)
                    faction = _value(rows, "faction")
                    found.append((thing[1], thing[2], _named(rows, works.defs.label(thing[2], work["defs"])), world.where(thing),
                                  where_text(*thing[6:10]) if thing[6] == "map" else "", faction is not None and faction.strip() in reader.player_factions(), rows))
            for ident, def_, name, place, spot, ours, rows in found:
                if keys.get("when") and _text(_value(rows, keys["when"])).lower() != "true":
                    continue
                element = works.defs.get(work["defs"], def_)
                before = _int(element.findtext(work["before"])) if element is not None and work.get("before") else 0
                stages = works.whole(work, def_)
                snapshot["works"].append({
                    "id": ident, "name": name + (f": {work['name']}" if work.get("name") else ""), "place": place, "spot": spot, "ours": ours,
                    "before": before or 0,
                    "done": _int(_value(rows, keys.get("done"))) or 0, "share": _float(_value(rows, keys.get("share"))) or 0.0,
                    "paid": _text(_value(rows, keys.get("paid"))).lower() == "true", "brought": brought(rows, keys.get("brought")),
                    "stages": [{k: s[k] for k in ("name", "days", "needs")} for s in stages]})
        for wear in config.get("wear") or []:
            wearing = _wearing(works.defs, wear["systems"])
            for thing in select_things(conn, wear["select"]):
                rows = reader.values(thing)
                parts = []
                for key, what in wearing.items():
                    worn = _float(_value(rows, f"{wear['values']}[{key}]"))
                    if worn is not None:
                        parts.append({"id": key, "name": what["name"], "worn": worn, "due": what["due"], "dock": what["dock"], "needs": what["needs"],
                                      "days": None if what["work"] is None else round(what["work"] / per_day, 2)})
                faction = _value(rows, "faction")
                if parts:
                    snapshot["wear"].append({"id": thing[1], "name": _named(rows, thing[1]), "place": world.where(thing),
                                             "ours": faction is not None and faction.strip() in reader.player_factions(), "parts": parts})
        for counts in [s["needs"] for w in snapshot["works"] for s in w["stages"]] + [w["brought"] for w in snapshot["works"]] \
                + [p["needs"] for t in snapshot["wear"] for p in t["parts"]]:
            for good in counts:
                snapshot["goods"].setdefault(good, works.defs.label(good))
        snapshot["notes"] += [note for note in works.defs.notes if note not in snapshot["notes"]]
    return snapshot


def report(conn, save, meta, files, top=30):
    """rimworld-save works: the report, with the snapshot for a program."""
    rep = works_core.report(read_snapshot(conn, save, meta, files), top)
    rep.lines.append("Where each work is saved comes from the repository's config/works.json, and what its stages take from that repository's "
                     "own Defs: a role another installed mod fills in the game is counted as our own part here.")
    return rep
