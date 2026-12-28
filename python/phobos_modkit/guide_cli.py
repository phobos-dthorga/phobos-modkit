"""guide: a repository's player guide as its in-game guide reads it (1.265.0; docs/guide.md).

    guide list --root REPO           every page the game gets: its mod, sections, what it covers, pictures
    guide show PAGE --root REPO      one page as the game gets it, section by section
    guide check --root REPO          what stops the guide being read or shipped, for the repository's gate

A repository opts in with config/guide.json. Its pages ship with the mod their index row names, made into the game's own files
at every install and upload, never committed. It only reads.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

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
                           ("check", "what stops the guide being read or shipped")):
        s = sub.add_parser(name, help=helptext)
        if name == "show":
            s.add_argument("page", help="the page, by its file's name without .md")
        s.add_argument("--root", default=".", help="the repository (default: the current folder)")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def _plain(text):
    return (text or "").replace(guide_pages.BOLD_OPEN, "**").replace(guide_pages.BOLD_CLOSE, "**")


def main(argv=None, out=None):
    out = out or sys.stdout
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
    except (guide_pages.GuideError, ProductsError) as error:
        print(redact(str(error)), file=sys.stderr)
        return EXIT_FAILED if args.report == "check" else EXIT_USAGE
    out.write((envelope_text("guide", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_FAILED if failed else EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"list": {"question": "Which pages of my player guide does the game get, and what opens each?"},
                        "show": {"question": "How does the game get one page of my guide?"},
                        "check": {"note": "fails when the guide cannot be read or a picture it names is missing; for a gate"}}}
