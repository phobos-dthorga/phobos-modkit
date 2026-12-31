"""guide: a repository's player guide as its in-game guide reads it (1.265.0; docs/guide.md).

    guide list --root REPO           every page the game gets: its mod, sections, what it covers, pictures
    guide show PAGE --root REPO      one page as the game gets it, section by section
    guide check --root REPO          what stops the guide being read or shipped, for the repository's gate
    guide coverage --root REPO       the machines, items, research and windows of ours no page covers; fails while there is one
    guide stale --root REPO          the pages with changes to what they tell about since they last changed

A repository opts in with config/guide.json. Its pages ship with the mod their index row names, made into the game's own files
at every install and upload, never committed. It only reads.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

from .changes import ChangesError
from .guide import coverage as guide_coverage
from .guide import pages as guide_pages
from .manifest import READS
from .products import ProductsError
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2


def _parser():
    p = argparse.ArgumentParser(prog="guide", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", required=True)
    for name, helptext in (("list", "every page the game gets, with its mod, sections, covers and pictures"),
                           ("show", "one page as the game gets it"),
                           ("check", "what stops the guide being read or shipped"),
                           ("coverage", "the things a player meets that no page covers"),
                           ("stale", "the pages older than what they tell about")):
        s = sub.add_parser(name, help=helptext)
        if name == "show":
            s.add_argument("page", help="the page, by its file's name without .md")
        s.add_argument("--root", default=".", help="the repository (default: the current folder)")
        if name in ("coverage", "stale"):
            s.add_argument("--game", help="the game's folder (else its environment variable, the settings file, its usual place)")
            s.add_argument("--settings", help="a JSON settings file with the game's path")
            s.add_argument("--no-game", action="store_true", help="read only the repository, as where the game is not installed")
        if name == "stale":
            s.add_argument("--commits", type=int, default=3, metavar="N", help="how many commits to name for a page (default 3)")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def _plain(text):
    return (text or "").replace(guide_pages.BOLD_OPEN, "**").replace(guide_pages.BOLD_CLOSE, "**")


def _things(root, config, args, environ):
    """Everything of the repository's a player meets, its windows among them, as the game's adapter reads it."""
    asked = guide_coverage.options(config.raw)
    module = guide_coverage.adapter(asked["game"])
    if module is None:
        raise guide_pages.GuideError(f"the kit has no list of things to read for the game {asked['game']!r}: "
                                     f"{guide_pages.CONFIG} names it under coverage, and its game tools may not be installed")
    game = None if args.no_game else module.game_folder(args.game, environ, args.settings)
    reading = module.read(root, asked, game)
    reading.things += guide_coverage.windows(root, asked.get("windows"))
    return asked, reading


def _coverage(root, config, args, environ):
    asked, reading = _things(root, config, args, environ)
    found = guide_pages.read(root, config)
    result = guide_coverage.judge(found, reading.things, asked.get("leaveOut") or {}, reading.known, reading.partial)
    failed = bool(result.missing or result.faults)
    report = Report(f"In-game guide of {root.name}: " + (f"{len(result.missing):,} things no page covers" if result.missing
                                                         else "every thing a player meets has its page"))
    report.lines.append(f"{result.covered:,} covered, {result.left_out:,} left out on purpose, of {len(reading.things):,} things.")
    report.lines.extend(reading.notes)
    if result.missing:
        report.section("No page covers", Table(["Mod", "Kind", "Name", "Label", "File"],
                                               [[t.mod, t.kind, t.name, t.label, t.file] for t in result.missing]))
        report.lines.append("Name each in a page's covers line, at the section that tells about it, or put it under coverage.leaveOut "
                            f"in {guide_pages.CONFIG} with why it needs no page.")
    if result.faults:
        report.section("Left out by mistake", Bullets(result.faults))
    if result.unknown:
        report.section("Covers lines that name nothing of ours (another author's thing, or one renamed)",
                       Bullets([f"{page}: {name}" for page, name in result.unknown]))
    data = {"repository": root.name, "covered": result.covered, "leftOut": result.left_out, "faults": result.faults,
            "missing": [{"mod": t.mod, "kind": t.kind, "name": t.name, "label": t.label, "file": t.file} for t in result.missing],
            "unknown": [{"page": page, "name": name} for page, name in result.unknown]}
    return report, data, failed


def _stale(root, config, args, environ):
    _, reading = _things(root, config, args, environ)
    found = guide_pages.read(root, config)
    faults = guide_coverage.check_config(config.raw, found, root)
    if faults:
        raise guide_pages.GuideError("; ".join(faults))
    wanted = guide_coverage.sources(found, reading.things, config.raw.get("code") or {})
    late = guide_coverage.stale(found, wanted, guide_coverage.history(root), config.raw.get("readAgain") or {})
    report = Report(f"In-game guide of {root.name}: " + (f"{len(late):,} of {len(found):,} pages are older than what they tell about"
                                                         if late else "no page is older than what it tells about"))
    if late:
        report.section("To read again, most changes first", Table(
            ["Page", "Changed or read on", "Commits since", "The newest of them", "Files"],
            [[s.page, s.since or "-", len(s.commits), "; ".join(f"{c.day} {c.subject}" for c in s.commits[:max(args.commits, 1)]),
              len(s.files)] for s in late]))
        report.lines.append("A change may need no new words. For a page that still holds, write the day under readAgain in "
                            f"{guide_pages.CONFIG}, and this starts from there.")
    nothing = [p.name for p in found if not wanted[p.name]]
    if nothing:
        report.lines.append("These tell about no file it knows, so they are never listed: name their code under code in "
                            f"{guide_pages.CONFIG}: " + ", ".join(nothing))
    data = {"repository": root.name, "waiting": len(late), "unwatched": nothing,
            "pages": [{"page": s.page, "since": s.since, "files": s.files,
                       "commits": [{"hash": c.hash, "day": c.day, "subject": c.subject} for c in s.commits]} for s in late]}
    return report, data, False


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    root = Path(args.root).resolve()
    failed = False
    try:
        config = guide_pages.load_config(root)
        if config is None:
            report = Report(f"{root.name} has no in-game guide: it has no {guide_pages.CONFIG}")
            data = {"repository": root.name, "pages": []}
        elif args.report in ("coverage", "stale"):
            report, data, failed = (_coverage if args.report == "coverage" else _stale)(root, config, args, environ)
        elif args.report == "check":
            faults = guide_pages.problems(root, config)
            failed = bool(faults)
            report = Report(f"In-game guide of {root.name}: " + ("reads cleanly" if not faults else f"{len(faults):,} to put right"))
            if faults:
                report.section("To put right", Bullets(faults))
            data = {"repository": root.name, "problems": faults}
        else:
            found = guide_pages.read(root, config)
            if args.report == "list":
                report = Report(f"In-game guide of {root.name}: {len(found):,} pages, {sum(len(p.covers) for p in found):,} covers lines")
                report.section("Pages", Table(
                    ["Page", "Ships with", "Sections", "Covers", "Pictures"],
                    [[p.name, p.owner_name, len([s for s in p.sections if s.heading]),
                      "; ".join(f"{', '.join(c.names)} at #{c.section or 'top'}" for c in p.covers) or "-",
                      len({*p.pictures(), *p.row_pictures()})]
                     for p in found]))
                left = [p.name for p in found if not p.covers]
                if left:
                    report.lines.append(f"{len(left):,} pages cover nothing yet, so nothing in the game opens them by itself: "
                                     + ", ".join(left))
                if config.exclude:
                    report.lines.append("Left on the web: " + ", ".join(config.exclude))
                data = {"repository": root.name, "pages": [p.as_data() for p in found], "excluded": list(config.exclude)}
            else:
                page = next((p for p in found if p.name == args.page), None)
                if page is None:
                    print(f"No page {args.page} in the in-game guide", file=sys.stderr)
                    return EXIT_USAGE
                report = Report(f"{page.title} ({page.name}, ships with {page.owner_name}, revision {page.revision})")
                if page.lead:
                    report.lines.append(_plain(page.lead))
                if page.covers:
                    report.section("Covers", Bullets([f"{', '.join(c.names)}: opens at #{c.section or 'top'}" for c in page.covers]))
                report.section("Sections", Table(["Heading", "Anchor", "Blocks", "Links"],
                                                 [[_plain(s.heading) or "(top)", s.anchor or "-",
                                                   ", ".join(b.kind for b in s.blocks) or "-",
                                                   sum(len(b.links) for b in s.blocks)] for s in page.sections]))
                data = {"repository": root.name, "page": page.as_data()}
    except (guide_pages.GuideError, ProductsError, ChangesError) as error:
        print(redact(str(error)), file=sys.stderr)
        return EXIT_FAILED if args.report in ("check", "coverage") else EXIT_USAGE
    out.write((envelope_text("guide", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_FAILED if failed else EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"list": {"question": "Which pages of my player guide does the game get, and what opens each?"},
                        "show": {"question": "How does the game get one page of my guide?"},
                        "check": {"note": "fails when the guide cannot be read or a picture it names is missing; for a gate"},
                        "coverage": {"question": "Which of my mods' machines, items and research has no page in my guide?",
                                     "note": "fails while a thing a player meets has no page and no reason for having none; for a gate"},
                        "stale": {"question": "Which pages of my guide are older than what they tell about?", "waits": "waiting"}}}
