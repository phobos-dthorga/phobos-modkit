"""record-search: what your own records say, over every repository on the games list: design records, changelogs, handoffs and decision cards.

    record-search sources                                 each source: whether it can be asked, its index and how old it is
    record-search build [--source S] [--rebuild]          brings the indexes up to date, reading only what changed
    record-search overview --words W [--mode letters]     how many matches in each source and each repository, biggest first
    record-search group --words W --source S --group NAME one repository's matches, best first, a page at a time
    record-search all --words W                           every match, one ranked list, with where each can be opened
    record-search open --source S --unit U --spot N       one match with what stands around it, as the matches name it

Anybody may ask it, agent sessions too (1.394.0). Agents' notes and past conversations are in it only while the person has let sessions search them,
looked at each time; `private-search` is the same for the person alone, and holds their switches. Filters `repo:`, `kind:` and `in:` may stand among
the words. What is read and how is `search_records.py`'s; asking reads only the indexes, never a file.
"""
from __future__ import annotations

import argparse
import os
import sys

from . import cache as derived
from . import games_list, search, search_records
from . import search_engine as engine
from .manifest import READS
from .progress import Progress
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown
from .search_cli import EXIT_OK, EXIT_REFUSED, EXIT_USAGE, _age

NAME = "record-search"
REPORTS = {"sources": "each source: whether it can be asked, its index and how old it is",
           "build": "brings the indexes up to date, reading only what changed",
           "overview": "how many matches in each source and each repository, biggest first",
           "group": "one repository's matches, best first, a page at a time",
           "all": "every match in the sources asked, one ranked list",
           "open": "one match with what stands before and after it"}


