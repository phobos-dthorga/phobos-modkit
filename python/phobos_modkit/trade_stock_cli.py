"""trade-stock: which of a repository's goods a trader can sell, against the repository's table of who should.

    trade-stock check --root REPO    fails on a good with no row, a promise the game's traders cannot keep, or a row for nothing
    trade-stock list --root REPO     every good: who the table says sells it, who can stock it, and what waits for a decision

The table is the repository's own config/trade-stock.json (docs/trade-stock.md): for each good, the trader kinds that sell it, or why
nobody does, or that it is not decided yet. Its "game" names the adapter that finds the goods and reads the traders; without the game
installed only the rows are checked. "traderMods" names another author's mod whose traders are read too, where it is installed. It only reads.
"""
from __future__ import annotations

import argparse
from importlib import import_module
import os
from pathlib import Path
import sys

from . import trade_stock
from .manifest import READS
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
SAYS = {"sellers": "sold", "nobody": "nobody", "undecided": "not decided", "missing": "no row"}


def _parser():
    p = argparse.ArgumentParser(prog="trade-stock", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", required=True)
    for name, helptext in (("check", "every good against the table, for a gate"),
                           ("list", "every good, who sells it, who can, and what waits for a decision")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("--root", help="the repository (default: the current folder)")
        s.add_argument("--config", help="the table (default: config/trade-stock.json in the repository)")
        s.add_argument("--game", help="the game's folder (else its environment variable, the settings file, Steam's default)")
        s.add_argument("--mods-folder", help="where the game's downloaded mods lie, for the mods the table's traderMods names (else found as the game's folder is)")
        s.add_argument("--settings", help="a JSON settings file with the game's path")
        s.add_argument("--no-game", action="store_true", help="read only the repository, as where the game is not installed")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def adapter(game):
    """The game's trade-stock module, or None when the kit has none for it (a game's tools may be installed apart)."""
    try:
        return import_module(f".games.{game}.trade_stock", __package__)
    except ImportError:
        return None


def _row(r):
    e = r.entry
    said = ", ".join(e["sellers"]) if r.form == "sellers" else e.get("nobody", "")
    return [r.good.mod, r.good.name, r.good.label, r.good.kind, r.good.tech or "-", ", ".join(r.good.groups) or "-",
            ", ".join(r.good.tags) or "-", SAYS[r.form], said, ", ".join(r.good.reached_by) or "-",
            "; ".join(r.problems) or e.get("note", "")]


def build(root: Path, reading, table, everything=False):
    judged = trade_stock.judge(reading, table)
    problems = judged.problems
    name = root.resolve().name
    report = Report(f"Trade stock: {len(problems):,} problems in {name}" if problems
                    else f"Trade stock: every good of {name} says who sells it")
    report.lines.append(f"{len(reading.goods):,} goods; {judged.count('sellers'):,} sold, {judged.count('nobody'):,} sold by nobody, "
                        f"{judged.count('undecided'):,} not decided yet; {reading.traders:,} trader kinds read.")
    if table.get("description"):
        report.lines.append(table["description"])
    report.lines.extend(reading.notes)
    columns = ["Mod", "Good", "Label", "Kind", "Tech", "Groups", "Tags", "Table", "Says", "Can stock it", "Problem or note"]
    bad = [r for r in judged.rows if r.problems]
    if bad:
        report.section("Problems", Table(columns, [_row(r) for r in bad]))
    if judged.gone:
        report.section("In the table, found nowhere", Bullets([f"{g} (take it out of the table)" for g in judged.gone]))
    if judged.faults:
        report.section("Another mod's traders", Bullets(judged.faults))
    if everything:
        report.section("Every good", Table(columns, [_row(r) for r in judged.rows]))
    report.lines.append("Can stock it: the trader kinds whose stock lists can hold it, the game's own and ours; a visit draws its "
                        "stock at random from those.")
    data = {"repository": name, "gameRead": reading.game_read, "traders": reading.traders,
            "goods": [{"mod": r.good.mod, "name": r.good.name, "label": r.good.label, "kind": r.good.kind, "file": r.good.file,
                       "tech": r.good.tech, "groups": r.good.groups, "tags": r.good.tags,
                       "table": r.form, "entry": r.entry, "reachedBy": r.good.reached_by, "tradeable": r.good.tradeable,
                       "problems": r.problems} for r in judged.rows],
            "gone": judged.gone, "faults": judged.faults, "waiting": judged.count("undecided") + len(problems)}
    return report, data, bool(problems)


def main(argv=None, environ=None, settings_file=None, out=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    root = Path(args.root or ".").resolve()
    try:
        table = trade_stock.load_table(root, Path(args.config) if args.config else None)
        module = adapter(table.get("game") or "")
        if module is None:
            raise trade_stock.TradeStockError(f"the kit has no trade-stock adapter for the game {table.get('game')!r} "
                                              "(name one under \"game\"; its game tools may not be installed)")
        game = None if args.no_game else module.game_folder(args.game, environ, args.settings or settings_file)
        downloaded = None if game is None or not hasattr(module, "mods_folder") else \
            module.mods_folder(game, args.mods_folder, environ, args.settings or settings_file)
        reading = module.read(root, table, game, downloaded)
        report, data, failed = build(root, reading, table, everything=args.report == "list")
    except trade_stock.TradeStockError as fault:
        report = Report("Trade stock: the table cannot be used")
        report.lines.append(str(fault))
        data, failed = {"error": str(fault)}, True
    out.write((envelope_text("trade-stock", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_FAILED if failed else EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"check": {"note": "fails on a good with no row, a seller that cannot stock it, or a row for nothing",
                                  "waits": "waiting"},
                        "list": {"question": "Which of my mods' items can a trader sell, and who does my table say should?",
                                 "waits": "waiting"}}}
