"""RimWorld's half of the plans report (1.290.0): a repository's plans of attack and what each side knows, read from one save through
the save index, as the game-free snapshot `plans.report` takes.

**Where they are saved is the repository's data**, in `config/operations.json` (found as save checks find theirs: named, here, or in
RimWorld's repositories on the games list). It names each list's component and the paths a save check reads, the value each field
takes when the game left it out (RimWorld saves no value equal to its default), the state each stage stands for, and the generic
kind each saved kind of knower or subject is:

    {"schemaVersion": 1,
     "plans": {"select": {"component": "Example.GameComponent_Operations", "list": "Operations_Plans"},
               "read": {"id": "PlanId", "sender": "PlanFaction", "from": "PlanTown", "fromName": "PlanTownName",
                        "targetKind": "PlanTargetKind", "target": "PlanTarget", "reason": "PlanReason", "cause": "PlanCause",
                        "stage": "PlanStage", "since": "PlanSince", "tiles": "PlanTiles", "stages": "PlanStages/li[*]",
                        "stageTicks": "PlanStageTicks/li[*]"},
               "defaults": {"stage": "Look", "targetKind": "Map"},
               "states": {"Look": "afoot", "Gather": "afoot", "Ripe": "afoot", "Struck": "struck", "StoodDown": "ended"}},
     "facts": {"select": {"component": "Example.GameComponent_Knowledge", "list": "Knowledge_Facts"},
               "read": {"knowerKind": "KnowerKind", "knower": "Knower", "subjectKind": "SubjectKind", "subject": "Subject",
                        "way": "Way", "learned": "Learned", "until": "Until", "sure": "Sure", "detail": "Detail/li[*]"},
               "defaults": {"knowerKind": "Faction", "subjectKind": "Thing", "knower": 0, "subject": 0, "learned": 0, "sure": 1},
               "never": -1},
     "kinds": {"Faction": "faction", "Town": "place", "Site": "place", "Colony": "colony", "Thing": "thing",
               "WorldObject": "place", "Map": "map", "Tile": "tile", "Kind": "kind", "Plan": "plan"}}

A plan's sender is a faction reference (`Faction_` and its load ID), its `from` a world object's ID. A generic kind is one of
`faction`, `place` (a world object), `map` (by its unique ID, named by the world object it belongs to), `colony` (the player's
faction), `thing`, `tile`, `kind` and `plan`; a saved kind the file does not name is shown as its own word. Either list may be left out.
"""
from __future__ import annotations

import json
from pathlib import Path

from ... import games_list
from ... import plans as plans_core
from .save_checks import SaveReader, list_items, read_values, select_components

OPERATIONS_FILE = Path("config") / "operations.json"
SCHEMA = 1
TICKS_PER_DAY = 60000            # RimWorld: one in-game day
PLAYER_FACTION_PREFIX = "Player"
KINDS = ("faction", "place", "map", "colony", "thing", "tile", "kind", "plan")


class OperationsError(ValueError):
    """What is wrong with an operations file, in words."""


def operations_files(explicit=None, environ=None, cwd=None):
    """The operations files to read: the one named; else config/operations.json here; else that file in every RimWorld repository on
    the games list. OperationsError when there are none."""
    if explicit:
        return [Path(explicit)]
    here = Path(cwd or Path.cwd()) / OPERATIONS_FILE
    if here.is_file():
        return [here]
    try:
        listed = games_list.entries(games_list.games_file(None, environ))
    except games_list.GamesListError:
        listed = []
    found = [e.folder / OPERATIONS_FILE for e in listed if e.game == "rimworld" and (e.folder / OPERATIONS_FILE).is_file()]
    if not found:
        raise OperationsError(f"No operations file was named, there is none at {OPERATIONS_FILE.as_posix()} here, and no RimWorld "
                              "repository on the games list has one: no mod there keeps plans of attack. Name one with --operations.")
    return found


def load_operations(paths):
    """Every file's lists, checked: [{"plans": part or None, "facts": part or None, "kinds": {...}}]."""
    found = []
    for path in paths:
        name = Path(path).name
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as problem:
            raise OperationsError(f"{name} cannot be read: {problem}") from None
        if not isinstance(data, dict) or data.get("schemaVersion") != SCHEMA:
            raise OperationsError(f"{name} must hold schemaVersion {SCHEMA}.")
        kinds = data.get("kinds") or {}
        if not isinstance(kinds, dict) or any(v not in KINDS for v in kinds.values()):
            raise OperationsError(f"{name}: kinds must map saved words to {', '.join(KINDS)}")
        one = {"kinds": dict(kinds)}
        for part, needed in (("plans", ("sender", "target")), ("facts", ("knower", "subject"))):
            given = data.get(part)
            if given is None:
                one[part] = None
                continue
            select, read = given.get("select") if isinstance(given, dict) else None, given.get("read") if isinstance(given, dict) else None
            if not isinstance(select, dict) or not select.get("component") or not select.get("list"):
                raise OperationsError(f"{name}: {part}' select must name a component and a list in it")
            if not isinstance(read, dict) or any(key not in read for key in needed):
                raise OperationsError(f"{name}: {part}' read must give at least {' and '.join(needed)}")
            if part == "plans" and not isinstance(given.get("states"), dict):
                raise OperationsError(f"{name}: plans must say which state each stage stands for (states)")
            one[part] = {"select": select, "read": dict(read), "defaults": dict(given.get("defaults") or {}),
                         "states": dict(given.get("states") or {}), "never": given.get("never")}
        if one["plans"] is None and one["facts"] is None:
            raise OperationsError(f"{name} names neither plans nor facts.")
        found.append(one)
    return found


