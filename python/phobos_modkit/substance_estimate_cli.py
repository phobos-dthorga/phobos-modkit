"""substance-estimate: where each figure of a repository's substances came from, and figures for a molecule nobody has measured.

    substance-estimate check --root REPO       fails on a figure with no word for where it came from, or an estimate that cannot be worked out again
    substance-estimate list --root REPO        every substance, and for each figure: measured, estimated or authored
    substance-estimate estimate --smiles CCO   a molecule's figures by Joback's and Benson's methods, beside any published value

Every figure of a substance is measured (and cites it), estimated (by a named method and library) or authored (ours). The table is
the repository's config/substances.json (docs/substance-estimate.md); its "game" names the adapter that finds the substances.
A method answers only when its groups account for every atom of the molecule. The chemistry libraries (RDKit, thermo, chemicals,
pgradd) are not part of the kit: without them check still holds the three words, and says what it could not work out again.
It only reads.
"""
from __future__ import annotations

import argparse
from importlib import import_module
from pathlib import Path
import sys

from . import substances
from .manifest import READS
from .report import Bullets, Code, Report, Table, envelope_text, home_redactor, keep, render_markdown
from .substances import NotCovered, Source, SubstanceError

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2


def _parser():
    p = argparse.ArgumentParser(prog="substance-estimate", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", required=True)
    for name, helptext in (("check", "every substance against the three words, and every estimate worked out again, for a gate"),
                           ("list", "every substance and where each of its figures came from")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("--root", help="the repository (default: the current folder)")
        s.add_argument("--config", help="the table (default: config/substances.json in the repository)")
        s.add_argument("--no-libraries", action="store_true", help="work nothing out again, as where the chemistry libraries are not installed")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    s = sub.add_parser("estimate", help="a molecule's figures by each method, beside any published value")
    s.add_argument("--smiles", required=True, help="the molecule's structure, as SMILES")
    s.add_argument("--formula", help="the formula you declare for it; the structure must match it")
    s.add_argument("--phase", choices=substances.PHASES, default="gas", help="the state the figures are for (default: %(default)s)")
    s.add_argument("--relative", action="append", default=[], metavar="SMILES",
                   help="a measured molecule like it, to show how far each method misses there; repeatable")
    s.add_argument("--game", help="write the figures as this game's adapter does (rimworld), to paste")
    s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def adapter(game):
    """The game's substances module, or None when the kit has none for it (a game's tools may be installed apart)."""
    try:
        return import_module(f".games.{game}.substances", __package__)
    except ImportError:
        return None


def load_tools(none=False):
    if none:
        return substances.Tools(missing=["the chemistry libraries were left out (--no-libraries)"])
    from . import substance_methods
    return substance_methods.load()


def _said(source: Source | None, overall: str) -> str:
    if source is None:
        return "one line for all" if overall else "-"
    return source.kind + (f" ({source.method}, {source.library})" if source.kind == "estimated" else "")


def build_check(root: Path, reading, table, tools, everything=False):
    judged = substances.judge(reading, table, tools)
    problems = judged.problems
    name = root.resolve().name
    invented = sum(1 for r in judged.rows if r.entry.invented)
    report = Report(f"Substances: {len(problems):,} problems in {name}" if problems
                    else f"Substances: every figure of {name} says where it came from")
    report.lines.append(f"{len(judged.rows):,} substances, {invented:,} invented; figures: {judged.count('measured'):,} measured, "
                        f"{judged.count('estimated'):,} estimated, {judged.count('authored'):,} authored.")
    if table.get("description"):
        report.lines.append(table["description"])
    report.lines.extend(judged.notes)
    allowed = substances.tolerance(table)
    report.lines.append(f"An estimate worked out again may differ by {allowed['formationKj']:g} kJ/mol, {allowed['entropy']:g} J/(mol K) "
                        f"and {allowed['heat']:.2%} of a heat capacity.")
    if tools.versions:
        report.lines.append("Libraries here: " + ", ".join(f"{k} {v}" for k, v in sorted(tools.versions.items())) + ".")
    if tools.missing:
        report.section("Not worked out again", Bullets(tools.missing))
    if problems:
        report.section("Problems", Table(["Substance", "File", "Problem"], [[e.name, e.file, p] for e, p in problems]))
    notes = [[r.entry.name, n] for r in judged.rows for n in r.notes]
    if notes:
        report.section("Notes", Table(["Substance", "Note"], notes))
    if everything:
        figures = sorted({f for r in judged.rows for f in list(r.entry.figures) + list(r.entry.sources)},
                         key=lambda f: (["formation", "entropy", "heat", "density"].index(f) if f in ("formation", "entropy", "heat", "density") else 9, f))
        report.section("Every substance", Table(
            ["Substance", "Formula", "State", "Invented"] + figures,
            [[r.entry.name, r.entry.formula, r.entry.phase, "yes" if r.entry.invented else ""] +
             [_said(r.entry.sources.get(f), r.entry.overall) if f in r.entry.figures else "" for f in figures] for r in judged.rows]))
    data = {"repository": name, "libraries": tools.versions, "missing": tools.missing, "tolerance": allowed,
            "substances": [{"name": r.entry.name, "file": r.entry.file, "formula": r.entry.formula, "phase": r.entry.phase,
                            "invented": r.entry.invented, "structure": r.entry.structure,
                            "sources": {f: vars(s) for f, s in r.entry.sources.items()}, "overall": r.entry.overall,
                            "problems": r.problems, "notes": r.notes} for r in judged.rows],
            "waiting": len(problems)}
    return report, data, bool(problems)


def _figures(e):
    return [f"{e.formation_kj:.2f}", "-" if e.entropy is None else f"{e.entropy:.2f}",
            "-" if e.heat is None else f"{substances.heat_capacity(e.heat, substances.STANDARD_KELVIN):.2f}"]


def build_estimate(args, tools):
    if tools.read is None:
        raise SubstanceError("no molecule can be read here: " + "; ".join(tools.missing))
    molecule = tools.read(args.smiles)
    ours = substances.parse_formula(args.formula) if args.formula else molecule.atoms
    report = Report(f"An estimate for {substances.hill(ours)}, as a {args.phase}")
    mass = substances.weight(ours)
    report.lines.append(f"Structure {args.smiles}: {substances.hill(molecule.atoms)}, {molecule.heavy} atoms that are not hydrogen"
                        + (f"; {mass:.2f} g/mol by IUPAC's abridged weights." if mass else "."))
    if molecule.atoms != ours:
        raise SubstanceError(f"the structure is {substances.hill(molecule.atoms)}, and the formula given says {substances.hill(ours)}")
    report.lines.append("Libraries here: " + ", ".join(f"{k} {v}" for k, v in sorted(tools.versions.items())) + ".")
    data = {"smiles": args.smiles, "formula": substances.hill(ours), "phase": args.phase, "libraries": tools.versions,
            "missing": tools.missing, "measured": [], "methods": {}, "refused": {}, "relatives": []}
    if tools.missing:
        report.section("Not here", Bullets(tools.missing))
    # Published values first: a measurement beats any estimate.
    if tools.measured is not None:
        found, library_formula, library_weight = tools.measured(molecule)
        if library_formula:
            theirs = substances.parse_formula(library_formula)
            if theirs != ours:
                report.lines.append(f"**The library's formula for it is {library_formula}, which is not ours**"
                                    + (f" (its weight {library_weight:.2f})" if library_weight else "")
                                    + ": its values for this compound are not to be trusted without a check.")
        if found:
            report.section("Published values the library holds: use one of these before any estimate", Table(
                ["Figure", "State", "Value", "From", "Caution"],
                [[m.figure, m.phase, f"{m.value:.2f}", m.source, m.caution] for m in found]))
            data["measured"] = [vars(m) for m in found]
        else:
            report.lines.append("The library holds no published value for this molecule.")
    # Each method, coverage first.
    made, rows, refused = {}, [], []
    for key, method in sorted(tools.methods.items()):
        try:
            gas = method.estimate(args.smiles)
        except NotCovered as why:
            refused.append(f"**{method.name}** ({method.library}) gives no figure: {why}")
            data["refused"][method.name] = str(why)
            continue
        made[key] = gas
    boiling = next((e for e in made.values() if e.vaporisation_kj is not None), None)
    shown = {}
    for key, gas in made.items():
        there, why = substances.condensed(gas, args.phase, boiling)
        if there is None:
            refused.append(f"**{gas.method}** gives the gas only: {why}")
            there = gas
        shown[key] = there
        rows.append([there.method, there.library] + _figures(there) + [", ".join(f"{n} x {g}" for g, n in there.groups.items())])
        data["methods"][there.method] = {"library": there.library, "formationKj": there.formation_kj, "entropy": there.entropy,
                                         "heat": there.heat, "groups": there.groups, "citation": there.citation,
                                         "notes": there.notes, "boilingK": gas.boiling_k, "meltingK": gas.melting_k}
    if rows:
        report.section("What each method gives", Table(
            ["Method", "Library", "Formation, kJ/mol", "Entropy, J/(mol K)", "Heat capacity at 25 °C, J/(mol K)", "Groups"], rows))
        notes = [f"{e.method}: {n}" for e in shown.values() for n in e.notes]
        if notes:
            report.section("How", Bullets(notes))
    if refused:
        report.section("Refused", Bullets(refused))
    if len(shown) > 1:
        values = [e.formation_kj for e in shown.values()]
        report.lines.append(f"The methods differ by {max(values) - min(values):.1f} kJ/mol in the heat of formation. "
                            "Where two methods disagree widely, neither is to be trusted alone.")
    if not shown:
        report.lines.append("**No method here can answer for this molecule.** Its figures are measured or authored, never estimated.")
    # How far each method misses where the answer is known.
    if args.relative:
        misses = []
        for smiles in args.relative:
            relative = tools.read(smiles)
            known = [m for m in (tools.measured(relative)[0] if tools.measured else [])
                     if m.figure == "formation" and m.phase == "gas" and not m.caution]
            if not known:
                misses.append([smiles, substances.hill(relative.atoms), "no published gas value without a caution", "", ""])
                continue
            for key, method in sorted(tools.methods.items()):
                try:
                    estimate = method.estimate(smiles)
                except NotCovered:
                    misses.append([smiles, substances.hill(relative.atoms), f"{known[0].value:.1f} ({known[0].source})", method.name, "refused"])
                    continue
                miss = estimate.formation_kj - known[0].value
                misses.append([smiles, substances.hill(relative.atoms), f"{known[0].value:.1f} ({known[0].source})", method.name, f"{miss:+.1f}"])
                data["relatives"].append({"smiles": smiles, "measured": known[0].value, "from": known[0].source,
                                          "method": method.name, "miss": miss})
        report.section("How far each method misses on measured relatives (heat of formation of the gas, kJ/mol)",
                       Table(["Relative", "Formula", "Published", "Method", "Miss"], misses))
    else:
        report.lines.append("Name measured molecules like this one with --relative to see how far each method misses there.")
    # Ready to paste, for a game.
    if args.game and shown:
        module = adapter(args.game)
        if module is None:
            raise SubstanceError(f"the kit has no substances adapter for the game {args.game!r}")
        for estimate in shown.values():
            figures = {"formation": (estimate.formation_kj, Source("estimated", estimate.citation, estimate.method, estimate.library))}
            if estimate.entropy is not None:
                figures["entropy"] = (estimate.entropy, Source("estimated", estimate.citation, estimate.method, estimate.library))
            if estimate.heat is not None:
                figures["heat"] = (estimate.heat, Source("estimated", estimate.citation, estimate.method, estimate.library))
            report.section(f"By {estimate.method}, to paste", Code(module.paste(args.phase, figures).split("\n"), "xml"))
        report.lines.append("A figure no method gave (a liquid's or a solid's heat capacity, a density) is measured or authored, and says so.")
    return report, data


def main(argv=None, out=None, tools=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    failed = False
    try:
        if args.report == "estimate":
            report, data = build_estimate(args, tools or load_tools())
        else:
            root = Path(args.root or ".").resolve()
            table = substances.load_table(root, Path(args.config) if args.config else None)
            module = adapter(table["game"])
            if module is None:
                raise SubstanceError(f"the kit has no substances adapter for the game {table['game']!r} "
                                     "(name one under \"game\"; its game tools may not be installed)")
            reading = module.read(root, table)
            report, data, failed = build_check(root, reading, table, tools or load_tools(args.no_libraries),
                                               everything=args.report == "list")
    except SubstanceError as fault:
        report = Report("Substances: this cannot be done")
        report.lines.append(str(fault))
        data, failed = {"error": str(fault)}, True
    out.write((envelope_text("substance-estimate", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_FAILED if failed else EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"check": {"note": "fails on a figure with no word for where it came from, or an estimate that cannot be worked out again",
                                  "waits": "waiting"},
                        "list": {"question": "Which of my mod's substances are invented, and where did each figure come from?",
                                 "waits": "waiting"},
                        "estimate": {"question": "What would the heat of formation, entropy and heat capacity of this molecule be, and can any method answer for it?"}}}
