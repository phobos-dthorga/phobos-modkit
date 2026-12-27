"""Save checks for RimWorld: the rows the kit's check engine judges, read from a save (1.119.0).

A check's `select` chooses things from the save's index (by def, class, place or map, with * and ? as wildcards); its `read` names
values in each thing's own saved data by their path, as `rimworld-save thing` shows them. In a path `*` stands for any run of
characters within one step and `**` for any run across steps, so `PhobosWorkStore_Held/innerList/li[*]/stackCount` reads every
item's stack. A path with a wildcard reads a list, in save order; one without reads a single value, or None when it is not saved.

Two kinds of check need no rule of their own, because the adapter knows what to look for:

- `numbers`: any value saved as NaN or infinity under the paths named (default: every path naming Phobos), the mark of a division by
  nothing. RimWorld writes a float's NaN as "NaN" and its infinities as "Infinity" and "-Infinity".
- `references`: any value under the paths named that refers to a thing (RimWorld writes "Thing_" and the thing's ID) that is not in
  the save. The game drops such a reference when it loads, with an error in its log.
- `factions` (1.237.0): any faction in the save whose type (its FactionDef) no active mod defines, read from the installed mods'
  Def index. The game cannot make such a faction when the save loads: it drops it, with errors, and whatever was the faction's goes
  with it. `without` lists package IDs to count as already switched off, so a save can be checked before a mod is taken away. It
  needs no `select`: every faction is read.

**A game component's saved state** (1.264.0): a `select` of `component` (its class, with * and ?) reads the game's, the world's or
a map's component instead of things, and with `list` (the name of a list it saves) gives one row for each item of that list, its
paths read from inside the item: `{"component": "Phobos.Framework.Rooms.GameComponent_PhobosRooms", "list": "PhobosRooms_Ledgers"}`
reads each saved room as a row, so `PhobosRoom_Held/innerList/li[*]/id` lists what it holds. Things it holds are cut out as a
holder's are, keeping their def, id and stack. `component` and `list` take no `def`, `class`, `place` or `map` beside them.

**What stands around a thing** (1.347.0): `counts` names values counted on the row's own map: things, `{"def": ..., "class": ...}` with
* and ?, or cells of one terrain, `{"terrain": defName}`, in one `layer` (`terrain`, `under-terrain`, `foundation` or
`temporary-terrain`, the layer over the others: a flood); with `"here": true`, only the cell the thing stands on. A `select` of
`{"each": "map"}` gives a row for each map, for a rule about a map as a whole. A row on no map counts None.

Every rule also has `now`, the game's tick when the save was written, and `ofPlayer`, whether the thing's saved faction is the
player's (1.131.0; None for a component's row, which belongs to no faction): a vehicle another faction keeps off a map is not updated, so its saved histories can be months old.
"""
from __future__ import annotations

import re
import sqlite3
import xml.etree.ElementTree as ET

from ...checks import Expression, Row, judge, Result
from ...query import Filters
from .save_reports import PLAYER_FACTION_PREFIX
from . import grids, save_thing

KINDS = ("numbers", "references", "factions")
DEFAULT_PATHS = "**Phobos**"
_REFERENCE = re.compile(r"Thing_(.+)")


def path_pattern(pattern):
    """A case-blind whole match: ** is any run, * any run within one step (no /), ? one character; the rest is literal."""
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out), re.IGNORECASE | re.DOTALL)


def has_wildcard(pattern):
    return "*" in pattern or "?" in pattern


def read_values(rows, read):
    """{name: value or list} from one thing's (path, value) rows: a path with a wildcard gives every match in save order."""
    found = {}
    for name, pattern in read.items():
        compiled = path_pattern(pattern)
        if has_wildcard(pattern):
            found[name] = [v for p, v in rows if compiled.fullmatch(p)]
        else:
            found[name] = next((v for p, v in rows if compiled.fullmatch(p)), None)
    return found


THING_SELECT = ("def", "class", "place", "map")
TERRAIN_LAYERS = tuple(kind.key for kind in grids.GRIDS.values() if kind.def_type == "TerrainDef")
COMPONENT_SELECT = ("component", "list")


