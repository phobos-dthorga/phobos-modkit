"""game-tools: a game's own tools as a package apart from the kit (1.169.0).

    game-tools split --out FOLDER                                   the plain kit, its tools and each game's package, for an installer
    game-tools pack GAME --tools BUNDLE --for-kit FOLDER --out FOLDER   one package, checked with each older kit named
    game-tools check FILE --with-kit FOLDER                         whether a package works with a kit of another version
    game-tools sign FILE --sign KEYFILE                             signs one, so it may update by itself
    game-tools publish FILE --into FOLDER                           puts a signed one on the public list's folder
    game-tools fetch GAME VERSION --source OWNER/REPO               one the public list names, into the kit's cache
    game-tools release FILE --source OWNER/REPO --tag vX.Y.Z --sha256 HASH --bytes N    the one a Companion release came with

D'thorga Companion's installer carries the plain kit and fetches a game's tools when they are wanted. A package names the kits it was
checked with, and joins no other. Signing asks for the key's password in Tauri's own signer; nothing here sees it. `publish` writes only
the folder named, and sends nothing.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time

from . import cache as derived
from . import game_packages, game_tools, github
from .dotnet_tools import ToolBuildError
from .manifest import ONLINE, OWNER_ONLY, READS, RUNS, WRITES
from .native import ToolMissing
from .plugins import public_list
from .plugins.form import Refused
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3
KEPT = "game-tools"         # fetched packages, in the kit's cache, each named by its hash
OWN = game_packages.GAMES.parent


def _parser():
    p = argparse.ArgumentParser(prog="game-tools", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("split", help="cuts this kit for an installer: the plain kit, its tools, and each game's own package")
    s.add_argument("--out", required=True, help="the folder to fill (a full path): kit/, tools/ and packages/")
    s.add_argument("--tools", help="ready-built tools to use (a `programs bundle` folder); without it they are built")
    k = sub.add_parser("pack", help="makes one game's package from this kit, checked with each other kit named")
    k.add_argument("game", help="the game's folder in the kit, such as rimworld")
    k.add_argument("--tools", required=True, help="the ready-built tools (a `programs bundle` folder)")
    k.add_argument("--for-kit", action="append", default=[], metavar="FOLDER",
                   help="another kit's repository it must work with, at the version an installed Companion carries (repeatable)")
    k.add_argument("--out", default=".", help="where the file goes (default: the folder you are in)")
    c = sub.add_parser("check", help="whether a package works with a kit: its modules, its commands, and the kit's tests of the game")
    c.add_argument("file", help="the package")
    c.add_argument("--with-kit", required=True, metavar="FOLDER", help="the kit's repository, whole, at that version")
    g = sub.add_parser("sign", help="signs a package, so that a Companion takes it from the public list by itself")
    g.add_argument("file", help="the package; it is written again, signed")
    g.add_argument("--sign", metavar="KEYFILE", required=True, help="the private key file; the signer asks for its password")
    g.add_argument("--signer", help="Tauri's tauri.js, or its program (default: tauri on the path)")
    u = sub.add_parser("publish", help="puts a signed package into a public list's folder, in place of an older one it replaces")
    u.add_argument("file", help="the signed package")
    u.add_argument("--into", required=True, help="the list's folder (the repository's plugins/)")
    f = sub.add_parser("fetch", help="fetches a package the public list names, checked against it, into the kit's cache")
    f.add_argument("game", help="the game, as the list says")
    f.add_argument("version", help="its version, as the list says")
    r = sub.add_parser("release", help="fetches the package a release came with, held to its size and hash, into the kit's cache")
    r.add_argument("file", help="the file's name on the release")
    r.add_argument("--tag", required=True, help="the release's tag, such as v1.0.0")
    r.add_argument("--sha256", required=True, help="the hash it must have")
    r.add_argument("--bytes", type=int, required=True, help="the size it must have")
    for parser in (f, r):
        parser.add_argument("--source", required=True, help="OWNER/REPO; for the list, then :FOLDER when it isn't in plugins/")
        parser.add_argument("--cache", help="the kit's cache folder (default: the setting, then the temporary folder)")
    f.add_argument("--refresh", action="store_true", help="ask GitHub for the list again even when the last answer is under a day old")
    for parser in sub.choices.values():
        parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def _megabytes(size):
    return f"{size / 1024 / 1024:.1f} MB"


# ---- Each report: (report, data) ----

def _split(args):
    if not Path(args.out).is_absolute():
        raise Refused("--out must be a full path")
    said, gone = game_tools.installer(args.out, args.tools)
    report = Report(f"Cut kit {said['kit']} for an installer", [f"In {args.out}; {len(gone)} files are left out of the plain kit."])
    report.section("Apart", Table(["Game", "File", "Size"], [[one["name"], one["file"], _megabytes(one["bytes"])]
                                                             for one in said["packages"]]))
    return report, {**said, "folder": str(args.out), "left": gone}


def _package(repository):
    folder = Path(repository) / "python" / game_tools.PACKAGE
    if not folder.is_dir():
        raise Refused(f"{repository} is not the kit's repository: it has no python/{game_tools.PACKAGE}")
    return folder


def _tried(made, repository):
    version, wrong, tests = game_tools.check(made, _package(repository), OWN.parents[1])
    return version, wrong, tests


def _pack(args):
    made = game_tools.make(OWN, args.tools, args.game, [])
    said, wrong = [], []
    for repository in [OWN.parents[1], *args.for_kit]:
        version, found, tests = _tried(made, repository)
        wrong += [f"with kit {version}: {one}" for one in found]
        said.append([version, str(tests)])
    if wrong:
        raise Refused("it was not made. " + "; ".join(wrong))
    made = game_tools.make(OWN, args.tools, args.game, [version for version, _ in said])
    target = game_tools.written(made, args.out)
    report = Report(f"Packed {made.pack['name']}'s tools {made.pack['version']}", [
        f"{target.resolve()} ({_megabytes(target.stat().st_size)}).", "Not signed: House D'thorga's key is the owner's alone."])
    report.section("Works with", Table(["Kit", "Test files run"], said))
    return report, {"file": str(target.resolve()), "version": made.pack["version"], "kits": made.pack["kits"]}


def _check(args):
    made = game_tools.read(args.file)
    version, wrong, tests = _tried(made, args.with_kit)
    title = f"{made.pack['name']}'s tools {made.pack['version']}"
    report = Report(f"{title} work with kit {version}" if not wrong else f"{title} don't work with kit {version}",
                    [f"{tests} of the kit's test files about the game ran on the pair."])
    if wrong:
        report.section("What is wrong", Bullets(wrong))
    return report, {"works": not wrong, "kit": version, "wrong": wrong, "tests": tests}


def _sign(args):
    target = game_tools.sign(args.file, args.sign, args.signer)
    return Report("Signed", [str(target.resolve())]), {"file": str(target.resolve())}


def _publish(args):
    entry, place = game_tools.publish(args.file, args.into)
    return Report(f"On the list: {entry['name']}'s tools {entry['version']}", [
        f"{place.resolve()} and {entry['file']} are written. Commit and push them, and each Companion that uses them has them within "
        "about a day."]), {"entry": entry}


def _fetch(args, reader, cache):
    target = game_tools.from_list(reader, args.source, args.game, args.version, cache)
    return Report(f"Fetched {args.game}'s tools {args.version}", [str(target)]), {"file": str(target)}


def _release(args, reader, cache):
    target = game_tools.from_release(reader, args.source, args.tag, args.file, args.bytes, args.sha256, cache)
    return Report(f"Fetched {args.file}", [str(target)]), {"file": str(target)}


REPORTS = {"split": _split, "pack": _pack, "check": _check, "sign": _sign, "publish": _publish}
FROM_GITHUB = {"fetch": _fetch, "release": _release}


def main(argv=None, out=None, environ=None, get=None, clock=time.time, settings_file=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    try:
        if args.report in FROM_GITHUB:
            reader = public_list.client(derived.folder(github.CACHE_FOLDER, args.cache, environ, settings_file), get, clock,
                                        getattr(args, "refresh", False))
            report, data = FROM_GITHUB[args.report](args, reader, derived.folder(KEPT, args.cache, environ, settings_file))
        else:
            report, data = REPORTS[args.report](args)
    except (Refused, OSError, ToolMissing, ToolBuildError) as problem:
        report, data = Report("Refused", [str(problem)]), {"ok": False, "refusal": str(problem)}
        out.write((envelope_text("game-tools", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
        return EXIT_REFUSED
    out.write((envelope_text("game-tools", report, redact, {"ok": True, **data}) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"split": {"effect": WRITES, "note": "builds the kit's tools and fills the folder named"},
                        "pack": {"effect": WRITES, "note": "runs the kit's own tests on each pair, then writes one file"},
                        "check": {"effect": RUNS, "note": "runs the kit's own tests on the pair, in a temporary folder"},
                        "sign": {"effect": OWNER_ONLY, "note": "signs with House D'thorga's key, which is the owner's alone"},
                        "publish": {"effect": WRITES, "note": "writes the list and its copy of the package in the folder named; sends nothing"},
                        "fetch": {"effect": ONLINE, "note": "GitHub's raw files, keyless; keeps the package in the kit's cache"},
                        "release": {"effect": ONLINE, "note": "GitHub's release files, keyless; keeps the package in the kit's cache"}}}
