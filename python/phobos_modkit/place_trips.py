"""place-trips: whether a place put away (closed, rested, asleep) comes back as it went, for any game whose places can be put away.

    python -m phobos_modkit place-trips compare BEFORE.json AFTER.json   one round trip, thing by thing
    python -m phobos_modkit place-trips runs trips.jsonl                 a run of many round trips (a game run's, or any runner's)
    python -m phobos_modkit place-trips history snapshots.json           a series of saves: each place's states, and every held thing followed

**A print** is what a place holds at one moment, as JSON (format 1): `{"format": 1, "place": "cabin of Osprey", "trip": 3, "taken":
"before", "tick": 120000, "things": [...], "layers": {...}}`. Each thing is `{"id", "def", "cell": [x, z], "turn", "stack",
"hitPoints", "quality", "person"}`; a game may add fields of its own, which are compared as its kind is. `layers` are the place's own
figures besides its things (a grid's sum, a zone's cell count, a component's saved text), each compared whole. A print that could
not be taken says why in `refused`.

**The comparison** is the one D'thorga Framework's `RoomRoundTripRule` makes (phobos-rimworld, rooms that close RL8): things matched
by id; **missing** (there before, not after), **extra** (after, not before), **changed** (its kind, stack, hit points, quality, or a
field of the game's own), **moved** (only its cell or its turn), and here also **layer** (a layer differs). Nothing differs: the place
came back exactly.

**A run** is many prints, a `before` and an `after` for each trip of each place, one JSON a line or one file a print in a folder. It
says per place how many trips came back exactly, the differences of the others, and **the whole run's drift**: the first print
against the last, which catches a loss too small to see in one trip (a hit point a trip).

**A history** follows places through a series of saves of one game, oldest first (a game's adapter builds it: RimWorld's is
`rimworld-save places --history`). Each save gives every place's state, whether that state is away (closed, asleep), when it went
away, the ids it holds, the count it wrote when it went, and how many times each of those ids appears anywhere in the save. Its
findings: **a count that disagrees** with what was written; **a thing in two places** (held, and also elsewhere in the same save);
**a thing that left while away** (held in one save and not the next, with no opening between); **a place gone with things held**,
whose things are nowhere; and, worth a look but no fault, **a thing not seen after opening**, which may have been eaten or used.

Everything here is game-free: the game's part is what it writes into the prints and the snapshots.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from .manifest import READS
from .report import Bullets, Fact, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_DIFFERS, EXIT_USAGE = 0, 1, 2
FORMAT = 1
BEFORE, AFTER = "before", "after"
MISSING, EXTRA, MOVED, CHANGED, LAYER = "missing", "extra", "moved", "changed", "layer"
CHANGES = (MISSING, EXTRA, CHANGED, MOVED, LAYER)
PLACE_FIELDS = ("cell", "turn")                       # a difference only here is a move
KIND_FIELDS = ("def", "stack", "hitPoints", "quality", "person")
SHOWN = 12                                            # differences listed per trip or place before "and N more"
FAULT, LOOK = "fault", "look"
TEXT_SHOWN = 60                                       # characters of a layer's value shown in a difference


class TripsError(ValueError):
    """What is wrong with a print, a run or a history, in words."""


# -------------------------------------------------- prints

def read_print(value, where="a print"):
    """A print checked and made plain: {place, trip, taken, tick, things: [dict], layers: dict, refused}. Ids are kept as text, so
    a game's numbers and another's names compare alike."""
    if not isinstance(value, dict):
        raise TripsError(f"{where} is not a JSON object")
    if value.get("format", FORMAT) != FORMAT:
        raise TripsError(f"{where} is format {value.get('format')}; this kit reads format {FORMAT}")
    things = value.get("things") or []
    if not isinstance(things, list):
        raise TripsError(f"{where}: things must be a list")
    plain = []
    for number, thing in enumerate(things):
        if not isinstance(thing, dict) or thing.get("id") in (None, ""):
            raise TripsError(f"{where}: thing {number} has no id")
        one = dict(thing)
        one["id"] = str(thing["id"])
        if isinstance(one.get("cell"), list):
            one["cell"] = list(one["cell"])
        plain.append(one)
    layers = value.get("layers") or {}
    if not isinstance(layers, dict):
        raise TripsError(f"{where}: layers must be an object")
    taken = value.get("taken")
    if taken not in (None, BEFORE, AFTER):
        raise TripsError(f"{where}: taken is {taken!r}, not before or after")
    return {"place": str(value.get("place") or "the place"), "trip": value.get("trip"), "taken": taken,
            "tick": value.get("tick"), "things": plain, "layers": layers, "refused": value.get("refused") or None}


def load_print(path):
    path = Path(path)
    try:
        return read_print(json.loads(path.read_text(encoding="utf-8")), path.name)
    except (OSError, ValueError) as problem:
        if isinstance(problem, TripsError):
            raise
        raise TripsError(f"{path.name} cannot be read: {problem}") from None


def _cell_text(thing):
    cell = thing.get("cell")
    return ",".join(str(c) for c in cell) if isinstance(cell, list) else str(cell)


def _kind_text(thing):
    return f"{thing.get('def')} x{thing.get('stack')} hp {thing.get('hitPoints')} q {thing.get('quality')}"


def _short(value):
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True)
    return text if len(text) <= TEXT_SHOWN else text[:TEXT_SHOWN - 1] + "…"


def compare(before, after):
    """Every difference between two prints, as RoomRoundTripRule finds them: in the first print's order, then the extras in the
    second's, then the layers by name. [] when the place came back exactly. Each: {id, change, def, detail}."""
    later, order = {}, []
    for thing in after["things"]:
        if thing["id"] not in later:
            later[thing["id"]] = thing
            order.append(thing["id"])
    differences, seen = [], set()
    for was in before["things"]:
        if was["id"] in seen:
            continue
        seen.add(was["id"])
        now = later.get(was["id"])
        if now is None:
            differences.append({"id": was["id"], "change": MISSING, "def": was.get("def"), "detail": f"was at {_cell_text(was)}"})
            continue
        own = sorted((set(was) | set(now)) - {"id", *PLACE_FIELDS, *KIND_FIELDS})
        changed = [f for f in (*KIND_FIELDS, *own) if was.get(f) != now.get(f)]
        if changed:
            extra = [f"{f} {was.get(f)} -> {now.get(f)}" for f in own if f in changed]
            differences.append({"id": was["id"], "change": CHANGED, "def": was.get("def"),
                                "detail": "; ".join([f"{_kind_text(was)} -> {_kind_text(now)}", *extra])})
        elif any(was.get(f) != now.get(f) for f in PLACE_FIELDS):
            differences.append({"id": was["id"], "change": MOVED, "def": was.get("def"),
                                "detail": f"{_cell_text(was)} turn {was.get('turn')} -> {_cell_text(now)} turn {now.get('turn')}"})
    for thing_id in order:
        if thing_id not in seen:
            extra = later[thing_id]
            differences.append({"id": thing_id, "change": EXTRA, "def": extra.get("def"), "detail": f"at {_cell_text(extra)}"})
    for name in sorted(set(before["layers"]) | set(after["layers"])):
        was, now = before["layers"].get(name), after["layers"].get(name)
        if was != now:
            differences.append({"id": name, "change": LAYER, "def": "", "detail": f"{_short(was)} -> {_short(now)}"})
    return differences


