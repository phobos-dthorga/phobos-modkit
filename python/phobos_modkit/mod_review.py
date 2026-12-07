"""mod-review: what is new, switched or updated among a game's mods since the last review, and whether each is safe (1.215.0;
Harmony patches, 1.216.0).

    mod-review review --name GAME [--list KEY] [--since DATE] [--online] [--known] [--ours PREFIX] [--harmony]
                                                                                      the mods to review, and each one's health
    mod-review baseline --name GAME                                                   what the last accepted review saw
    mod-review accept --name GAME [--list KEY] [--apply]                              the review is read: move the baseline to now

The baseline is one file per game in the kit's cache (cache folder `mod-review`): the date, and for every mod on this PC its id,
name, Workshop number, whether it was on and Steam's update time. `accept --apply` writes it; nothing else here writes anything.
Before the first accept there is no baseline: the review then counts as new every mod the mod-list memory first saw on or after
`--since` (default: the last 7 days), and cannot tell what was switched on or off.

Each mod in the review is judged **as if it were switched on** (an off mod) or against the list without it (an on mod): its needs,
load order and incompatibilities from its own files, and the known problems the kit's feeds name (`--known`), keeping only what this
mod adds. With `--harmony`, the game's code reader (where it has one) reads each mod's Harmony patches, off mods included, and the
methods it patches that one of yours (`--ours`) patches too. With `--online`, Steam's public Workshop API says whether each item still exists, its title and its update time (one call,
no account). It only reads the game: it never changes a mod list, subscribes or switches a mod. Comments are read with
`steam-workshop report`, which is paced. No game in it: the game's mod-list adapter (`mod-list games`) says what is on this PC.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from importlib import import_module
import json
import os
from pathlib import Path
import sys

from . import cache as derived
from . import feeds
from . import mod_list as core
from .games import MOD_LIST_GAMES, mod_list_adapter, mod_list_game
from .manifest import ONLINE, READS, WRITES
from .report import Bullets, Fact, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_REFUSED, EXIT_USAGE = 0, 1, 2
CACHE_FOLDER = "mod-review"
BASELINE_FORMAT = 1
DEFAULT_DAYS = 7                 # with no baseline and no --since, mods first seen this many days back count as new (agent default)
REVIEW_LIST = "review"           # the key of a made-up list a mod is judged in; never written anywhere

# The kinds of change, in the order a review shows them.
NEW_ON, NEW_OFF, SWITCHED_ON, SWITCHED_OFF, UPDATED, REMOVED = (
    "new-on", "new-off", "switched-on", "switched-off", "updated", "removed")
KINDS = {NEW_ON: "New, switched on", NEW_OFF: "New, switched off", SWITCHED_ON: "Switched on",
         SWITCHED_OFF: "Switched off", UPDATED: "Updated on Steam", REMOVED: "Gone from this PC"}
JUDGED = (NEW_ON, NEW_OFF, SWITCHED_ON, SWITCHED_OFF, UPDATED)


class ReviewError(ValueError):
    """A request this command refuses, with the reason in words."""


@dataclass
class Change:
    kind: str
    key: str
    id: str
    name: str
    workshop_id: str = ""
    on: bool | None = None
    first_seen: str = ""
    updated: int = 0
    was_updated: int = 0
    health: list = field(default_factory=list)       # core.Problem this mod adds
    steam: dict = field(default_factory=dict)
    harmony: dict | None = None                       # the game's code reader's answer (1.216.0), when asked


# ---------------------------------------------------------------- the baseline

def baseline_file(game, environ=None, settings=None):
    return derived.folder(CACHE_FOLDER, None, environ, settings) / f"{core.SAFE_NAME.sub('-', game) or 'game'}.json"


def load_baseline(path):
    """The accepted baseline, or None when there is none or it is not one."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("format") != BASELINE_FORMAT or not isinstance(data.get("mods"), dict):
        return None
    return data


