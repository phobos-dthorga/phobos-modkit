"""search: everything the tools read for a game, overview first: counts by source and by mod, then a group, then one ranked list.

    search sources --game G [--root REPO ...]                  each source: whether it can be read, its index and how old it is
    search build --game G [--source S] [--rebuild]             brings the indexes up to date (ahead of the typing)
    search overview --game G --words W [--mode letters]        how many matches in each source and each mod, biggest first
    search group --game G --words W --source S --group NAME    one group's matches, best first, a page at a time
    search all --game G --words W                              every match, one ranked list

Asking reads only the indexes built ahead (`search.py`), never a raw file, so an answer comes while a person types; `build` makes
them, from the game adapter's sources (RimWorld: Defs as patched, the save, the log) and those no game owns (any game's log, read
by the signs most logs share; the mods' settings a repository lists). A source a game's tools lack is listed with the reason in
words. Filters `mod:`, `kind:`, `in:`, `id:` and `def:` may stand among the words, as in the RimWorld mod Needle (ZIPender).
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import os
import sys

from . import cache as derived
from . import search
from .games import search_adapter
from .manifest import READS
from .progress import Progress
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3


@dataclass
class Options:
    """What a game adapter's sources may need: the game, where its things are, and the repositories of its mods."""
    game: str
    name: str = ""
    app_id: int = None
    data: str = None
    log: str = None
    save: str = None
    roots: list = field(default_factory=list)
    environ: dict = None
    settings_file: str = None


def sources_for(options):
    """Every source, in SOURCE_IDS order: the game adapter's, else the ones no game owns, else said missing in words."""
    adapter = search_adapter(options.game)
    given = adapter.sources(options) if adapter is not None else {}
    shown = options.name or options.game
    found = []
    for source_id in search.SOURCE_IDS:
        if source_id in given:
            found.append(given[source_id])
        elif source_id == search.LOG:
            found.append(search.plain_log(options.name, options.app_id, options.data, options.log))
        elif source_id == search.SETTINGS:
            found.append(search.doc_tables_settings(options.roots, options.game))
        elif source_id == search.DATA:
            found.append(search.unavailable(search.DATA, "The game's data, as mods change it",
                                             f"The tools cannot read {shown}'s data files yet."))
        elif source_id == search.SAVE:
            found.append(search.unavailable(search.SAVE, "A save", f"The tools cannot read {shown}'s saves yet."))
        elif source_id == search.RECORDINGS:
            found.append(search.unavailable(search.RECORDINGS, "Methods in your performance recordings",
                                             f"The tools cannot record {shown}'s performance yet."))
    return found