# -------------------------------------------------- runs of many trips

def read_run(path):
    """The prints of a run: one JSON a line in a file, or every *.json in a folder (by name). [] for an empty file."""
    path = Path(path)
    prints = []
    if path.is_dir():
        for one in sorted(path.glob("*.json")):
            prints.append(load_print(one))
        return prints
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as problem:
        raise TripsError(f"{path.name} cannot be read: {problem}") from None
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip():
            try:
                prints.append(read_print(json.loads(line), f"{path.name} line {number}"))
            except ValueError as problem:
                if isinstance(problem, TripsError):
                    raise
                raise TripsError(f"{path.name} line {number} is not JSON: {problem}") from None
    return prints


def judge_run(prints):
    """Each place's trips: [{place, trips, clean, differing: [{trip, differences}], refused: [{trip, why}], drift, changes}], in
    the order places first appear. A trip with a before and no after (or the other way) is refused, with why."""
    places = {}
    for one in prints:
        trips = places.setdefault(one["place"], {})
        trips.setdefault(one["trip"], {})[one["taken"] or AFTER] = one
    judged = []
    for place, trips in places.items():
        clean, differing, refused, changes = 0, [], [], Counter()
        firsts, lasts = [], []
        for trip in sorted(trips, key=lambda t: (t is None, t if isinstance(t, (int, float)) else str(t))):
            pair = trips[trip]
            why = next((p["refused"] for p in pair.values() if p["refused"]), None)
            if why is None and (BEFORE not in pair or AFTER not in pair):
                why = "its " + (AFTER if BEFORE in pair else BEFORE) + " print is missing"
            if why:
                refused.append({"trip": trip, "why": why})
                continue
            firsts.append(pair[BEFORE])
            lasts.append(pair[AFTER])
            found = compare(pair[BEFORE], pair[AFTER])
            if found:
                differing.append({"trip": trip, "differences": found})
                changes.update(d["change"] for d in found)
            else:
                clean += 1
        drift = compare(firsts[0], lasts[-1]) if firsts else []
        judged.append({"place": place, "trips": clean + len(differing) + len(refused), "clean": clean, "differing": differing,
                       "refused": refused, "drift": drift, "changes": dict(changes),
                       "things": len(firsts[0]["things"]) if firsts else 0})
    return judged