def _int(value):
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def _float(value):
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def _text(value):
    return "" if value is None else str(value).strip()


class Names:
    """The save's factions, world objects and maps, by the numbers plans and facts name them with."""

    def __init__(self, conn):
        self.factions = {str(_int(load)): name or def_ for load, def_, name in conn.execute("SELECT load_id, def, name FROM faction")}
        self.players = {str(_int(load)) for load, def_ in conn.execute("SELECT load_id, def FROM faction")
                        if str(def_ or "").startswith(PLAYER_FACTION_PREFIX)}
        self.places = {str(_int(oid)): name or def_ for oid, def_, name in conn.execute("SELECT object_id, def, name FROM world_object")}
        self.maps = {}
        for unique, parent in conn.execute("SELECT unique_id, world_object FROM map"):
            number = str(parent or "").rpartition("_")[2]
            self.maps[str(_int(unique))] = self.places.get(number) or f"map {unique}"

    def named(self, kind, ident, kept_plans=()):
        ident = _text(ident)
        if kind == "faction":
            number = ident.rpartition("_")[2] if ident.startswith("Faction_") else ident
            return {"kind": kind, "id": number, "name": self.factions.get(number, f"faction {number}"), "standing": number in self.factions}
        if kind == "colony":
            name = next((self.factions[p] for p in sorted(self.players) if p in self.factions), "the colony")
            return {"kind": kind, "id": ident or "0", "name": name, "standing": True}
        if kind == "place":
            return {"kind": kind, "id": ident, "name": self.places.get(ident, f"place {ident}"), "standing": ident in self.places}
        if kind == "map":
            return {"kind": kind, "id": ident, "name": self.maps.get(ident, f"map {ident}"), "standing": ident in self.maps}
        if kind == "plan":
            return {"kind": kind, "id": ident, "name": f"plan {ident}", "standing": ident in kept_plans}
        return {"kind": kind, "id": ident, "name": f"{kind} {ident}", "standing": None}


def _items(reader, conn, part):
    """Each saved item of one list, as {field: value} with the part's defaults filled in."""
    found = []
    for component in select_components(conn, part["select"]):
        for rows in list_items(reader.component_values(component), part["select"]["list"]).values():
            values = read_values(rows, part["read"])
            for key, default in part["defaults"].items():
                if values.get(key) is None:
                    values[key] = default
            found.append(values)
    return found


def read_snapshot(conn, save, meta, files):
    """The game-free snapshot of one save's plans and facts, for `plans.report`."""
    reader = SaveReader(conn, save, meta)
    names = Names(conn)
    row = conn.execute("SELECT ticks_game FROM game").fetchone()
    snapshot = {"format": plans_core.FORMAT, "tick": _int(row[0]) if row else None, "ticksPerDay": TICKS_PER_DAY, "plans": [], "facts": []}
    for one in files:
        kinds = one["kinds"]
        part = one["plans"]
        if part:
            for values in _items(reader, conn, part):
                stage = _text(values.get("stage"))
                stages, ticks = values.get("stages") or [], values.get("stageTicks") or []
                stages = [stages] if isinstance(stages, str) else stages
                ticks = [ticks] if isinstance(ticks, str) else ticks
                target_kind = kinds.get(_text(values.get("targetKind")), _text(values.get("targetKind")) or "map")
                place = values.get("from")
                plan = {"id": _int(values.get("id")), "sender": names.named("faction", values.get("sender")),
                        "from": None if place is None else {**names.named("place", place),
                                                            **({"name": _text(values["fromName"])} if values.get("fromName") else {})},
                        "target": names.named(target_kind, values.get("target")), "reason": _text(values.get("reason")),
                        "cause": _text(values.get("cause")), "stage": stage, "state": part["states"].get(stage, plans_core.AFOOT),
                        "since": _int(values.get("since")), "tiles": _float(values.get("tiles")),
                        "stages": [[_text(s), _int(t)] for s, t in zip(stages, ticks + [None] * (len(stages) - len(ticks)))],
                        "commander": _text(values.get("commander")), "campaign": _int(values.get("campaign"))}
                snapshot["plans"].append(plan)
    kept = {str(p["id"]) for p in snapshot["plans"]}
    for one in files:
        kinds, part = one["kinds"], one["facts"]
        if not part:
            continue
        for values in _items(reader, conn, part):
            until = _int(values.get("until"))
            if until is not None and part.get("never") is not None and until == _int(part["never"]):
                until = None
            detail = values.get("detail") or []
            detail = [detail] if isinstance(detail, str) else detail
            knower_kind = kinds.get(_text(values.get("knowerKind")), _text(values.get("knowerKind")))
            subject_kind = kinds.get(_text(values.get("subjectKind")), _text(values.get("subjectKind")))
            snapshot["facts"].append({"knower": names.named(knower_kind, values.get("knower"), kept),
                                      "subject": names.named(subject_kind, values.get("subject"), kept),
                                      "way": _text(values.get("way")), "learned": _int(values.get("learned")), "until": until,
                                      "sure": _float(values.get("sure")) if _float(values.get("sure")) is not None else 1.0,
                                      "detail": [d for d in (_int(x) for x in detail) if d is not None]})
    return snapshot


def report(conn, save, meta, files, top=30):
    """rimworld-save plans: the report, with the snapshot for a program."""
    rep = plans_core.report(read_snapshot(conn, save, meta, files), top)
    rep.lines.append("Where plans and facts are saved comes from the repository's config/operations.json. RimWorld leaves out a value "
                     "equal to its default, so a field missing from the save takes the default that file gives.")
    return rep
