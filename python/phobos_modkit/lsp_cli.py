"""lsp: the kit's knowledge inside an editor, through the Language Server Protocol (`docs/editors.md`).

`serve` is started by an editor's add-on (VS Code's or Visual Studio's D'thorga Editor Link), never by a person: it speaks the
protocol on standard input and output and needs pygls, the one library the kit's Python takes from outside the standard library.
`check` says whether everything it needs is there, for a folder, in words. `runtime` fills an installer's runtime folder (1.198.0):
the pinned wheels pygls needs, and both editor add-ons built, so D'thorga Companion carries them.

The server reads the repository's connections, the game's tables and the kit's findings, and the handoff queue. It writes only in
D'thorga Companion's own folder: where the editor is (`editors/following.json`), a place to open (`editors/open.json`), and who
took a handoff when the person presses Mark taken (as `design-progress queue-take`).

Examples:
  python -m phobos_modkit lsp check --root ../phobos-rimworld
  python -m phobos_modkit lsp serve          (an editor runs this)
  python -m phobos_modkit lsp runtime --into FOLDER   (D'thorga Companion's installer runs this)
"""
from __future__ import annotations

import argparse
from importlib import metadata
import json
from pathlib import Path
import sys

from . import __version__, data_names, games_list
from .lsp import companion
from .lsp import runtime as carried
from .lsp.knowledge import editor_table
from .manifest import READS, WRITES
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
PYGLS = "3.0.0"     # the version the server was built and tested against
INSTALL = f"python -m pip install pygls=={PYGLS}"


