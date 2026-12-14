"""rimworld-welcome: your mod's in-game news from its changelog, and its setup card's features from its Workshop page, as D'thorga
Framework's Defs (1.244.0; the D'thorga welcome kit, docs/welcome-kit.md).

    python -m phobos_modkit rimworld-welcome news --changelog CHANGELOG.md --prefix MyMod_News --out Defs/MyModNews.xml
    python -m phobos_modkit rimworld-welcome news ... --uploads uploads.json     one page per Workshop upload
    python -m phobos_modkit rimworld-welcome features --page workshop.bbcode --prefix MyMod_Features --out Defs/MyModFeatures.xml
    python -m phobos_modkit rimworld-welcome news ... --check                    fail if the file is out of date

Without --uploads each version is its own page; with it (a JSON list of {"version", "date", "news"}, "news": "archive" for a page
that never opens by itself), each upload's page holds the versions it carried. Every page opens by itself on the main menu once,
unless it is archive; D'thorga Framework shows a player who is new to your mod only its newest. The same file is the kit's
bundled dthorga-welcome.py, for modders without the kit.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from ...report import Bullets, Report, envelope_text, home_redactor, keep, render_markdown
from ...welcome import features as features_module
from ...welcome import news
from . import welcome as renderer

EXIT_OK, EXIT_STALE, EXIT_USAGE, EXIT_REFUSED = 0, 1, 2, 3


def _parser():
    p = argparse.ArgumentParser(prog="rimworld-welcome", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    n = sub.add_parser("news", help="your changelog as D'thorga Framework news Defs")
    n.add_argument("--changelog", required=True, help="the changelog, in Keep a Changelog's form or ours")
    n.add_argument("--uploads", help="a JSON list of your Workshop uploads (default: each version is its own page)")
    n.add_argument("--current", help="your mod's version now: later entries are left out (default: every entry)")
    n.add_argument("--link", help="a web address for each page's button, such as your mod's Workshop page")
    f = sub.add_parser("features", help="a Workshop page's What it does list as your setup card's features")
    f.add_argument("--page", required=True, help="the Workshop page, in Steam's BBCode")
    f.add_argument("--heading", default=features_module.WHAT_IT_DOES, help="the [h2] heading the list is under")
    for parser in (n, f):
        parser.add_argument("--prefix", required=True, help="the start of every defName written, your own (MyMod_News)")
        parser.add_argument("--out", required=True, help="the XML file to write, in one of your mod's Defs folders")
        parser.add_argument("--check", action="store_true", help="write nothing; fail when the file is missing or out of date")
        parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def build(args):
    """(bytes, summary lines) for the file the arguments ask for. Raises ValueError with words a modder can act on."""
    if args.report == "news":
        text = Path(args.changelog).read_text(encoding="utf-8-sig")
        uploads = json.loads(Path(args.uploads).read_text(encoding="utf-8-sig")) if args.uploads else []
        if not isinstance(uploads, list) or not all(isinstance(u, dict) and "version" in u for u in uploads):
            raise ValueError("--uploads must be a JSON list, each upload with a version")
        pages = news.pages(text, uploads, args.current)
        if not pages:
            raise ValueError("the changelog has no version entries to make news from")
        opening = sum(1 for p in pages if p.major)
        return renderer.news_xml(args.prefix, pages, args.link, Path(args.changelog).name), [
            f"{len(pages)} pages of news, {opening} opening by themselves; newest {pages[-1].version}: "
            f"{pages[-1].headline or '(no bold opening, so a plain headline)'}."]
    found = features_module.features(Path(args.page).read_text(encoding="utf-8-sig"), args.heading)
    if not found:
        raise ValueError(f"the page has no bullets under [h2]{args.heading}[/h2]")
    return renderer.features_xml(args.prefix, found, Path(args.page).name), [
        f"{len(found)} features in {len({f.group for f in found})} groups."]


def main(argv=None, out=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()

    def write(report, data):
        out.write((envelope_text("rimworld-welcome", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")

    try:
        data, lines = build(args)
    except (OSError, ValueError, news.NewsError) as refused:
        write(Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    target = Path(args.out)
    current = target.read_bytes() if target.is_file() else None
    if args.check:
        stale = current != data
        write(Report(f"{target.name}: {'out of date' if stale else 'current'}", lines
                     + (["Run the same command without --check to write it."] if stale else [])),
              {"ok": not stale, "stale": stale})
        return EXIT_STALE if stale else EXIT_OK
    if current != data:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    report = Report(f"{'Written' if current != data else 'Already current'}: {target.name}", lines)
    report.section("File", Bullets([f"{target}: {len(data):,} bytes"]))
    write(report, {"ok": True, "written": current != data, "bytes": len(data)})
    return EXIT_OK