def parser(name=NAME, doc=None):
    p = argparse.ArgumentParser(prog=name, description=(doc or __doc__).split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    for report, does in REPORTS.items():
        s = sub.add_parser(report, help=does)
        if report in ("overview", "group", "all"):
            s.add_argument("--words", required=True, help="what to look for, with any filters (repo:, kind:, in:)")
            s.add_argument("--mode", choices=search.MODES, default=search.WORDS, help="words: whole words (default); letters: any three letters or more")
        if report in ("group", "all"):
            s.add_argument("--page", type=int, default=1, help="which page of matches (default 1)")
            s.add_argument("--per", type=int, choices=search.PER_PAGE, default=search.PER_PAGE[0], help="matches a page (default %(default)s)")
        if report in ("group", "open"):
            s.add_argument("--source", required=True, choices=search_records.SOURCE_IDS, help="the source it is in")
        if report == "group":
            s.add_argument("--group", required=True, help='the group: a repository\'s name as the overview gives it ("" for none)')
        if report == "open":
            s.add_argument("--unit", required=True, help="what the match is in, as a match gives it")
            s.add_argument("--spot", type=int, required=True, help="where in it the match stands, as a match gives it")
            s.add_argument("--before", type=int, default=2, help="how many entries to show before it (default %(default)s)")
            s.add_argument("--after", type=int, default=4, help="how many entries to show after it (default %(default)s)")
        if report == "build":
            s.add_argument("--source", action="append", choices=search_records.SOURCE_IDS, default=[], help="only this source (repeat for more); else all")
            s.add_argument("--rebuild", action="store_true", help="read everything again, even what did not change")
        common(s)
    return p, sub


def common(s):
    s.add_argument("--games", help="the games list whose repositories are searched (else D'thorga Companion's)")
    s.add_argument("--cache", help="where the indexes are kept (else PHOBOS_MODKIT_CACHE, settings, the temp folder)")
    s.add_argument("--settings", help="a JSON settings file of the kit's")
    s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")


def _sources_report(states):
    report = Report("What Search can read of your own records")
    report.section("Sources", Table(["Source", "Can be asked", "Index"], [
        (s["title"], "yes" if s["available"] else "no", f"{s.get('entries', 0):,} entries, {_age(s.get('builtAt'))}" if s["available"] else s["reason"])
        for s in states]))
    return report


def _overview_report(found, name):
    report = Report(f"Your records: {found['words']}")
    report.lines.append(f"{found['total']:,} matches, in {found['ms']} ms." if not found["short"] else
                        f"Nothing to look for yet: Any letters needs {search.MIN_LETTERS} letters at least." if found["dropped"] else "Nothing to look for yet.")
    for s in found["sources"]:
        if not s["available"]:
            report.section(s["title"], Bullets([s["reason"]]))
        elif not s.get("built"):
            report.section(s["title"], Bullets([f"Not built yet: {name} build makes it."]))
        else:
            report.section(f"{s['title']}: {s['count']:,} ({_age(s['builtAt'])})",
                           Table(["Repository", "Matches"], [(g["name"] or "(none)", g["count"]) for g in s["groups"]]))
    return report


def _where(item):
    told = item["target"]
    place = {"doc": lambda: f"{told['path']}:{told['line']}", "entry": lambda: f"{told['changelog']}, {told['version']}", "card": lambda: told["id"],
             "handoff": lambda: told["id"], "note": lambda: told["title"], "chat": lambda: f"{told['title'] or 'a session'}, {_day(told['at'])}"}
    return place[told["kind"]]()


def _day(when):
    return str(when or "")[:16].replace("T", " ")


def _items_report(title, found):
    report = Report(title)
    report.lines.append(f"{found['count']:,} matches, page {found['page']} of {found.get('pages', 1)}, in {found['ms']} ms.")
    report.section("Matches", Table(["Name", "Text", "Kind", "Repository", "Where", "Open with"], [
        (i["name"] or i["target"].get("title") or "", i["text"], i["kind"], i["group"] or "(none)", _where(i),
         f"--source {i['source']} --unit {i['unit']} --spot {i['spot']}") for i in found["items"]]))
    return report


def _open_report(found):
    if not found["found"]:
        report = Report("Not there any more")
        report.lines.append("The index no longer holds it: search again.")
        return report
    report = Report(found["title"] or found["kind"])
    report.lines.append(", ".join(filter(None, [found["kind"], found["group"], f"{found['before']:,} before and {found['after']:,} after not shown"])) + ".")
    for item in found["items"]:
        name = item["name"] or " ".join(filter(None, [item["kind"], _day(item["target"].get("at"))]))
        report.section(f"{'> ' if item['here'] else ''}{name}", Bullets([item["text"]] if item["text"] else []))
    return report


def run(args, who, name, out, environ, more=None):
    """One report for whoever asks. `more(args, cache)` answers a report only the other command has."""
    redact = keep if args.no_redact else home_redactor()

    def write(report, data):
        out.write((envelope_text(name, report, redact, data) if args.json else render_markdown(report, redact)) + "\n")

    if args.games:
        environ = {**environ, games_list.GAMES[1]: args.games}
    cache = derived.folder(search.CACHE_FOLDER, args.cache, environ, args.settings)
    try:
        if more and args.report not in REPORTS:
            write(*more(args, cache))
            return EXIT_OK
        sources = search_records.sources(who, environ)
        if args.report == "sources":
            states = [search_records.state(s, cache) for s in sources]
            write(_sources_report(states), {"sources": states, "switches": search_records.choices(environ)})
        elif args.report == "build":
            results, progress = [], Progress(environ)
            for source in (s for s in sources if not args.source or s.id in args.source):
                told = {"id": source.id, "title": source.title, "off": source.off}
                try:
                    results.append({**told, "available": True, **search_records.refresh(source, cache, environ, args.rebuild, progress)})
                except search.Missing as why:
                    results.append({**told, "available": False, "off": True, "reason": str(why)})
                except (OSError, RuntimeError, ValueError) as failed:
                    results.append({**told, "available": True, "state": "failed", "reason": str(failed)})
            report = Report("The indexes of your own records")
            report.section("Sources", Table(["Source", "What happened"], [
                (r["title"], r["reason"] if "reason" in r else f"{r['entries']:,} entries; {r['read']:,} changed or new, {r['gone']:,} gone, in {r['seconds']} s")
                for r in results]))
            write(report, {"sources": results})
        elif args.report == "open":
            source = next(s for s in sources if s.id == args.source)
            if source.missing:
                raise search.SearchError(source.missing)
            found = search_records.open_at(source, cache, args.unit, args.spot, args.before, args.after)
            write(_open_report(found), found)
        else:
            query = search.parse(args.words, args.mode)
            if args.report == "overview":
                found = search.overview(sources, cache, None, query)
                write(_overview_report(found, name), found)
            elif args.report == "group":
                found = search.group(sources, cache, None, query, args.source, args.group, args.page, args.per)
                write(_items_report(f"Your records: {args.words}, in {args.group or '(none)'}", found), found)
            else:
                found = search.every(sources, cache, None, query, args.page, args.per)
                write(_items_report(f"Your records: {args.words}, every match", found), found)
    except (search.SearchError, engine.Busy) as refused:
        if isinstance(refused, engine.Busy):
            refused = f"the index is being brought up to date by another run ({refused}): ask again in a moment"
        write(Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    return EXIT_OK


def _parser():
    return parser()[0]


def parsed(made, argv):
    """(the arguments, None), or (None, how to exit) where they could not be read or only help was asked."""
    try:
        return made.parse_args(list(sys.argv[1:] if argv is None else argv)), None
    except SystemExit as stop:
        return None, EXIT_USAGE if stop.code else EXIT_OK


def main(argv=None, out=None, environ=None):
    environ = os.environ if environ is None else environ
    args, stopped = parsed(_parser(), argv)
    if args is None:
        return stopped
    # Everyone who is not a page's Help asks as a session does: nothing here can tell an agent's shell from a person's for certain.
    who = search_records.HELPER if search_records.asker(environ) == search_records.HELPER else search_records.SESSION
    return run(args, who, NAME, out or sys.stdout, environ)


MANIFEST = {"game": None, "parser": _parser, "effect": READS, "surface": "search",
            "note": "agents' notes and past conversations only while the person lets sessions search them",
            "reports": {"build": {"note": "keeps its indexes in the kit's cache"},
                        "overview": {"question": "Where was something decided, designed or answered?"}}}


if __name__ == "__main__":
    sys.exit(main())
