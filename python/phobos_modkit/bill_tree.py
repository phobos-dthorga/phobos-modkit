"""bills: what a great work really costs: every stage's goods opened down to raw goods and bench work (1.347.0).

    bills list --root REPO                 each work built in stages: its work at the site, at the benches, and its slowest bench
    bills tree --root REPO [--work NAME]   one work opened up: stages, benches, made goods, raw goods and the tree itself

A repository names its works in config/works.json (docs/works.md), whose "game" picks the adapter that reads them from the repository's
own data. First built for phobos-rimworld's strategic submarine (its docs/development/strategic-submarine-yard.md, YD30c): "what does
she really cost, and which bench is the bottleneck?", worked out by sums before anybody plays it.

It only reads, and everything it says is a sum of the repository's own figures: nothing here was measured in a game.
"""
from __future__ import annotations

import argparse
from collections import Counter
from fnmatch import fnmatchcase
from importlib import import_module
import json
import math
import os
from pathlib import Path
import sys

from .manifest import READS
from .report import Bullets, Code, Fact, Finding, Findings, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_USAGE = 0, 2
FORMAT, SCHEMA = 1, 1
CONFIG = Path("config") / "works.json"
PEOPLE = 10
# A bills snapshot (format 1), which a game's adapter hands over:
#   {"format": 1,
#    "works": [{"id": "Frame", "name": "a great hull", "stages": [{"name": "laying down", "days": 10.0, "needs": {"Section": 2}}]}],
#    "goods": {"Section": {"name": "hull section", "bench": "HullShop", "benchName": "hull shop", "days": 3.0, "makes": 1,
#                          "needs": {"Steel": 250}}, "Steel": {"name": "steel"}},
#    "notes": ["..."]}
# "days" is the work of one person, in days: at the site for a stage, at the bench for one batch of a good. A good with no "days" is raw:
# bought, mined, or made by the game's own recipes, which are not read.


class BillsError(ValueError):
    """What is wrong with the works file or the snapshot, in words."""


def load_config(root, path=None):
    """config/works.json, checked for what every part of the kit that reads it needs."""
    path = Path(path) if path else Path(root) / CONFIG
    try:
        table = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BillsError(f"there is no {path.name} at {path.parent.name}: this repository names no works built in stages "
                         "(docs/works.md says its shape)") from None
    except (OSError, ValueError) as problem:
        raise BillsError(f"{path.name} cannot be read: {problem}") from None
    if not isinstance(table, dict) or table.get("schemaVersion") != SCHEMA:
        raise BillsError(f"{path.name} must hold schemaVersion {SCHEMA}")
    if not table.get("game") or not isinstance(table.get("works"), list):
        raise BillsError(f"{path.name} must name its game and list its works")
    return table


def adapter(game):
    """The game's own reader (`games/<game>/bill_tree.py`, its `read(root, config)`), or None when the kit has none."""
    try:
        return import_module(f".games.{game}.bill_tree", __package__)
    except ImportError:
        return None


def read_snapshot(value):
    if not isinstance(value, dict) or value.get("format") != FORMAT:
        raise BillsError(f"a bills snapshot must be an object of format {FORMAT}")
    goods = {str(k): dict(v) for k, v in (value.get("goods") or {}).items()}
    for key, good in goods.items():
        good.setdefault("name", key)
        if good.get("days") is not None and not (isinstance(good.get("makes", 1), int) and good.get("makes", 1) > 0):
            raise BillsError(f"the good {key} must make a whole number a batch")
    works = []
    for number, work in enumerate(value.get("works") or []):
        stages = [{"name": str(s.get("name") or f"stage {i + 1}"), "days": float(s.get("days") or 0.0),
                   "needs": {str(k): int(n) for k, n in (s.get("needs") or {}).items()}} for i, s in enumerate(work.get("stages") or [])]
        if not stages:
            raise BillsError(f"work {number + 1} has no stages")
        works.append({"id": str(work.get("id") or number + 1), "name": str(work.get("name") or work.get("id")), "stages": stages})
    return {"format": FORMAT, "works": works, "goods": goods, "notes": [str(n) for n in value.get("notes") or []]}


def _made(goods, key):
    return goods.get(key, {}).get("days") is not None


def _order(goods, wanted):
    """Every good a set of goods is made from, each after all it goes into, and those left raw because they need themselves."""
    order, state, loops = [], {}, set()

    def visit(key):
        if state.get(key) == "done" or not _made(goods, key):
            return
        if state.get(key) == "open":
            loops.add(key)
            return
        state[key] = "open"
        for part in goods[key].get("needs") or {}:
            visit(part)
        state[key] = "done"
        order.append(key)
    for key in wanted:
        visit(key)
    return [k for k in reversed(order) if k not in loops], loops