def run_is_clean(judged):
    return bool(judged) and all(not p["differing"] and not p["refused"] and not p["drift"] for p in judged)


# -------------------------------------------------- a history across saves

def _snapshot(value, number):
    if not isinstance(value, dict):
        raise TripsError(f"snapshot {number} is not a JSON object")
    places = []
    for one in value.get("places") or []:
        if not isinstance(one, dict) or not one.get("name"):
            raise TripsError(f"snapshot {number}: every place needs a name")
        places.append({"name": str(one["name"]), "kind": str(one.get("kind") or "place"), "state": str(one.get("state") or ""),
                       "away": bool(one.get("away")), "since": one.get("since"),
                       "held": [str(i) for i in one.get("held") or []], "written": one.get("written")})
    seen = value.get("seen") or {}
    return {"name": str(value.get("name") or f"save {number}"), "tick": value.get("tick"), "places": places,
            "seen": {str(k): int(v) for k, v in seen.items()}}


def read_history(value):
    """A history checked: {"snapshots": [...]} or a bare list, sorted oldest first by tick (then name)."""
    snapshots = value.get("snapshots") if isinstance(value, dict) else value
    if not isinstance(snapshots, list):
        raise TripsError("a history is a list of snapshots, or an object with one under snapshots")
    found = [_snapshot(s, n) for n, s in enumerate(snapshots)]
    return sorted(found, key=lambda s: (s["tick"] is None, s["tick"] or 0, s["name"]))


def _ids_text(ids, shown=SHOWN):
    ids = list(ids)
    return ", ".join(ids[:shown]) + (f" and {len(ids) - shown} more" if len(ids) > shown else "")


def history(snapshots):
    """Each place's line through the saves, and the findings. {places: [{name, kind, rows: [{save, tick, state, away, held,
    written}], wentAway, longestAway}], findings: [{level, place, save, what, text, ids}]}."""
    lines, findings = {}, []
    previous = None
    for snap in snapshots:
        here = {p["name"]: p for p in snap["places"]}
        held_here = Counter(i for p in snap["places"] for i in p["held"])
        for place in snap["places"]:
            line = lines.setdefault(place["name"], {"name": place["name"], "kind": place["kind"], "rows": [], "wentAway": 0,
                                                    "longestAway": 0})
            line["rows"].append({"save": snap["name"], "tick": snap["tick"], "state": place["state"], "away": place["away"],
                                 "held": len(place["held"]), "written": place["written"]})
            if place["away"]:
                if place["written"] is not None and int(place["written"]) != len(place["held"]):
                    findings.append({"level": FAULT, "place": place["name"], "save": snap["name"], "what": "count",
                                     "text": f"holds {len(place['held'])}, wrote {place['written']} when it went away", "ids": []})
                since = place["since"] if place["since"] is not None else snap["tick"]
                if since is not None and snap["tick"] is not None:
                    line["longestAway"] = max(line["longestAway"], int(snap["tick"]) - int(since))
            twice = [i for i in place["held"] if snap["seen"].get(i, held_here[i]) > held_here[i] or held_here[i] > 1]
            if twice:
                findings.append({"level": FAULT, "place": place["name"], "save": snap["name"], "what": "twice",
                                 "text": f"{len(twice)} held thing(s) also elsewhere in the save: {_ids_text(twice)}", "ids": twice})
        if previous is not None:
            _between(previous, snap, here, findings)
        for place in snap["places"]:
            was = next((p for p in (previous or {"places": []})["places"] if p["name"] == place["name"]), None)
            if place["away"] and (was is None or not was["away"] or was["since"] != place["since"]):
                lines[place["name"]]["wentAway"] += 1
        previous = snap
    return {"places": list(lines.values()), "findings": findings}


