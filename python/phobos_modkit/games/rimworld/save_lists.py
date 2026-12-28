"""rimworld-save lists (1.353.0): any list a repository's mods keep in a save, as a table, from one entry of data.

First built for phobos-rimworld's letters that wait for something to come true (docs/development/research-letters-and-payback.md there,
RW40: "a report lists what waits"), and for every list after it: **a new list is a few lines of `config/save-lists.json`, never code**.
A report with rules of its own (plans, works, places) keeps its own.

**The file** is found as save checks find theirs: named, here, or in RimWorld's repositories on the games list.

    {"schemaVersion": 1,
     "lists": {
       "waits": {
         "question": "Which letters wait for something, and since when?",
         "select": {"component": "Example.GameComponent_Mail", "list": "Mail_Affairs"},
         "where": {"AffairStage": ["Waits", "True"]},
         "defaults": {"AffairStage": "None"},
         "columns": [{"label": "Letter", "read": "AffairKind"},
                     {"label": "Home", "read": "AffairHome", "as": "reference"},
                     {"label": "Waits since", "read": "AffairSince", "as": "world-tick"}]}}}

- `select` names a component's class and the list in it, as a save check does; `read`, and each key of `where`, is a path inside an item.
- `where` keeps the items whose value is one of those given. RimWorld saves no value equal to its default: `defaults` says what such a
  value is, by its path.
- `as` says what a column holds: `text` (the default), `reference` (a faction or a world object, by its name in the save),
  `game-tick` (counted from the game's start) or `world-tick` (from the world's): both are shown as days ago.
"""
from __future__ import annotations

import json
from pathlib import Path

from ... import games_list
from ...report import Fact, Report, Table
from .save_checks import SaveReader, list_items, read_values, select_components
from .save_plans import Names, _int, _text

LISTS_FILE = Path("config") / "save-lists.json"
SCHEMA = 1
TICKS_PER_DAY = 60000
KINDS = ("text", "reference", "game-tick", "world-tick")


class ListsError(ValueError):
    """What is wrong with a lists file, in words."""


def lists_files(explicit=None, environ=None, cwd=None):
    """The lists files to read: the one named; else config/save-lists.json here; else that file in every RimWorld repository on the
    games list. ListsError when there are none."""
    if explicit:
        return [Path(explicit)]
    here = Path(cwd or Path.cwd()) / LISTS_FILE
    if here.is_file():
        return [here]
    try:
        listed = games_list.entries(games_list.games_file(None, environ))
    except games_list.GamesListError:
        listed = []
    found = [e.folder / LISTS_FILE for e in listed if e.game == "rimworld" and (e.folder / LISTS_FILE).is_file()]
    if not found:
        raise ListsError(f"No lists file was named, there is none at {LISTS_FILE.as_posix()} here, and no RimWorld repository on the games "
                         "list has one. Name one with --lists.")
    return found


def load_lists(paths):
    """{name: its entry, checked}, from every file. A name in two files is refused."""
    found = {}
    for path in paths:
        name = Path(path).name
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as problem:
            raise ListsError(f"{name} cannot be read: {problem}") from None
        if not isinstance(data, dict) or data.get("schemaVersion") != SCHEMA or not isinstance(data.get("lists"), dict):
            raise ListsError(f"{name} must hold schemaVersion {SCHEMA} and lists.")
        for key, given in data["lists"].items():
            if key in found:
                raise ListsError(f"{name}: a list named {key} is in another file too")
            if not isinstance(given, dict) or not given.get("question"):
                raise ListsError(f"{name}: {key} must say which question it answers")
            select = given.get("select")
            if not isinstance(select, dict) or not select.get("component") or not select.get("list"):
                raise ListsError(f"{name}: {key}'s select must name a component and a list in it")
            columns = given.get("columns")
            if not isinstance(columns, list) or not columns or any(not isinstance(c, dict) or not c.get("label") or not c.get("read") for c in columns):
                raise ListsError(f"{name}: {key} needs columns, each with a label and what it reads")
            unknown = sorted({c.get("as", "text") for c in columns} - set(KINDS))
            if unknown:
                raise ListsError(f"{name}: {key} has a column as {', '.join(unknown)}; it may be {', '.join(KINDS)}")
            where = given.get("where") or {}
            if not isinstance(where, dict) or any(not isinstance(v, list) for v in where.values()):
                raise ListsError(f"{name}: {key}'s where gives each path a list of values")
            found[key] = {"question": str(given["question"]), "select": select, "where": where, "columns": columns,
                          "defaults": dict(given.get("defaults") or {})}
    return found


def _named(names, value):
    """What a saved reference ("Faction_2", "WorldObject_7") names, or the reference itself where the save has it no more."""
    kind, _, number = value.rpartition("_")
    known = names.factions if kind == "Faction" else names.places if kind == "WorldObject" else {}
    return known.get(number, value)


def rows_of(conn, reader, names, one, now, start):
    """One list's rows that its `where` keeps: [[each column's text]], in save order."""
    paths = {path: path for path in [*one["where"], *(column["read"] for column in one["columns"])]}
    found = []
    for component in select_components(conn, one["select"]):
        for rows in list_items(reader.component_values(component), one["select"]["list"]).values():
            values = {path: value if value is not None else one["defaults"].get(path) for path, value in read_values(rows, paths).items()}
            if any(_text(values[path]) not in {str(v) for v in wanted} for path, wanted in one["where"].items()):
                continue
            line = []
            for column in one["columns"]:
                value, kind = values[column["read"]], column.get("as", "text")
                if isinstance(value, list):
                    line.append(", ".join(_text(v) for v in value))
                elif kind == "reference":
                    line.append(_named(names, _text(value)))
                elif kind in ("game-tick", "world-tick"):
                    at, base = _int(value), now if kind == "game-tick" else None if now is None else now + (start or 0)
                    line.append("" if at is None else "?" if base is None else f"{(base - at) / TICKS_PER_DAY:.1f} days ago")
                else:
                    line.append(_text(value))
            found.append(line)
    return found


def report(conn, save, meta, files, name=None, top=30):
    """rimworld-save lists: one list's rows; or, with no name, which lists there are and how many each holds in this save."""
    lists = load_lists(files)
    if name is not None and name not in lists:
        raise ListsError(f"There is no list named {name}. There are: {', '.join(sorted(lists)) or 'none'}.")
    reader, names = SaveReader(conn, save, meta), Names(conn)
    row = conn.execute("SELECT ticks_game, game_start_abs_tick FROM game").fetchone() or (None, None)
    now, start = _int(row[0]), _int(row[1])
    held = {key: rows_of(conn, reader, names, one, now, start) for key, one in lists.items() if name in (None, key)}
    if name is None:
        rep = Report("Lists kept in this save")
        rep.section("Lists", Table(["List", "Question", "In this save"], [[key, lists[key]["question"], len(rows)] for key, rows in sorted(held.items())]))
        rep.lines.append("Name one to see what it holds.")
    else:
        one, rows = lists[name], held[name]
        rep = Report(one["question"])
        rep.facts.append(Fact("In this save", str(len(rows))))
        if rows:
            rep.section("Held", Table([column["label"] for column in one["columns"]], rows[:top], total=len(rows)))
    rep.extra_data = {"lists": {key: {"question": lists[key]["question"], "columns": [c["label"] for c in lists[key]["columns"]], "rows": rows}
                                for key, rows in held.items()}}
    return rep