def open_up(goods, needs):
    """What a set of goods comes to: {"made": {good: count}, "batches": {good: n}, "raw": {good: count}, "days": {bench: days},
    "loops": [...]}. Batches are whole ones, over the whole set: seven of a good made three at a time take three batches."""
    order, loops = _order(goods, needs)
    demand, made, batches, days = Counter(needs), {}, {}, Counter()
    for key in order:
        count = demand.pop(key, 0)
        if not count:
            continue
        good = goods[key]
        n = math.ceil(count / good.get("makes", 1))
        made[key], batches[key] = count, n
        days[good.get("bench") or ""] += n * float(good["days"])
        for part, each in (good.get("needs") or {}).items():
            demand[part] += each * n
    return {"made": made, "batches": batches, "raw": dict(demand), "days": dict(days), "loops": sorted(loops)}


def total(work):
    needs = Counter()
    for stage in work["stages"]:
        needs.update(stage["needs"])
    return dict(needs)


def _name(goods, key):
    return goods.get(key, {}).get("name", key)


def _bench(goods, key):
    return next((g.get("benchName") or key for g in goods.values() if g.get("bench") == key), key) or "no bench named"


def _tree(goods, needs, depth=1, seen=()):
    lines = []
    for key, count in needs.items():
        good = goods.get(key, {})
        at = ""
        opened = _made(goods, key) and key not in seen
        n = math.ceil(count / good.get("makes", 1)) if opened else 0
        if opened:
            at = f"  ({_bench(goods, good.get('bench') or '')}, {n * float(good['days']):.1f} days)"
        lines.append("  " * depth + f"{count:,} {_name(goods, key)}{at}")
        if opened:
            lines += _tree(goods, {part: each * n for part, each in (good.get("needs") or {}).items()}, depth + 1, (*seen, key))
    return lines


def figures(snapshot, work, people=PEOPLE):
    """A work's sums for a program: site and bench days, each bench's, made and raw goods."""
    goods = snapshot["goods"]
    whole = open_up(goods, total(work))
    site, bench = sum(s["days"] for s in work["stages"]), sum(whole["days"].values())
    slowest = max(whole["days"].items(), key=lambda pair: (pair[1], pair[0]), default=(None, 0.0))
    return {"id": work["id"], "name": work["name"], "siteDays": round(site, 2), "benchDays": round(bench, 2), "allDays": round(site + bench, 2),
            "people": people, "daysWithPeople": round((site + bench) / people, 1) if people else None,
            "slowestBench": None if slowest[0] is None else {"bench": _bench(goods, slowest[0]), "days": round(slowest[1], 2)},
            "benches": {_bench(goods, k): round(v, 2) for k, v in sorted(whole["days"].items(), key=lambda pair: -pair[1])},
            "made": whole["made"], "batches": whole["batches"], "raw": whole["raw"], "loops": whole["loops"]}


LIMITS = ("Every figure is a sum of the repository's own data, at a work speed of 100%, with whole batches and nothing wasted; nothing was "
          "measured in a game. A raw good is one the repository's data does not say how to make.")


def report_list(snapshot, people=PEOPLE):
    snapshot = read_snapshot(snapshot)
    found = [figures(snapshot, work, people) for work in snapshot["works"]]
    rep = Report(f"Works built in stages: {len(found)}")
    rep.lines.append(LIMITS)
    rows = [[f["name"], len(w["stages"]), f"{f['siteDays']:.0f}", f"{f['benchDays']:.0f}", f"{f['allDays']:.0f}", f"{f['daysWithPeople']:.0f}",
             f"{f['slowestBench']['bench']}, {f['slowestBench']['days']:.0f}" if f["slowestBench"] else ""] for w, f in zip(snapshot["works"], found)]
    rep.section("Works", Table(["Work", "Stages", "Days at the site", "Days at benches", "In all", f"With {people} people", "Slowest bench"], rows)
                if rows else Bullets(["The works file names none that its data holds."]))
    _notes(rep, snapshot)
    rep.extra_data = {"works": found}
    return rep


def _notes(rep, snapshot):
    if snapshot["notes"]:
        rep.section("Worth knowing", Bullets(snapshot["notes"]))