def select_things(conn, select):
    """The things a check's `select` names: (row id, thing ID, def, class, start, end, place, map, x, z), in index order."""
    unknown = sorted(set(select) - set(THING_SELECT))
    if unknown:
        raise ValueError("select takes def, class, place and map, or component and list, not " + ", ".join(unknown))
    filters = Filters()
    filters.text("t.def", select.get("def"))
    filters.text("t.class", select.get("class"))
    filters.equal("pl.place", select.get("place"))
    filters.equal("t.map", select.get("map"))
    sql = ("SELECT t.id, t.thing_id, t.def, t.class, t.start, t.\"end\", pl.place, t.map, t.pos_x, t.pos_z "
           "FROM thing t LEFT JOIN thing_place pl ON pl.id = t.id" + filters.where + " ORDER BY t.id")
    return conn.execute(sql, filters.params).fetchall()


def select_components(conn, select):
    """The components a `select` of `component` names: (row id, class, start, end, scope, map position), in index order."""
    unknown = sorted(set(select) - set(COMPONENT_SELECT))
    if unknown:
        raise ValueError("a select of component takes only component and list, not " + ", ".join(unknown))
    if not select.get("component"):
        raise ValueError("a select of component needs the component's class")
    filters = Filters()
    filters.text("c.class", select["component"])
    sql = ("SELECT c.id, c.class, c.start, c.\"end\", "
           "CASE WHEN e.path LIKE 'savegame/game/maps/%' THEN 'map' WHEN e.path LIKE 'savegame/game/world/%' THEN 'world' "
           "ELSE 'game' END, m.position "
           "FROM component c JOIN element_path e ON e.id = c.path_id LEFT JOIN map m ON m.id = c.map"
           + filters.where + " ORDER BY c.id")
    try:
        return conn.execute(sql, filters.params).fetchall()
    except sqlite3.OperationalError as problem:  # an index built before 1.225.0 does not say where a component sits
        if "no such column" in str(problem):
            raise ValueError("this save's index was built before components' places were recorded: run it again with "
                             "--rebuild") from None
        raise


def list_items(saved, name):
    """{item number: its (path, value) rows, paths from inside the item} for the list <name> in a component's saved rows."""
    head = re.compile(re.escape(name) + r"/li\[(\d+)\]((?:[/@\[].*)?)$", re.IGNORECASE | re.DOTALL)
    items = {}
    for path, value in saved:
        found = head.match(path)
        if found:
            rest = found.group(2)
            items.setdefault(int(found.group(1)), []).append((rest[1:] if rest.startswith("/") else rest, value))
    return items


def where_text(place, map_, x, z):
    if place == "map" and x is not None:
        return f"map {map_} at {x}, {z}"
    return f"a {place}" if place else "elsewhere in the save"


