"""known: what is known about a test row, a version, a fault in the log or a mod, joined from the tools that hold each part (1.394.0).

    known rows --root REPO                    the one line of every test row that has one
    known rows --root REPO --id 980           everything about one row
    known versions --root REPO                the one line of each changelog's versions
    known versions --root REPO --changelog PATH --version 1.2.0 [--entry "its opening words"]
    known faults --game GAME [--root REPO]    the one line of every error in the newest log
    known faults --game GAME --root REPO --signature ID
    known mods --game GAME [--root REPO]      the one line of each mod in the mod list that has something to say
    known mods --game GAME --root REPO --mod PACKAGE

Each statement says how sure it is: exact, by time, by name, or "can't tell" and why. "By time" says what came first, never what did it.
A page of lines joins only what is quick; following code through git and reading recordings wait for the one thing named. It holds no
facts of its own, and only reads (docs/known.md).
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

from . import changes, games, history, known_faults, known_mods, known_rows, known_versions, mod_runs, products, testpass
from .known import SURE_WORDS, iso
from .manifest import READS
from .progress import Progress
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
TITLES = {"rows": "test row", "versions": "version", "faults": "error", "mods": "mod"}


class KnownError(ValueError):
    """A question this command cannot answer, with the reason in words."""


def _parser():
    p = argparse.ArgumentParser(prog="known", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", required=True)

    def common(s, top=40):
        s.add_argument("--settings", help="a JSON settings file naming paths")
        s.add_argument("--top", type=int, default=top, help=f"rows to list (default {top}); the JSON holds them all")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    s = sub.add_parser("rows", help="a repository's test rows: can I test it now, has its code changed since my verdict")
    s.add_argument("--root", help="the repository (default: the current folder)")
    s.add_argument("--id", help="one row, by its number: everything about it")
    common(s)
    s = sub.add_parser("versions", help="a repository's versions: in my game, tested, what came with it")
    s.add_argument("--root", help="the repository (default: the current folder)")
    s.add_argument("--changelog", help="with --version: the changelog, as a path in the repository")
    s.add_argument("--version", help="one version: everything about it")
    s.add_argument("--entry", help="with --version: one entry of it, by its opening words")
    s.add_argument("--newest", type=int, default=60, help="only each changelog's newest N versions, 0 for all (default 60)")
    common(s)
    s = sub.add_parser("faults", help="the newest log's errors: when each was first noted, what changed just before")
    s.add_argument("--game", required=True, help="the game, as the kit knows it (rimworld)")
    s.add_argument("--root", action="append", default=[], help="a repository of ours, for its code and patches (repeatable)")
    s.add_argument("--signature", help="one error or warning, by its ID in the log report: everything about it")
    common(s)
    s = sub.add_parser("mods", help="the mod list: whose last update changed what we patch, whom the last errors name")
    s.add_argument("--game", required=True, help="the game, as the kit knows it (rimworld)")
    s.add_argument("--root", action="append", default=[], help="a repository of ours, for what it patches (repeatable)")
    s.add_argument("--mod", help="one mod, by its package ID: everything about it")
    common(s)
    return p


def _runs(game, environ, settings):
    """The game's finished runs, oldest first."""
    row = games.mod_list_game(game) if game else None
    found = mod_runs.load_runs(mod_runs.runs_file(row[0], environ, settings)) if row else {}
    return sorted(found.values(), key=lambda run: run.get("started", ""))


def _adapter(game, needs):
    """The game's side of `known`, or a sentence on what a game without one lacks."""
    adapter = games.known_adapter(game)
    if adapter is None or not hasattr(adapter, needs):
        return None, (f"{game} has no reader of its own records yet, so nothing can be said here. A next game needs a `known` module beside "
                      "its adapter (docs/known.md).")
    return adapter, ""


def rows(args, environ, now):
    root = Path(args.root or ".").resolve()
    config = testpass.load_config(root)
    account = known_rows.accounts(root, config, environ, args.settings, now)
    installed = known_rows.by_name(root, products.installed(root, args.settings, environ))
    data = {"repository": root.name, "game": config.get("game"), "read": account["read"]}
    if not args.id:
        found = known_rows.lines(account["rows"], installed, account["read"])
        return {**data, "things": [{"id": i, "title": account["rows"][i]["title"], "line": line.short()} for i, line in found.items()],
                "limits": ["Whether a row's code changed since your verdict is worked out only for the one row named."]}, None
    if args.id not in account["rows"]:
        raise KnownError(f"{config['doc']} has no row {args.id}.")
    adapter = games.known_adapter(config.get("game"))
    log = adapter.last_log(environ, args.settings) if hasattr(adapter, "last_log") else None
    one = account["rows"][args.id]
    found = known_rows.focus(root, config, args.id, one, installed, log, environ, args.settings, account["read"])
    return {**data, "thing": {"id": args.id, "title": one["title"]}}, found