def _parser():
    p = argparse.ArgumentParser(prog="lsp", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", required=True)
    sub.add_parser("serve", help="answers an editor on standard input and output; the editor's add-on starts it itself")
    c = sub.add_parser("check", help="whether the language server has what it needs, for a folder: pygls, the games list, the "
                                     "game's tables, the kit's checks and D'thorga Companion's folder")
    c.add_argument("--root", help="the folder an editor would open (default: the current folder)")
    c.add_argument("--game", help="the game, when the games list has no entry for the folder")
    c.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    c.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    r = sub.add_parser("runtime", help="for an installer: the pinned wheels pygls needs, unpacked into FOLDER/site, and both "
                                       "editor add-ons built into FOLDER/editors with their list (needs npm and the .NET SDK)")
    r.add_argument("--into", required=True, help="the installer's runtime folder")
    r.add_argument("--cache", help="where downloaded wheels are kept (default: the kit's build folder)")
    return p


def pygls_version():
    """The installed pygls's version, or None."""
    try:
        return metadata.version("pygls")
    except metadata.PackageNotFoundError:
        return None


def check(root, game=None, environ=None):
    """What the server would find for a folder, as data."""
    root = Path(root).resolve()
    listed = None
    try:
        for entry in games_list.entries(games_list.games_file(environ=environ)):
            if Path(entry.folder).resolve() == root:
                listed = entry
                break
    except (games_list.GamesListError, OSError, ValueError):
        pass
    game = game or (listed.game if listed else None)
    try:
        names = data_names.table_for(game)
    except data_names.DataNamesError:
        names = None
    from . import effects, words
    from .code import guards
    try:
        words.table_for(game or words.own_notes(root).get("game"))
        has_words = True
    except Exception:       # noqa: BLE001 - no table for the game, or the notes unreadable: the server leaves words out
        has_words = False
    data_folder = companion.folder(environ).parent
    return {"python": sys.executable, "kit": __version__, "pygls": pygls_version(), "pyglsWanted": PYGLS,
            "root": str(root), "listed": listed is not None, "repository": listed.name if listed else root.name, "game": game,
            "dataNames": names.source if names else None, "pictures": bool(editor_table(game)),
            "words": has_words, "effects": (root / effects.CONFIG).is_file(), "guards": (root / guards.CONFIG).is_file(),
            "companion": data_folder.is_dir(), "following": companion.read(companion.FOLLOWING, environ),
            "companionRuntime": carried.companion_runtime(companion.folder(environ)),
            "open": companion.read(companion.OPEN, environ)}


def _yes(flag):
    return "yes" if flag else "no"


def _check_report(found):
    ready = found["pygls"] is not None
    report = Report(f"Language server for {found['repository']}: " + ("ready" if ready else "pygls is not installed"))
    if not ready:
        report.lines.append(f"Install it into the Python the editor runs ({found['python']}): `{INSTALL}`.")
        if found.get("companionRuntime"):
            report.lines.append("D'thorga Companion carries a Python with pygls: the add-ons use it by themselves when this "
                                "Python has none.")
        else:
            report.lines.append("Or install D'thorga Companion, which carries everything the server needs.")
    elif found["pygls"] != found["pyglsWanted"]:
        report.lines.append(f"pygls {found['pygls']} is installed; the server was tested with {found['pyglsWanted']}.")
    if not found["listed"]:
        report.lines.append("The folder is not on D'thorga Companion's games list: the game must be given in the add-on's "
                            "settings, and Companion has no page to open for it.")
    report.section("What it has", Table(["Part", "Here"], [
        ["Python", found["python"]],
        ["Kit", found["kit"]],
        ["pygls", found["pygls"] or "not installed"],
        ["The game", found["game"] or "none named"],
        ["Names between data and code", found["dataNames"] or "no table for this game"],
        ["Pictures on hover", _yes(found["pictures"])],
        ["Words checker", _yes(found["words"])],
        ["Declared effects", _yes(found["effects"])],
        ["Code guards", _yes(found["guards"])],
        ["D'thorga Companion's folder", _yes(found["companion"])],
        ["D'thorga Companion's own Python", (found.get("companionRuntime") or {}).get("python") or "not said"],
    ]))
    places = []
    for label, key in (("Where the editor was last", "following"), ("The last place asked of Companion", "open")):
        held = found[key]
        if held:
            where = held.get("address") or f"{held.get('repository')}: {held.get('file')}, line {held.get('line')}"
            places.append(f"{label}: {where} ({held.get('editor')}, {held.get('at')})")
    if places:
        report.section("Last heard from an editor", Bullets(places))
    return report


def main(argv=None, out=None, instream=None, outstream=None, environ=None):
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    if args.report == "serve":
        try:
            from .lsp import server
        except ImportError as error:
            # Standard output belongs to the protocol: the words go to standard error, which editors show in their log.
            sys.stderr.write(f"D'thorga's language server needs pygls ({error}). Install it into this Python "
                             f"({sys.executable}): {INSTALL}\n")
            return EXIT_FAILED
        server.serve(instream, outstream, environ=environ)
        return EXIT_OK
    out = out or sys.stdout
    if args.report == "runtime":
        try:
            done = carried.build(args.into, args.cache)
        except (carried.RuntimeProblem, OSError) as problem:
            sys.stderr.write(f"lsp runtime: {problem}\n")
            return EXIT_FAILED
        out.write(f"Wheels in {done['site']}: {', '.join(done['wheels'])}\n")
        for addon in done["addons"]:
            out.write(f"{addon['label']} add-on {addon['version']}: {addon['file']} ({addon['bytes']} bytes)\n")
        return EXIT_OK
    found = check(args.root or ".", args.game, environ)
    redact = keep if args.no_redact else home_redactor()
    report = _check_report(found)
    out.write((envelope_text("lsp", report, redact, json.loads(json.dumps(found))) if args.json
               else render_markdown(report, redact)) + "\n")
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"serve": {"effect": WRITES, "when": None,
                                  "note": "started by an editor's add-on, never by a person's press; writes only "
                                          "editors/following.json and editors/open.json in D'thorga Companion's folder, and "
                                          "marks a handoff there taken when the person presses Mark taken"},
                        "check": {"question": "Does my editor's D'thorga language server have what it needs?"},
                        "runtime": {"effect": WRITES, "note": "for an installer: fetches the pinned wheels from PyPI's file "
                                                             "host, keyless, checks each by its sha256, and builds both "
                                                             "add-ons into the folder named"}}}


if __name__ == "__main__":
    sys.exit(main())