class SaveReader:
    """One save's things, each read once however many checks ask for it."""

    def __init__(self, conn, save, meta):
        self.conn, self.save, self.meta = conn, save, meta
        self._values, self._ids = {}, None

    def values(self, thing):
        row_id, _, _, _, start, end = thing[:6]
        if row_id not in self._values:
            self._values[row_id] = save_thing.values_of(self.conn, self.save, self.meta, row_id, start, end)
        return self._values[row_id]

    def now(self):
        """The game's tick when the save was written, or None."""
        if not hasattr(self, "_now"):
            row = self.conn.execute("SELECT ticks_game FROM game").fetchone()
            self._now = int(row[0]) if row and row[0] is not None else None
        return self._now

    def map_ids(self):
        """The unique ids of the maps the save holds, in save order (1.272.0): a record of ours that names a map by its id can be held to
        the maps there are."""
        if not hasattr(self, "_maps"):
            self._maps = [int(r[0]) for r in self.conn.execute("SELECT unique_id FROM map ORDER BY position") if r[0] is not None]
        return self._maps

    def world_object_ids(self):
        """The ids of the world map's objects the save holds (1.290.0): towns, sites, caravans. A record of ours that names a place by
        its id can be held to the places there are; a place razed or gone is no longer saved."""
        if not hasattr(self, "_world_objects"):
            self._world_objects = [int(r[0]) for r in self.conn.execute("SELECT object_id FROM world_object ORDER BY id") if r[0] is not None]
        return self._world_objects

    def faction_refs(self):
        """The save's factions as a thing or a record refers to them, "Faction_" and the load ID (1.290.0), in save order."""
        if not hasattr(self, "_faction_refs"):
            self._faction_refs = [f"Faction_{r[0]}" for r in self.conn.execute("SELECT load_id FROM faction ORDER BY id") if r[0] is not None]
        return self._faction_refs

    def player_factions(self):
        """The player's factions as a thing saves them ("Faction_" and the load ID)."""
        if not hasattr(self, "_players"):
            self._players = {f"Faction_{r[0]}" for r in self.conn.execute("SELECT load_id FROM faction WHERE def LIKE ?",
                                                                          (PLAYER_FACTION_PREFIX + "%",))}
        return self._players

    def component_values(self, component):
        """(path, value) for everything one component saved, the things it holds cut out as a holder's are."""
        row_id, _, start, end = component[:4]
        key = ("component", row_id)
        if key not in self._values:
            if start is None or end is None:
                raise ValueError("this save's index does not say where its components sit: run it again with --rebuild")
            inside = self.conn.execute("SELECT thing_id, def, start, \"end\", stack FROM thing WHERE start >= ? AND \"end\" <= ? "
                                       "ORDER BY start", (start, end)).fetchall()
            outermost, reach = [], -1
            for held in inside:
                if held[2] >= reach:
                    outermost.append(held)
                    reach = held[3]
            data = save_thing._cut_held(save_thing._read_slice(self.save, self.meta, start, end), start, outermost)
            try:
                self._values[key] = save_thing.flatten(ET.fromstring(data))
            except ET.ParseError as problem:
                raise save_thing.ThingError(f"A component's part of the save could not be read as XML ({problem}).") from None
        return self._values[key]

    def map_positions(self):
        """The maps' places in the save, which its things name them by."""
        return [r[0] for r in self.conn.execute("SELECT position FROM map ORDER BY position")]

    def count(self, what, position, cell):
        """How many things, or cells of a terrain, a rule's `counts` entry finds on the map at <position>; None for a row on no map."""
        what = dict(what)
        layer, terrain, here = what.pop("layer", TERRAIN_LAYERS[0]), what.pop("terrain", None), what.pop("here", False)
        if terrain is None:
            unknown = sorted(set(what) - {"def", "class"})
            if unknown or not what or here:
                raise ValueError("counts takes def and class for things, or terrain, layer and here for cells" +
                                 (", not " + ", ".join(unknown) if unknown else ""))
            return None if position is None else len(select_things(self.conn, {**what, "place": "map", "map": position}))
        if what or layer not in TERRAIN_LAYERS:
            raise ValueError("counts of terrain takes a layer (" + ", ".join(TERRAIN_LAYERS) + ") and here, and nothing else")
        if position is None or (here and None in cell):
            return None
        if not hasattr(self, "_grids"):
            self._grids = {}
        if position not in self._grids:
            self._grids[position] = grids.load_map(self.conn, position)
        found, number = self._grids[position], grids.base_short_hash(terrain)
        cells = found.values.get(layer)
        if cells is None:                    # the game leaves nothing out, but an older index may
            return 0
        return int(cells[found.index(int(cell[0]), int(cell[1]))] == number) if here else cells.count(number)

    def thing_ids(self):
        if self._ids is None:
            self._ids = {r[0].lower() for r in self.conn.execute("SELECT thing_id FROM thing WHERE thing_id IS NOT NULL")}
        return self._ids