def versions(args, environ, now):
    root = Path(args.root or ".").resolve()
    try:
        config = testpass.load_config(root)
        account = known_rows.accounts(root, config, environ, args.settings, now)
    except testpass.TestPassError:                 # a repository with no test list still has versions
        config, account = {}, {"read": iso(now), "rows": {}}
    installed = products.installed(root, args.settings, environ)
    runs = _runs(config.get("game"), environ, args.settings)
    data = {"repository": root.name, "game": config.get("game"), "read": account["read"]}
    if not args.version:
        found = known_versions.lines(root, account["rows"], installed, runs, account["read"], args.newest)
        limits = [f"Only each changelog's newest {args.newest:,} versions have their line here."] if args.newest else []
        return {**data, "things": [{"changelog": c, "version": v, "line": line.short()} for c, v, line in found], "limits": limits}, None
    if not args.changelog:
        raise KnownError("--version needs --changelog, the changelog's path in the repository.")
    adapter = games.known_adapter(config.get("game"))
    recordings = adapter.recordings(environ, args.settings) if hasattr(adapter, "recordings") else None
    found = known_versions.focus(root, args.changelog.replace("\\", "/"), args.version, args.entry, account["rows"], installed, runs, recordings,
                                 environ, args.settings, account["read"])
    path = args.changelog.replace("\\", "/")
    product = next((p.name for p in products.load_or_none(root) if p.changelog == path), path)
    return {**data, "thing": {"changelog": path, "version": args.version, "entry": args.entry, "title": f"{product} {args.version}"}}, found


def _roots(args):
    return [Path(root).resolve() for root in args.root if Path(root).is_dir()]


def faults(args, environ, now):
    adapter, why = _adapter(args.game, "last_log")
    data = {"game": args.game, "read": iso(now)}
    if adapter is None:
        return {**data, "supported": False, "things": [], "limits": [why]}, None
    log = adapter.last_log(environ, args.settings)
    if log is None:
        return {**data, "supported": True, "things": [], "limits": ["There is no log of this game yet."]}, None
    runs, facts = _runs(args.game, environ, args.settings), history.read_log(args.game, environ, args.settings)
    data["read"] = log["read"]
    if not args.signature:
        found = known_faults.lines(log, runs, facts, log["read"])
        titles = {g["id"]: g["message"][:200] for g in log["groups"]}
        return {**data, "supported": True, "things": [{"id": i, "title": titles[i], "line": line.short()} for i, line in found.items()],
                "limits": ["Only errors are followed from run to run, never warnings.",
                           f"Each run keeps at most {mod_runs.NEW_SHOWN} new errors, and only runs that both loaded a save, or both did not, "
                           "are compared."]}, None
    group = next((g for g in log["groups"] if g["id"] == args.signature), None)
    if group is None:
        raise KnownError(f"The newest log has no error or warning {args.signature}.")
    found = known_faults.focus(group, log, runs, facts, _roots(args), adapter, environ, args.settings, log["read"])
    return {**data, "supported": True, "thing": {"id": group["id"], "title": group["message"][:200]}}, found


def mods(args, environ, now):
    adapter, why = _adapter(args.game, "touched")
    read = iso(now)
    data = {"game": args.game, "read": read}
    if adapter is None:
        return {**data, "supported": False, "things": [], "limits": [why]}, None
    roots, runs = _roots(args), _runs(args.game, environ, args.settings)
    targets = known_mods.our_targets(roots, environ, args.settings)
    answer, why = (adapter.touched(list(targets), environ, args.settings, now) if targets
                   else ({"mods": {}, "compared": []}, "no repository given patches anything"))
    if not args.mod:
        found = known_mods.lines(answer, why, runs, read)
        limits = ["A mod with nothing to say has no line.", *([f"What updates changed could not be told: {why}."] if why else [])]
        return {**data, "supported": True, "things": [{"id": i, "line": line.short()} for i, line in sorted(found.items())], "limits": limits}, None
    identity = adapter.key(args.mod)
    mod = adapter.mods_by_id(environ, args.settings).get(identity, {}) if hasattr(adapter, "mods_by_id") else {}
    found = known_mods.focus(identity, adapter, targets, answer, why, runs, roots, environ, args.settings, read)
    return {**data, "supported": True, "thing": {"id": identity, "title": mod.get("name") or identity}}, found


def _report(name, data, statements):
    if statements is not None:
        thing = data["thing"]
        title = ": ".join(v for v in (thing["title"], thing.get("entry")) if v)
        report = Report(f"Known about {TITLES[name]} {thing.get('id') or ''}".strip() + f": {title}")
        report.section("Statements", Table(["", "What is known", "How sure", "From", "Read"],
                                           [["**line**" if s.line else "", s.words, SURE_WORDS[s.sure] or "exact", s.source, s.read]
                                            for s in statements]))
        return report
    things = data["things"]
    report = Report(f"Known: {len(things):,} {TITLES[name]}{'' if len(things) == 1 else 's'} with something to say")
    return report


def main(argv=None, environ=None, out=None, now=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    Progress(environ)("Joining what is known")
    try:
        data, statements = {"rows": rows, "versions": versions, "faults": faults, "mods": mods}[args.report](args, environ, now)
    except (KnownError, testpass.TestPassError, changes.ChangesError) as error:
        print(redact(str(error)), file=sys.stderr)
        return EXIT_USAGE
    report = _report(args.report, data, statements)
    if statements is not None:
        data["statements"] = [s.data() for s in statements]
    elif data["things"]:
        named = [[t.get("id") or f"{t['changelog']} {t['version']}", t["line"]["words"], SURE_WORDS[t["line"]["sure"]] or "exact"]
                 for t in data["things"]]
        report.section("Lines", Table([TITLES[args.report].capitalize(), "What matters most", "How sure"], named[:args.top], total=len(named)))
    if data.get("limits"):
        report.section("Limits", Bullets(data["limits"]))
    out.write((envelope_text("known", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"rows": {"question": "Can I test this row now, and has its code changed since my verdict?", "surface": "known"},
                        "versions": {"question": "Is this version in my game and tested, and what came with it?", "surface": "known"},
                        "faults": {"question": "When was this error first noted, and what changed just before?", "surface": "known"},
                        "mods": {"question": "Which mods' last update changed what we patch, and whom do the last errors name?",
                                 "surface": "known"}}}