def report_tree(snapshot, name=None, people=PEOPLE, top=40):
    snapshot = read_snapshot(snapshot)
    goods, works = snapshot["goods"], snapshot["works"]
    if name:
        wanted = (name if "*" in name or "?" in name else f"*{name}*").lower()
        works = [w for w in works if fnmatchcase(w["name"].lower(), wanted) or fnmatchcase(w["id"].lower(), wanted)]
    if not works:
        raise BillsError(f"no work matches {name!r}: {', '.join(w['name'] for w in snapshot['works']) or 'the works file names none'}")
    if len(works) > 1:
        raise BillsError(f"name one work with --work: {', '.join(w['name'] for w in works)}")
    work, sums = works[0], figures(snapshot, works[0], people)
    rep = Report(f"What {work['name']} takes")
    rep.lines.append(LIMITS)
    rep.facts.append(Fact("Work", f"{sums['allDays']:.0f} person-days: {sums['siteDays']:.0f} at the site, {sums['benchDays']:.0f} at the benches"))
    rep.facts.append(Fact(f"With {people} people", f"{sums['daysWithPeople']:.0f} days, if everybody can always work"))
    if sums["slowestBench"]:
        rep.blocks.append(Findings([Finding(f"The slowest bench is the {sums['slowestBench']['bench']}: {sums['slowestBench']['days']:.0f} "
                                            "person-days of its work", role="risk", value=sums["slowestBench"]["days"], unit="days")]))
    rows = []
    for number, stage in enumerate(work["stages"], 1):
        rows.append([number, stage["name"], f"{stage['days']:.0f}", f"{sum(open_up(goods, stage['needs'])['days'].values()):.0f}",
                     ", ".join(f"{count:,} {_name(goods, key)}" for key, count in stage["needs"].items())])
    rep.section("Stages", Table(["Stage", "What", "Days at the site", "Days at benches", "Goods it waits for"], rows, widths={4: 400}))
    rep.section("At the benches", Table(["Bench", "Person-days", "Share"], [[bench, f"{days:.1f}", f"{days / sums['benchDays']:.0%}"]
                                                                          for bench, days in sums["benches"].items()])
                if sums["benchDays"] else Bullets(["Nothing in it is made at a bench this data names."]))
    made = sorted(sums["made"], key=lambda k: -sums["batches"][k] * float(goods[k]["days"]))
    if made:
        rep.section("Goods made for it", Table(["Good", "How many", "Bench", "Days for a batch", "Days in all"],
                                               [[_name(goods, k), f"{sums['made'][k]:,}", _bench(goods, goods[k].get("bench") or ""),
                                                 f"{float(goods[k]['days']):.2f}", f"{sums['batches'][k] * float(goods[k]['days']):.1f}"]
                                                for k in made[:top]], total=len(made)))
    raw = sorted(sums["raw"].items(), key=lambda pair: (-pair[1], pair[0]))
    rep.section("Raw goods", Table(["Good", "How many"], [[_name(goods, k), f"{n:,}"] for k, n in raw[:top]], total=len(raw)))
    lines = []
    for number, stage in enumerate(work["stages"], 1):
        lines += [f"{number}. {stage['name']}  (at the site, {stage['days']:.1f} days)", *_tree(goods, stage["needs"])]
    rep.section("The tree", Code(lines))
    if sums["loops"]:
        rep.section("Left unopened", Bullets([f"{_name(goods, k)}: its own bill needs it again, so it is counted as raw" for k in sums["loops"]]))
    _notes(rep, snapshot)
    rep.extra_data = {"work": sums, "stages": work["stages"], "goods": {k: goods.get(k, {"name": k}) for k in {*sums["made"], *sums["raw"]}}}
    return rep


def _parser():
    p = argparse.ArgumentParser(prog="bills", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", required=True)
    for name, helptext in (("list", "each work built in stages: its work at the site and at the benches, and its slowest bench"),
                           ("tree", "one work opened up: its stages, benches, made goods, raw goods and the tree itself")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("--root", help="the repository (default: the current folder)")
        s.add_argument("--works", dest="works_file", help="the works file (default: config/works.json in the repository)")
        if name == "tree":
            s.add_argument("--work", help="which work, by part of its name or its ID; * and ? are wildcards (not needed when there is one)")
            s.add_argument("--top", type=int, default=40, help="rows shown in the lists of goods (default 40)")
        s.add_argument("--people", type=int, default=PEOPLE, help=f"how many people share the work, for the calendar days (default {PEOPLE})")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"list": {"question": "How much work is each great work of my mods, and which bench holds it up?"},
                        "tree": {"question": "What does one great work really cost, down to raw goods and bench work?"}}}


def main(argv=None, environ=None, out=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    root = Path(args.root or ".").resolve()
    try:
        config = load_config(root, args.works_file)
        module = adapter(config["game"])
        if module is None:
            raise BillsError(f"the kit has no bills adapter for the game {config['game']!r} "
                             f"(games/{config['game']}/bill_tree.py: what it hands over is in docs/works.md)")
        snapshot = module.read(root, config)
        people = max(1, args.people)
        report = report_list(snapshot, people) if args.report == "list" else report_tree(snapshot, args.work, people, max(1, args.top))
    except BillsError as fault:
        print(f"bills: {fault}", file=sys.stderr)
        return EXIT_USAGE
    out.write((envelope_text("bills", report, redact, report.extra_data) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