def _subjects(check, reader):
    """(id, label, kind, saved rows, whether the player's or None, map, cell) for each thing, component item or map the select names."""
    if "each" in check.select:
        if check.select != {"each": "map"}:
            raise ValueError('a select of each takes "map" and nothing else')
        for position in reader.map_positions():
            yield f"map {position}", f"map {position}", "map", [], None, position, (None, None)
        return
    if "component" in check.select or "list" in check.select:
        name = check.select.get("list")
        for component in select_components(reader.conn, check.select):
            cls, scope, map_ = component[1] or "", component[4], component[5]
            short = cls.rsplit(".", 1)[-1]
            where = f"map {map_}'s" if scope == "map" else f"the {scope}'s"
            saved = reader.component_values(component)
            if not name:
                yield short, f"{short}, {where} component", cls, saved, None, map_, (None, None)
                continue
            for number, rows in sorted(list_items(saved, name).items()):
                yield (f"{short} {name}[{number}]", f"{name} item {number} of {short}, {where} component", cls, rows, None, map_, (None, None))
        return
    for thing in select_things(reader.conn, check.select):
        saved = reader.values(thing)
        faction = next((v for p, v in saved if p == "faction"), None)
        yield (thing[1], f"{thing[1]}, {where_text(*thing[6:10])}", thing[2] or "", saved,
               faction is not None and faction.strip() in reader.player_factions(), thing[7] if thing[6] == "map" else None, thing[8:10])


def _rows_for(check, reader):
    rows = []
    paths = path_pattern(check.options.get("paths", DEFAULT_PATHS)) if check.kind in KINDS else None
    for ident, label, kind, saved, of_player, position, cell in _subjects(check, reader):
        if check.kind == "numbers":
            values = {"bad": [p for p, v in saved if paths.fullmatch(p) and v.strip().lower() in
                              ("nan", "infinity", "-infinity", "∞", "-∞")]}
        elif check.kind == "references":
            known = reader.thing_ids()
            values = {"bad": [f"{p} = {v}" for p, v in saved if paths.fullmatch(p)
                              and (m := _REFERENCE.fullmatch(v.strip())) and m.group(1).lower() not in known]}
        else:
            values = read_values(saved, check.read)
            values.update({name: reader.count(what, position, cell) for name, what in check.counts.items()})
            values.setdefault("now", reader.now())
            values.setdefault("ofPlayer", of_player)
            values.setdefault("maps", reader.map_ids())
            values.setdefault("worldObjects", reader.world_object_ids())
            values.setdefault("factions", reader.faction_refs())
        rows.append(Row(ident, label, values, kind))
    return rows


_KIND_RULES = {
    "numbers": ("count(bad) > 0", "{count(bad)} values saved as NaN or infinity: {bad}"),
    "references": ("count(bad) > 0", "{count(bad)} references to things the save does not hold: {bad}"),
    "factions": ("count(bad) > 0", "its type {first(bad)} is defined by {first(source)}: the game drops the faction when the save loads"),
}


def faction_rows(conn, check, faction_types):
    """A row for each faction in the save; its `bad` names its type when no active mod defines it, or only a mod in `without` does,
    and `source` says which. <faction_types> is {FactionDef name: (its mod's name, package ID)} from the installed mods' Defs, or
    None when they could not be read."""
    if faction_types is None:
        raise ValueError("it needs the installed mods' Defs, which could not be read (or --no-defs was given)")
    without = check.options.get("without", [])
    if isinstance(without, str):
        without = [without]
    gone = {str(p).lower() for p in without}
    rows = []
    for load_id, def_name, name in conn.execute("SELECT load_id, def, name FROM faction WHERE def IS NOT NULL ORDER BY load_id"):
        mod, package = faction_types.get(def_name, (None, None))
        source = ("no active mod" if package is None
                  else f"only {mod or package}, counted as switched off" if package.lower() in gone else None)
        rows.append(Row(f"Faction_{load_id}", f"{name or def_name} (Faction_{load_id})",
                        {"bad": [def_name] if source else [], "source": [source] if source else []}, def_name))
    return rows


def run(conn, save, meta, checks, faction_types=None):
    """A Result for each save check, in the file's order. <faction_types> serves the factions kind (see faction_rows)."""
    reader = SaveReader(conn, save, meta)
    results = []
    for check in checks:
        if check.kind in _KIND_RULES:
            fault, says = _KIND_RULES[check.kind]
            check.fault = check.fault or Expression(fault, check.id)
            check.says = check.says or says
        try:
            if check.kind == "factions":
                results.append(judge(check, faction_rows(conn, check, faction_types)))
                continue
            if not check.select:
                raise ValueError("it needs \"select\", saying which things to read (reading every thing would take minutes)")
            results.append(judge(check, _rows_for(check, reader)))
        except (ValueError, save_thing.ThingError) as problem:
            results.append(Result(check, problem=str(problem)))
    return results