def _parser():
    p = argparse.ArgumentParser(prog="search", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    reports = {"sources": sub.add_parser("sources", help="each source: whether it can be read, its index and how old it is"),
               "build": sub.add_parser("build", help="brings the indexes up to date, ahead of the typing"),
               "overview": sub.add_parser("overview", help="how many matches in each source and each mod, biggest first"),
               "group": sub.add_parser("group", help="one group's matches, best first, a page at a time"),
               "all": sub.add_parser("all", help="every match in the sources asked, one ranked list")}
    for name, s in reports.items():
        s.add_argument("--game", required=True, help="the game, as the games list names it (rimworld, farming-simulator-25)")
        s.add_argument("--name", default="", help="the game's name as people know it, for finding its log and for the words")
        s.add_argument("--app-id", type=int, help="the game's Steam app ID, for finding its log")
        s.add_argument("--data", help="the game's data folder, where it keeps its log (else guessed)")
        s.add_argument("--log", help="the game's log itself (else found)")
        s.add_argument("--save", help="a save's name (else the newest)")
        s.add_argument("--root", action="append", default=[], help="a repository of the game's mods (repeat for each)")
        s.add_argument("--cache", help="where the indexes are kept (else PHOBOS_MODKIT_CACHE, settings, the temp folder)")
        s.add_argument("--settings", help="a JSON settings file of the kit's")
        if name in ("overview", "group", "all"):
            s.add_argument("--words", required=True, help="what to look for, with any filters (mod:, kind:, in:, id:, def:)")
            s.add_argument("--mode", choices=search.MODES, default=search.WORDS,
                           help="words: whole words (default); letters: any three letters or more")
        if name in ("group", "all"):
            s.add_argument("--page", type=int, default=1, help="which page of matches (default 1)")
            s.add_argument("--per", type=int, choices=search.PER_PAGE, default=search.PER_PAGE[0],
                           help="matches a page (default %(default)s)")
        if name == "group":
            s.add_argument("--source", required=True, choices=search.SOURCE_IDS, help="the source the group is in")
            s.add_argument("--group", required=True, help="the group: a mod's name as the overview gives it (\"\" for none)")
        if name == "build":
            s.add_argument("--source", action="append", choices=search.SOURCE_IDS, default=[],
                           help="only this source (repeat for more); else every one this game has")
            s.add_argument("--rebuild", action="store_true", help="build again even where the index is current")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def _age(built_at):
    return f"built {built_at.replace('T', ' ')[:16]} UTC" if built_at else "not built yet"


def _sources_report(states):
    report = Report("What Search can read for this game")
    ready = [s for s in states if s["available"]]
    report.lines.append(f"{len(ready)} of {len(states)} sources can be read.")
    rows = []
    for s in states:
        if not s["available"]:
            rows.append((s["title"], "no", s.get("reason", "")))
        else:
            fresh = "" if not s.get("built") else (", current" if s.get("current") else ", out of date: build again")
            rows.append((s["title"], "yes", f"{s.get('entries', 0):,} things, {_age(s.get('builtAt'))}{fresh}"))
    report.section("Sources", Table(["Source", "Can be read", "Index"], rows))
    return report


def _overview_report(found):
    report = Report(f"Search: {found['words']}")
    if found["short"]:
        report.lines.append("Nothing to look for yet" + (f": Any letters needs {search.MIN_LETTERS} letters at least."
                                                         if found["dropped"] else "."))
    report.lines.append(f"{found['total']:,} matches, in {found['ms']} ms.")
    for s in found["sources"]:
        if not s["available"]:
            report.section(s["title"], Bullets([s["reason"]]))
        elif not s.get("built"):
            report.section(s["title"], Bullets(["Not built yet: search build makes it."]))
        else:
            rows = [(g["name"] or "(no mod)", g["count"]) for g in s["groups"]]
            report.section(f"{s['title']}: {s['count']:,}", Table(["Group", "Matches"], rows))
    return report


def _items_report(title, found):
    report = Report(title)
    report.lines.append(f"{found['count']:,} matches, page {found['page']} of {found.get('pages', 1)}, in {found['ms']} ms.")
    report.section("Matches", Table(["Name", "Label", "Kind", "Group"],
                                    [(i["name"], i["label"], i["kind"], i["group"] or "(no mod)") for i in found["items"]]))
    return report


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()

    def write(report, data):
        out.write((envelope_text("search", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")

    options = Options(args.game, args.name, args.app_id, args.data, args.log, args.save, list(args.root), environ, args.settings)
    cache = derived.folder(search.CACHE_FOLDER, args.cache, environ, args.settings)
    try:
        sources = sources_for(options)
        if args.report == "sources":
            states = [search.state(s, cache, args.game) for s in sources]
            write(_sources_report(states), {"game": args.game, "sources": states})
        elif args.report == "build":
            progress = Progress(environ)
            chosen = [s for s in sources if not args.source or s.id in args.source]
            results = []
            for step, source in enumerate(chosen, 1):
                progress(f"Building the index of {source.title.lower()}", step, len(chosen))
                try:
                    results.append({"id": source.id, "title": source.title, "available": True,
                                    **search.ensure(source, cache, args.game, args.rebuild, progress)})
                except search.Missing as why:
                    results.append({"id": source.id, "title": source.title, "available": False, "reason": str(why)})
                except (OSError, RuntimeError, ValueError) as failed:
                    results.append({"id": source.id, "title": source.title, "available": True, "state": "failed",
                                    "reason": str(failed)})
            report = Report("Search's indexes")
            report.section("Sources", Table(["Source", "What happened"], [
                (r["title"], r.get("reason") if r.get("state") == "failed" or not r["available"]
                 else f"{r['state']}: {r['entries']:,} things" + (f" in {r['seconds']} s" if r["state"] == "built" else ""))
                for r in results]))
            write(report, {"game": args.game, "sources": results})
        else:
            query = search.parse(args.words, args.mode)
            if args.report == "overview":
                found = search.overview(sources, cache, args.game, query)
                write(_overview_report(found), found)
            elif args.report == "group":
                found = search.group(sources, cache, args.game, query, args.source, args.group, args.page, args.per)
                write(_items_report(f"Search: {args.words}, in {args.group or '(no mod)'}", found), found)
            else:
                found = search.every(sources, cache, args.game, query, args.page, args.per)
                write(_items_report(f"Search: {args.words}, every match", found), found)
    except search.SearchError as refused:
        write(Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS, "surface": "search",
            "reports": {"build": {"note": "keeps its indexes in the kit's cache; reads every source it indexes"}}}