def _between(before, after, here, findings):
    """Findings from one save to the next, for each place that was away in the first."""
    for was in before["places"]:
        if not was["away"] or not was["held"]:
            continue
        now = here.get(was["name"])
        seen = after["seen"]
        nowhere = [i for i in was["held"] if seen.get(i, 0) == 0 and not any(i in p["held"] for p in after["places"])]
        if now is None:
            if nowhere:
                findings.append({"level": FAULT, "place": was["name"], "save": after["name"], "what": "gone",
                                 "text": f"the place is gone, and {len(nowhere)} of its {len(was['held'])} held thing(s) are nowhere "
                                         f"in the save: {_ids_text(nowhere)}", "ids": nowhere})
            continue
        stayed = now["away"] and now["since"] == was["since"]
        if stayed:
            left = [i for i in was["held"] if i not in set(now["held"])]
            if left:
                where = [i for i in left if i not in nowhere]
                findings.append({"level": FAULT, "place": was["name"], "save": after["name"], "what": "left",
                                 "text": f"{len(left)} thing(s) left while it stayed away"
                                         + (f", {len(where)} of them now elsewhere" if where else ", and are nowhere in the save")
                                         + f": {_ids_text(left)}", "ids": left})
        elif nowhere:
            findings.append({"level": LOOK, "place": was["name"], "save": after["name"], "what": "unseen",
                             "text": f"{len(nowhere)} of the {len(was['held'])} thing(s) it held are not in the save since it "
                                     f"opened (eaten, used or lost): {_ids_text(nowhere)}", "ids": nowhere})


# -------------------------------------------------- reports

def report_compare(before, after, differences):
    rep = Report("Place trips: " + ("came back exactly" if not differences else f"{len(differences)} difference(s)"))
    rep.facts += [Fact("Place", before["place"]), Fact("Things", f"{len(before['things'])} before, {len(after['things'])} after")]
    rep.lines.append("A print before the place was put away against a print after it came back, thing by thing, matched by id.")
    if differences:
        rep.section("Differences", _difference_table(differences, len(differences)))
    return rep


def _difference_table(differences, total, top=None):
    shown = differences if top is None else differences[:top]
    return Table(["Id", "Change", "Kind", "Detail"], [[d["id"], d["change"], d["def"] or "", d["detail"]] for d in shown],
                 total=total if total > len(shown) else None)


def report_run(judged, top=SHOWN):
    clean = run_is_clean(judged)
    rep = Report("Place trips: " + ("every trip came back exactly" if clean else "a run with differences" if judged else "no trips"))
    trips = sum(p["trips"] for p in judged)
    rep.lines.append(f"{trips} round trip(s) of {len(judged)} place(s): each place's print before it was put away against its "
                     f"print after it came back, and the first print against the last for the whole run's drift.")
    if judged:
        rep.section("Places", Table(["Place", "Things", "Trips", "Exact", "Differing", "Refused", "Drift"],
                                    [[p["place"], p["things"], p["trips"], p["clean"], len(p["differing"]), len(p["refused"]),
                                      len(p["drift"])] for p in judged]))
    for p in judged:
        if p["differing"]:
            first = p["differing"][0]
            kinds = ", ".join(f"{p['changes'][c]} {c}" for c in CHANGES if p["changes"].get(c))
            rep.section(f"{p['place']}: {len(p['differing'])} trip(s) differ ({kinds}); the first, trip {first['trip']}",
                        _difference_table(first["differences"], len(first["differences"]), top))
        if p["drift"]:
            rep.section(f"{p['place']}: the whole run's drift, first print against last",
                        _difference_table(p["drift"], len(p["drift"]), top))
        if p["refused"]:
            rep.section(f"{p['place']}: trips refused", Bullets([f"trip {r['trip']}: {r['why']}" for r in p["refused"][:top]]
                                                                + ([f"and {len(p['refused']) - top} more"] if len(p["refused"]) > top else [])))
    return rep