def write_baseline(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(temporary, path)


def update_times(adapter):
    """{Workshop number: Steam's update time} from Steam's own record of the game's items, where the adapter can read it."""
    record = adapter.workshop_record() if hasattr(adapter, "workshop_record") else None
    found = {}
    for part in ("WorkshopItemsInstalled", "WorkshopItemDetails"):
        for number, item in ((record or {}).get(part) or {}).items():
            if isinstance(item, dict):
                try:
                    found[number] = max(found.get(number, 0), int(item.get("timeupdated", 0)))
                except ValueError:
                    pass
    return found


def snapshot(adapter, mods, active_ids, times, now=None):
    """The baseline as it would be written now: one entry per mod key."""
    on = {adapter.key(i) for i in active_ids}
    entries = {}
    for mod in mods:
        key = adapter.key(mod.id)
        if key in entries:
            continue
        entries[key] = {"id": mod.id, "name": mod.name, "source": mod.source, "workshop_id": mod.workshop_id,
                        "on": key in on, "updated": times.get(mod.workshop_id, 0)}
    stamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")
    return {"format": BASELINE_FORMAT, "game": adapter.game, "at": stamp, "mods": entries}


def seeded(memory, since):
    """A baseline made from the mod-list memory, for a game never reviewed: every mod first seen before `since`, on or off
    unknown."""
    return {"format": BASELINE_FORMAT, "seeded": True, "at": since.isoformat(),
            "mods": {key: {"id": e.get("id", key), "name": e.get("name", ""), "workshop_id": e.get("workshop_id", ""),
                           "on": None, "updated": 0}
                     for key, e in memory.items() if str(e.get("first_seen", "9999")) < since.isoformat()}}


# ---------------------------------------------------------------- the diff

def diff(baseline, current, memory=None):
    """[Change] between two baselines' mods: new, switched, updated, gone. `memory` adds when each mod was first seen."""
    memory = memory or {}
    changes = []
    was = baseline["mods"]
    for key, now in current["mods"].items():
        first = (memory.get(key) or {}).get("first_seen", "")
        common = dict(key=key, id=now["id"], name=now["name"], workshop_id=now.get("workshop_id", ""), on=now["on"],
                      first_seen=first, updated=now.get("updated", 0))
        before = was.get(key)
        if before is None:
            changes.append(Change(NEW_ON if now["on"] else NEW_OFF, **common))
        elif before.get("on") is not None and before["on"] != now["on"]:
            changes.append(Change(SWITCHED_ON if now["on"] else SWITCHED_OFF, **common))
        elif before.get("updated") and now.get("updated") and now["updated"] != before["updated"]:
            changes.append(Change(UPDATED, was_updated=before["updated"], **common))
    for key, before in was.items():
        if key not in current["mods"]:
            changes.append(Change(REMOVED, key, before.get("id", key), before.get("name", ""), before.get("workshop_id", ""),
                                  before.get("on")))
    order = {kind: i for i, kind in enumerate(KINDS)}
    return sorted(changes, key=lambda c: (order[c.kind], c.name.lower()))


# ---------------------------------------------------------------- health

def _signature(problem):
    return (problem.kind, problem.id, problem.title)


def _judge(adapter, ids, installed, memory, subscribed, known):
    made_up = core.ModList(REVIEW_LIST, "the list under review", Path(), list(ids), writable=False)
    return core.check(adapter, made_up, installed, memory, None, subscribed, None, None, None, known)


def health(adapter, change, active_ids, installed, memory, subscribed=None, known=None, without=None):
    """What this mod adds to the list's problems: an off mod judged as switched on at the end of the list, an on mod against the
    list without it. `without` is the check of the active list, passed in so it is made once."""
    key = change.key
    if change.on:
        others = [i for i in active_ids if adapter.key(i) != key]
        before = _judge(adapter, others, installed, memory, subscribed, known)
        after = without if without is not None else _judge(adapter, active_ids, installed, memory, subscribed, known)
    else:
        before = without if without is not None else _judge(adapter, active_ids, installed, memory, subscribed, known)
        after = _judge(adapter, list(active_ids) + [change.id], installed, memory, subscribed, known)
    had = {_signature(p) for p in before}
    return [p for p in after if _signature(p) not in had and p.kind != "unchecked"]


# ---------------------------------------------------------------- the game's own part

def game_part(adapter):
    """The game's own mod-review module (`games/<game>/mod_review.py`, 1.216.0), found beside its mod-list adapter, or None."""
    package = type(adapter).__module__.rsplit(".", 1)[0]
    try:
        return import_module(f"{package}.mod_review")
    except ImportError:
        return None


def _code(adapter, changes, installed, active_ids, mods, ours, environ, notes):
    """Each judged mod's Harmony patches and the methods it shares with ours, where the game has a reader for its mods' code."""
    part = game_part(adapter)
    if part is None or not hasattr(part, "harmony"):
        notes.append(f"The tools cannot read {adapter.name}'s mods' code yet, so no patches were looked at.")
        return
    reviewed = [installed.find(c.id) for c in changes if c.kind in JUDGED]
    reviewed = [m for m in reviewed if m is not None]
    own = [m for m in mods if ours and m.id.lower().startswith(tuple(p.lower() for p in ours))]
    try:
        found, more = part.harmony(adapter, reviewed, active_ids, own, environ)
    except Exception as error:   # the review stands without it (no .NET SDK, a reader that failed); it says why
        notes.append(f"The mods' code could not be read ({error}).")
        return
    notes.extend(more)
    if not own:
        notes.append("No mods of your own were named (--ours), so no method is shown as shared with yours.")
    for change in changes:
        if change.kind in JUDGED:
            change.harmony = found.get(change.key, {"assemblies": 0, "patches": 0, "skipping": 0, "shared": [], "error": ""})


# ---------------------------------------------------------------- the whole review

def _active(adapter, list_key):
    lists = adapter.lists()
    if not lists:
        return None
    chosen = next((m for m in lists if m.key == list_key), None) if list_key else lists[0]
    if chosen is None:
        raise ReviewError(f"{adapter.name} has no list {list_key!r}; `mod-list lists --name {adapter.game}` names them")
    return chosen


def _steam(ids, post=None):
    from .steam.workshop import fetch_details, http_post
    return {item.id: item for item in fetch_details(sorted(ids), post or http_post)}


def survey(adapter, environ=None, settings=None, list_key=None, since=None, online=False, known=False, post=None, now=None,
           ours=(), harmony=False):
    """The review as plain data, and the snapshot `accept` would write."""
    now = now or datetime.now(timezone.utc)
    mods = adapter.installed()
    installed = core.Installed(adapter, mods)
    memory = core.remember(core.remembered_file(adapter.game, environ, settings), adapter, mods, now)
    chosen = _active(adapter, list_key)
    active_ids = list(chosen.ids) if chosen else []
    current = snapshot(adapter, mods, active_ids, update_times(adapter), now)
    notes = list(adapter.notes())
    path = baseline_file(adapter.game, environ, settings)
    baseline = None if since else load_baseline(path)
    if baseline is None:
        since = since or (now.date() - timedelta(days=DEFAULT_DAYS))
        baseline = seeded(memory, since)
        notes.append(f"No review has been accepted for {adapter.name} yet, so mods first seen on or after {since.isoformat()} "
                     "count as new, and what was switched on or off cannot be told.")
    subscribed = adapter.subscribed()
    known_lists = None
    if known:
        known_lists = feeds.kept_contents(derived.folder(feeds.CACHE_FOLDER, None, environ, settings), "known-problems")
        if not known_lists:
            notes.append("No known-problems feed has been read on this PC yet, so none were checked for.")
    changes = diff(baseline, current, memory)
    own = [c for c in changes if ours and c.id.lower().startswith(tuple(p.lower() for p in ours))]
    changes = [c for c in changes if c not in own]
    without = _judge(adapter, active_ids, installed, memory, subscribed, known_lists)
    for change in changes:
        if change.kind in JUDGED:
            change.health = health(adapter, change, active_ids, installed, memory, subscribed, known_lists, without)
    if harmony:
        _code(adapter, changes, installed, active_ids, mods, ours, environ, notes)
    if online:
        numbers = {c.workshop_id for c in changes if c.workshop_id}
        try:
            found = _steam(numbers, post) if numbers else {}
            for change in changes:
                item = found.get(change.workshop_id)
                if item is not None:
                    change.steam = {"exists": item.result == 1, "title": item.title, "updated": item.time_updated,
                                    "banned": bool(item.banned)}
        except Exception as error:   # the review stands without Steam; it says why
            notes.append(f"Steam could not be asked about the Workshop items ({error}); read again later.")
    return {"game": adapter.game, "name": adapter.name, "list": chosen.key if chosen else "",
            "list_label": chosen.label if chosen else "", "since": baseline.get("at", ""), "seeded": bool(baseline.get("seeded")),
            "baseline": str(path), "online": online, "notes": notes,
            "ours": [{"kind": c.kind, "id": c.id, "name": c.name} for c in own],
            "counts": {kind: sum(1 for c in changes if c.kind == kind) for kind in KINDS},
            "changes": [_change_data(c) for c in changes]}, current


def _change_data(change):
    return {"kind": change.kind, "key": change.key, "id": change.id, "name": change.name, "workshop_id": change.workshop_id,
            "on": change.on, "first_seen": change.first_seen, "updated": change.updated, "was_updated": change.was_updated,
            "health": [core.problem_data(p) for p in change.health], "steam": change.steam,
            "harmony": change.harmony}


def _when(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).date().isoformat() if seconds else ""


def review_report(data):
    to_review = sum(n for kind, n in data["counts"].items() if kind != REMOVED)
    report = Report(f"Mod review: {to_review} mods to review for {data['name']}")
    report.facts += [Fact("Game", data["name"]), Fact("Since", data["since"][:10] or "unknown"),
                     Fact("List", data["list_label"] or "none")]
    report.lines.append("Each mod is judged as if it were switched on, keeping only the problems it adds to the list.")
    for note in data["notes"]:
        report.lines.append(note)
    for kind, label in KINDS.items():
        rows = [c for c in data["changes"] if c["kind"] == kind]
        if not rows:
            continue
        table = []
        for c in rows:
            said = "; ".join(f"{p['severity']}: {p['title']}" for p in c["health"]) or ("" if kind == REMOVED else "Nothing found.")
            steam = c["steam"]
            if steam and not steam.get("exists"):
                said = "Gone from Steam. " + said
            code = c.get("harmony")
            if code and code["patches"]:
                said += (f" Harmony: {code['patches']} patches"
                         + (f", {len(code['shared'])} on methods yours patch" if code["shared"] else "") + ".")
            table.append([c["name"], c["id"], c["workshop_id"], c["first_seen"], _when(c["updated"]), said])
        report.section(f"{label} ({len(rows)})", Table(["Mod", "Id", "Workshop", "First seen", "Steam update", "Health"], table))
    shared = [[c["name"], s["target"], s["kind"] + (", may skip the original" if s["canSkip"] else ""), s["patch"],
               ", ".join(s["ours"])] for c in data["changes"] for s in ((c.get("harmony") or {}).get("shared") or [])]
    if shared:
        report.section(f"Methods yours patch too ({len(shared)})",
                       Table(["Mod", "Method", "Its patch", "Patch method", "Yours"], shared))
    if data.get("ours"):
        report.lines.append("Your own mods, not judged here: " + "; ".join(
            f"{o['name']} ({KINDS[o['kind']].lower()})" for o in data["ours"]) + ".")
    if not data["changes"]:
        report.lines.append("Nothing has changed since the last review.")
    return report


def accept(adapter, current, environ=None, settings=None, apply=False):
    path = baseline_file(adapter.game, environ, settings)
    on = sum(1 for e in current["mods"].values() if e["on"])
    report = Report(f"Mod review: {'accepted' if apply else 'would accept'} {len(current['mods'])} mods ({on} on) "
                    f"as reviewed for {adapter.name}")
    report.lines.append(f"The baseline file: {path}.")
    if apply:
        write_baseline(path, current)
    else:
        report.lines.append("Nothing was written: add --apply to move the baseline to now.")
    return report, {"ok": True, "applied": apply, "baseline": str(path), "mods": len(current["mods"]), "on": on}


def baseline_report(adapter, environ=None, settings=None):
    path = baseline_file(adapter.game, environ, settings)
    data = load_baseline(path)
    if data is None:
        report = Report(f"Mod review: no review accepted yet for {adapter.name}")
        report.lines.append(f"`mod-review accept --name {adapter.game} --apply` writes one at {path}.")
        return report, {"baseline": None, "path": str(path)}
    on = sum(1 for e in data["mods"].values() if e.get("on"))
    report = Report(f"Mod review: last accepted {data['at'][:10]}, {len(data['mods'])} mods ({on} on)")
    report.section("Mods", Table(["Mod", "Id", "Workshop", "On", "Steam update"],
                                 [[e["name"], e["id"], e.get("workshop_id", ""), "yes" if e.get("on") else "no",
                                   _when(e.get("updated", 0))] for e in sorted(data["mods"].values(),
                                                                                key=lambda e: e["name"].lower())]))
    return report, {"baseline": data, "path": str(path)}


# ---------------------------------------------------------------- the command

def _day(text):
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a date: write it as 2026-12-07") from None


def _parser():
    p = argparse.ArgumentParser(prog="mod-review", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", required=True)
    r = sub.add_parser("review", help="the mods new, switched or updated since the last review, and each one's health")
    r.add_argument("--since", type=_day, help="count as new every mod first seen on or after this date (YYYY-MM-DD), "
                                              "instead of the accepted baseline")
    r.add_argument("--online", action="store_true", help="also ask Steam's public Workshop API about each item (no account)")
    r.add_argument("--ours", action="append", default=[], metavar="PREFIX",
                   help="ids starting with this are your own mods: listed apart, not judged (repeatable)")
    r.add_argument("--harmony", action="store_true",
                   help="also read each mod's code for its Harmony patches, and the methods yours patch too (needs the .NET SDK "
                        "the first time; the game's code reader, where it has one)")
    r.add_argument("--known", action="store_true", help="also judge the known problems the kit's feeds last gave (no network)")
    b = sub.add_parser("baseline", help="what the last accepted review saw")
    a = sub.add_parser("accept", help="the review is read: move the baseline to now (writes only with --apply)")
    a.add_argument("--apply", action="store_true", help="write the baseline; without it, say what would be written")
    for parser in (r, b, a):
        parser.add_argument("--name", required=True, help="the game, by name or id (RimWorld, project-zomboid)")
        parser.add_argument("--data", help="the game's own data folder, where the tools would not find it")
        parser.add_argument("--settings", help="a JSON settings file with the games' paths")
        parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    for parser in (r, a):
        parser.add_argument("--list", dest="list_key", metavar="KEY",
                            help="the list that counts as switched on (default: the game's first, RimWorld's active mods)")
    return p


def main(argv=None, out=None, environ=None, post=None, now=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()

    def write(report, data):
        out.write((envelope_text("mod-review", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")

    row = mod_list_game(args.name)
    if row is None:
        names = ", ".join(r[1] for r in MOD_LIST_GAMES)
        write(Report(f"Mod review: the tools cannot read {args.name}'s mods yet"), {"ok": False,
              "refusal": f"only {names} so far"})
        return EXIT_REFUSED
    adapter = mod_list_adapter(row, environ, args.settings, args.data)
    try:
        if args.report == "baseline":
            report, data = baseline_report(adapter, environ, args.settings)
        elif args.report == "accept":
            _, current = survey(adapter, environ, args.settings, args.list_key, now=now)
            report, data = accept(adapter, current, environ, args.settings, args.apply)
        else:
            data, _ = survey(adapter, environ, args.settings, args.list_key, args.since, args.online, args.known, post, now,
                             args.ours, args.harmony)
            report = review_report(data)
    except (ReviewError, OSError) as error:
        write(Report("Mod review: refused"), {"ok": False, "refusal": str(error)})
        return EXIT_REFUSED
    write(report, data)
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS, "surface": "mod-review",
            "question": "Which mods are new, switched or updated since I last looked, and is each one safe?",
            "reports": {"review": {"effect": ONLINE, "when": "--online"},
                        "baseline": {"question": "What did my last accepted mod review see?"},
                        "accept": {"effect": WRITES, "when": "--apply", "question": None,
                                   "note": "writes only the review's baseline file in the kit's cache (mod-review/<game>.json)"}}}


if __name__ == "__main__":
    sys.exit(main())
