"""doc-budget: a word budget for each documentation page, so a tidied page stays tidy (1.317.0).

    doc-budget list  --root REPO              every page held to a budget: its words, its budget and the room left
    doc-budget check --root REPO              fails when a page is over its budget (a repository's gate step)
    doc-budget set   --root REPO [--write]    give a budget to each page that has none: its words now, plus the headroom

A repository names its pages and their budgets in config/doc-budget.json. A page's words are counted outside its generated
blocks, its HTML comments and its code blocks: what a person wrote and a reader must read. A page over its budget is tightened,
or its number is raised by hand in the file, which shows in the commit that does it.

Reads only, but `set --write`, which writes the one config file.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from pathlib import Path

from . import generated_blocks
from .manifest import READS, WRITES
from .report import Bullets, Fact, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_OVER, EXIT_USAGE = 0, 1, 2
CONFIG = "config/doc-budget.json"
SCHEMA = 1
HEADROOM = 25      # per cent, when the config names none
STEP = 50          # budgets are rounded up to this many words
GENERATED = re.compile(re.escape("<!-- generated: ") + r".*?" + re.escape(generated_blocks.END), re.DOTALL)
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
FENCE = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.DOTALL | re.MULTILINE)


def count_words(text):
    """The words a person wrote in a Markdown page: everything outside generated blocks, HTML comments and code blocks. A
    token with no letter or digit in it (a table's bars and rules, a list's dash) is no word, so turning a paragraph into a
    table never costs a page room (1.317.1)."""
    text = text.replace("\r\n", "\n")
    return sum(1 for token in FENCE.sub("", COMMENT.sub("", GENERATED.sub("", text))).split()
               if any(c.isalnum() for c in token))


def budget_for(words, headroom=HEADROOM):
    """The budget a page of this many words is given: its words plus the headroom, rounded up to a round number."""
    wanted = words * (100 + headroom) / 100
    return max(STEP, int(-(-wanted // STEP) * STEP))


def read_config(root):
    """(the config as a dict, None) or (None, why it could not be read)."""
    path = Path(root) / CONFIG
    if not path.is_file():
        return None, f"{CONFIG} is not there: this repository holds no page to a budget"
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as problem:
        return None, f"{CONFIG} is not JSON: {problem}"
    if not isinstance(found, dict) or not isinstance(found.get("pages"), list):
        return None, f"{CONFIG} needs a list of patterns under \"pages\""
    if not isinstance(found.get("budgets", {}), dict):
        return None, f"{CONFIG}: \"budgets\" must map a page's path to a number of words"
    return found, None


def held_pages(root, config):
    """The repository-relative paths the config's patterns name, less its excludes, in order."""
    root = Path(root)
    found = set()
    for pattern in config.get("pages", []):
        for path in root.glob(pattern):
            if path.is_file():
                found.add(path.relative_to(root).as_posix())
    excluded = config.get("exclude", [])
    return sorted(p for p in found if not any(fnmatch.fnmatchcase(p, e) for e in excluded))


def measure(root, config):
    """(pages, problems). Each page: {page, words, budget, room, over, own}; `own` is False when it takes the default."""
    root = Path(root)
    budgets = config.get("budgets", {})
    default = config.get("default")
    pages, problems = [], []
    held = held_pages(root, config)
    for page in held:
        words = count_words((root / page).read_text(encoding="utf-8", errors="replace"))
        budget = budgets.get(page, default)
        if not isinstance(budget, int) or isinstance(budget, bool):
            budget = None
        room = None if budget is None else budget - words
        pages.append({"page": page, "words": words, "budget": budget, "room": room,
                      "over": room is not None and room < 0, "own": page in budgets})
    for page in sorted(set(budgets) - set(held)):
        problems.append(f"{page} has a budget but is not a page the patterns name (moved, removed or excluded): "
                        f"take its line out of {CONFIG}")
    for page, value in sorted(budgets.items()):
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            problems.append(f"{page}: its budget must be a whole number of words above 0")
    return pages, problems


def proposals(pages, headroom, every=False):
    """{page: budget} for each page with no budget of its own (or every page), from its words as they stand."""
    return {p["page"]: budget_for(p["words"], headroom) for p in pages if every or not p["own"]}


def write_budgets(root, config, new):
    """Write the config with the new budgets merged in, pages in order, one to a line."""
    merged = dict(config)
    merged["budgets"] = dict(sorted({**config.get("budgets", {}), **new}.items()))
    text = json.dumps(merged, indent=2, ensure_ascii=False) + "\n"
    (Path(root) / CONFIG).write_text(text, encoding="utf-8", newline="\n")


