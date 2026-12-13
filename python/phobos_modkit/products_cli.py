"""products: each mod, tool and program the owner makes under one fixed ID, with every name it goes by.

    products list                        every product on the games list; --root REPO for one repository
    products which WORDS                 the product known by these words: a name it has or had, a folder, a package ID, an ID
    products installed --root REPO       the version of each of a repository's products installed in its game now
    products check --root REPO           what is wrong with a repository's products, for its gate

A repository declares its products in config/products.json (docs/products.md). An ID never changes and is never shown to a person;
the newest name is. It only reads.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

from . import games_list, products
from .manifest import READS
from .paths import main_checkout
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2


def _parser():
    p = argparse.ArgumentParser(prog="products", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", required=True)
    for name, helptext in (("list", "every product, with its ID and the names it goes by"),
                           ("which", "the product known by these words"),
                           ("installed", "the version of each product installed in its game now"),
                           ("check", "what is wrong with a repository's products")):
        s = sub.add_parser(name, help=helptext)
        if name == "which":
            s.add_argument("words", help="a name it has or had, a folder, a package ID, a Workshop item or an ID")
        s.add_argument("--root", help="the repository (default: " + ("every one on the games list" if name in ("list", "which")
                                                                    else "the current folder") + ")")
        if name != "installed":
            s.add_argument("--games", help="the games list (default: D'thorga Companion's)")
        else:
            s.add_argument("--settings", help="local settings file")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def gathered(games, environ, besides=None):
    """Every other repository's products on the games list, and what could not be read. No games list gives none.

    Another working copy of the repository being checked is that repository, never another one that shares its IDs."""
    found, faults = [], []
    try:
        folders = games_list.repositories(games_list.games_file(games, environ))
    except games_list.GamesListError:
        return [], []
    for folder in folders:
        if not folder.is_dir() or (besides and main_checkout(folder) == main_checkout(besides)):
            continue
        try:
            found += products.load(folder)
        except products.ProductsError as error:
            faults.append(str(error))
    return found, faults


def _data(product):
    return {"id": product.id, "kind": product.kind, "name": product.name, "names": list(product.names),
            "repository": product.repository, "folder": product.folder or None, "changelog": product.changelog,
            "packageIds": list(product.package_ids), "workshopItem": product.workshop_item or None,
            "inRows": list(product.in_rows), "mergedInto": product.merged_into or None, "paths": list(product.paths)}


def _table(found):
    return Table(["Name", "Kind", "Repository", "ID", "Also known as"],
                 [[p.name, p.kind if not p.merged_into else f"{p.kind}, merged into {p.merged_into}", p.repository, p.id,
                   ", ".join(v for v in p.known_as() if v not in (p.id, p.name)) or "-"] for p in found])


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    failed = False
    try:
        if args.report in ("list", "which"):
            found, faults = (products.load(args.root), []) if args.root else gathered(args.games, environ)
            if args.report == "which":
                found = products.find(found, args.words)
                report = Report(f"Products known as {args.words}: {len(found):,}")
                failed = not found
            else:
                report = Report(f"Products: {len(found):,}")
            report.section("Products", _table(found))
            if faults:
                report.section("Could not be read", Bullets(faults))
            data = {"products": [_data(p) for p in found], "problems": faults}
        elif args.report == "installed":
            root = Path(args.root or ".").resolve()
            versions = products.installed(root, args.settings, environ)
            names = {p.id: p.name for p in products.load(root)}
            report = Report(f"Installed from {root.name}: {len(versions):,} of its products")
            report.section("Installed now", Table(["Name", "Version"], [[names[i], v] for i, v in versions.items()]))
            data = {"repository": root.name, "versions": versions}
        else:
            root = Path(args.root or ".").resolve()
            others, _ = gathered(args.games, environ, besides=root)
            faults = products.problems(root, others)
            failed = bool(faults)
            report = Report(f"Products of {root.name}: " + ("nothing wrong" if not faults else f"{len(faults):,} to put right"))
            if faults:
                report.section("To put right", Bullets(faults))
            data = {"repository": root.name, "problems": faults}
    except products.ProductsError as error:
        print(redact(str(error)), file=sys.stderr)
        return EXIT_USAGE
    out.write((envelope_text("products", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_FAILED if failed else EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"list": {"question": "What do I make, and what has each been called?"},
                        "which": {"note": "fails when nothing is known by the words"},
                        "installed": {"note": "for a program keeping what a verdict was given on"},
                        "check": {"note": "fails when a repository's products are wrong; for its gate"}}}