def report_history(snapshots, found, ticks_per_day=None, top=30):
    faults = [f for f in found["findings"] if f["level"] == FAULT]
    looks = [f for f in found["findings"] if f["level"] == LOOK]
    rep = Report("Place history: " + (f"{len(faults)} fault(s)" if faults else "nothing lost" if found["places"] else "no places"))
    rep.lines.append(f"{len(found['places'])} place(s) followed through {len(snapshots)} save(s), oldest first. Every thing a place "
                     "held while away is followed to the next save.")
    if snapshots:
        rep.facts += [Fact("Saves", f"{snapshots[0]['name']} to {snapshots[-1]['name']}")]

    def days(ticks):
        return f"{ticks / ticks_per_day:,.1f} days" if ticks_per_day else f"{ticks:,} ticks"

    if found["places"]:
        rows = []
        for line in found["places"][:top]:
            last = line["rows"][-1]
            rows.append([line["name"], line["kind"], len(line["rows"]), line["wentAway"], days(line["longestAway"]),
                         f"{last['state']} ({last['save']})", last["held"]])
        rep.section("Places", Table(["Place", "Kind", "Saves", "Went away", "Longest away", "Last seen", "Held"], rows,
                                    total=len(found["places"]) if len(found["places"]) > top else None))
    if faults:
        rep.section("Faults", Table(["Place", "Save", "What", "Says"], [[f["place"], f["save"], f["what"], f["text"]] for f in faults[:top]],
                                    total=len(faults) if len(faults) > top else None))
    if looks:
        rep.section("Worth a look", Table(["Place", "Save", "Says"], [[f["place"], f["save"], f["text"]] for f in looks[:top]],
                                          total=len(looks) if len(looks) > top else None))
    return rep


# -------------------------------------------------- the command

def _parser():
    p = argparse.ArgumentParser(prog="place-trips", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", required=True)
    c = sub.add_parser("compare", help="one round trip: a place's print before it was put away against its print after, thing by thing")
    c.add_argument("before", help="the print before, a JSON file")
    c.add_argument("after", help="the print after, a JSON file")
    r = sub.add_parser("runs", help="a run of many round trips: each place's exact trips, the others' differences, the whole run's drift")
    r.add_argument("path", help="the run's prints: a file of one JSON a line, or a folder of *.json")
    h = sub.add_parser("history", help="places followed through a series of saves: their states, and every held thing")
    h.add_argument("path", help="the snapshots, a JSON file (a game's adapter writes them; RimWorld's is rimworld-save places)")
    h.add_argument("--ticks-per-day", type=int, help="the game's ticks in a day, to show time away in days")
    for one in (c, r, h):
        one.add_argument("--top", type=int, default=SHOWN, help=f"rows per table (default {SHOWN})")
        one.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        one.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, out=None):
    """compare and runs exit 1 when anything differs, so a runner can chain on them; history exits 1 for a fault."""
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    try:
        if args.report == "compare":
            before, after = load_print(args.before), load_print(args.after)
            found = compare(before, after)
            rep, data, code = report_compare(before, after, found), {"differences": found}, EXIT_DIFFERS if found else EXIT_OK
        elif args.report == "runs":
            judged = judge_run(read_run(args.path))
            clean = run_is_clean(judged)
            rep, data, code = report_run(judged, args.top), {"clean": clean, "places": judged}, EXIT_OK if clean else EXIT_DIFFERS
        else:
            try:
                snapshots = read_history(json.loads(Path(args.path).read_text(encoding="utf-8")))
            except (OSError, ValueError) as problem:
                if isinstance(problem, TripsError):
                    raise
                raise TripsError(f"{Path(args.path).name} cannot be read: {problem}") from None
            found = history(snapshots)
            rep = report_history(snapshots, found, args.ticks_per_day, args.top)
            data = found
            code = EXIT_DIFFERS if any(f["level"] == FAULT for f in found["findings"]) else EXIT_OK
    except TripsError as problem:
        print(redact(str(problem)), file=sys.stderr)
        return EXIT_USAGE
    out.write((envelope_text("place-trips", rep, redact, data) if args.json else render_markdown(rep, redact)) + "\n")
    return code


MANIFEST = {"game": None, "parser": _parser, "effect": READS, "surface": "place-trips",
            "question": "Does a place put away (closed, rested, asleep) come back as it went, and has a save lost anything it held?",
            "reports": {"compare": {}, "runs": {}, "history": {}}}


if __name__ == "__main__":
    sys.exit(main())