def _number(value):
    return "" if value is None else f"{value:,}"


def _order(page):
    room = page["room"]
    return (0 if page["over"] else 1, room if room is not None else 10 ** 9, page["page"])


def _parser():
    p = argparse.ArgumentParser(prog="doc-budget", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)

    def common(s):
        s.add_argument("--root", default=".", help="the repository (default: the current folder)")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")

    listing = sub.add_parser("list", help="every page held to a budget: its words, its budget and the room left")
    common(listing)
    listing.add_argument("--top", type=int, default=40, help="rows shown, the pages with least room first (default %(default)s)")
    common(sub.add_parser("check", help="fails when a page is over its budget, or the config names a page that is gone"))
    setting = sub.add_parser("set", help="give a budget to each page that has none: its words now, plus the headroom")
    common(setting)
    setting.add_argument("--all", action="store_true",
                         help="work every page's budget out again, for the commit that ends a tidy-up; never to let a grown page through")
    setting.add_argument("--headroom", type=int, default=None, help="per cent added to a page's words (default: the config's, else 25)")
    setting.add_argument("--write", action="store_true", help="write the budgets into the config; without it, only show them")
    return p


def main(argv=None, out=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    root = Path(args.root).resolve()
    config, why = read_config(root)
    if config is None:
        report = Report("Page budgets: nothing to read", lines=[why])
        out.write((envelope_text("doc-budget", report, redact, {"pages": [], "problems": [why]}) if args.json
                   else render_markdown(report, redact)) + "\n")
        return EXIT_USAGE
    pages, problems = measure(root, config)
    over = [p for p in pages if p["over"]]
    data = {"config": CONFIG, "pages": pages, "problems": problems, "over": len(over),
            "words": sum(p["words"] for p in pages)}
    code = EXIT_OK

    if args.report == "set":
        headroom = args.headroom if args.headroom is not None else config.get("headroom", HEADROOM)
        new = proposals(pages, headroom, every=args.all)
        current = config.get("budgets", {})
        changed = {page: budget for page, budget in new.items() if current.get(page) != budget}
        report = Report(f"Page budgets: {len(changed)} to set" if changed else "Page budgets: every page has one")
        report.lines.append(f"A page's budget is its words now plus {headroom}%, rounded up to {STEP}.")
        if changed:
            by_page = {p["page"]: p for p in pages}
            report.section("Budgets", Table(["Page", "Words", "Budget now", "Budget set"],
                                            [[page, _number(by_page[page]["words"]), _number(current.get(page)), _number(budget)]
                                             for page, budget in sorted(changed.items())]))
            if args.write:
                write_budgets(root, config, changed)
                report.lines.append(f"Written to {CONFIG}.")
            else:
                report.lines.append("Nothing is written: add --write.")
        data["set"] = changed
        data["written"] = bool(changed and args.write)
    elif args.report == "check":
        failures = [f"{p['page']}: {p['words']:,} words, budget {p['budget']:,} ({-p['room']:,} over)" for p in sorted(over, key=_order)]
        report = Report(f"Page budgets: {len(over)} over" if over or problems else f"Page budgets: all {len(pages)} pages within budget")
        if failures:
            report.section("Over budget", Bullets(failures))
            report.lines.append(f"Tighten each page, or raise its number in {CONFIG} and say why in the commit. "
                                "A page says what is true today: what a version delivered belongs in the changelog.")
        if problems:
            report.section("The config", Bullets(problems))
        code = EXIT_OVER if over or problems else EXIT_OK
    else:
        report = Report(f"Page budgets: {len(pages)} pages, {len(over)} over")
        report.facts.append(Fact("Words in all", f"{data['words']:,}"))
        shown = sorted(pages, key=_order)
        report.section("Pages", Table(["Page", "Words", "Budget", "Room"],
                                      [[p["page"], _number(p["words"]), _number(p["budget"]) + ("" if p["own"] else " (default)"),
                                        _number(p["room"])] for p in shown[:max(args.top, 0)]],
                                      total=len(shown)))
        if problems:
            report.section("The config", Bullets(problems))
    out.write((envelope_text("doc-budget", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return code


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "question": "Is any documentation page over its word budget?",
            "reports": {"check": {"note": "exits 1 when a page is over its budget; a repository's gate step"},
                        "set": {"effect": WRITES, "when": "--write",
                                "note": "writes only config/doc-budget.json, and only with --write"}}}


if __name__ == "__main__":
    sys.exit(main())
