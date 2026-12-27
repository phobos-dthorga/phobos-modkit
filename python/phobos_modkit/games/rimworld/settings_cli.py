"""rimworld-settings: the player's mod settings as RimWorld saved them, now and before.

    rimworld-settings                          which mods keep settings, and files left by mods no longer active
    rimworld-settings --mod "PhobosDthorga.*"  the values of matching mods (name, package ID or folder; * and ?)
    rimworld-settings --mod X --defaults F     ... with each value beside its default, and the keys left at default
    rimworld-settings one 2023507013           one mod's values, by folder, Workshop number, package ID or file name
    rimworld-settings history [--mod X]        what changed and when, from the safe copies (docs/safe-copies.md)
    rimworld-settings between 2026-12-01 [2026-12-20]   what differs between two dates, mod by mod (default: until now)
    rimworld-settings put-back FILE --from T   what putting one file back would change; --apply does it, on the owner's word
    rimworld-settings snapshot FILE            every value now, as JSON, to compare later
    rimworld-settings compare FILE [FILE2]     what changed since a snapshot (or between two)

RimWorld writes a value only when it differs from the mod's default, so a mod's file shows what the player changed; a consumer that
knows its own mods' defaults (from their source) passes them with --defaults. A value that looks like a key or a password is hidden
unless --reveal asks for it.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import fnmatch
import json
from pathlib import Path
import re
import sys

from ... import install_checks, installs, safe_copies
from ...installs import game_running
from ...manifest import OWNER_PRESS, READS, WRITES
from ...report import Bullets, Report, Section, Table, envelope_text, home_redactor, keep, render_markdown
from ...setting_secrets import FOR_AI, shown, shown_key
from . import loading, mod_list, paths
from . import settings_history as past
from .mods import ModIndex, default_roots
from .settings import (LIST_SHOWN, SettingsError, compare, other_files, read_defaults, read_snapshot, same_value, scan, scan_hugslib,
                       snapshot)

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
VALUE_WIDTH = 100
VALUES_SHOWN = 200            # changed values one change gives in its data; the count says how many there were
LONG = 4000                   # characters of one value given in the data
DAY = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
MOMENT = re.compile(r"^\d{8}-\d{6}$")


def _parser():
    common = argparse.ArgumentParser(add_help=False)
    c = common.add_argument_group("where the game is")
    c.add_argument("--config", help="the Config folder (else RIMWORLD_CONFIG_PATH, the settings file, the default)")
    c.add_argument("--hugslib", help="HugsLib's folder (else RIMWORLD_HUGSLIB_PATH, the settings file, beside Config)")
    c.add_argument("--game", help="the RimWorld folder, to name the mods (else RIMWORLD_PATH, settings, Steam's default)")
    c.add_argument("--workshop", help="the Workshop content folder (else RIMWORLD_WORKSHOP_PATH, settings, beside the game)")
    c.add_argument("--settings", help="a JSON settings file with rimworldConfigPath, rimworldPath, workshopPath")
    o = common.add_argument_group("what to show")
    o.add_argument("--mod", action="append", default=[], metavar="PATTERN",
                   help="only mods whose name, package ID or folder matches; repeatable")
    o.add_argument("--all", action="store_true", help="show the values of every mod with a settings file")
    o.add_argument("--list", action="store_true", help="list every mod with settings and every file left behind, uncut")
    o.add_argument("--reveal", action="store_true", help="show values that look like a key or a password, hidden otherwise")
    o.add_argument("--for-ai", action="store_true", help="as an AI program is shown them: only true or false, numbers and short plain "
                                                         "words, whatever --reveal says")
    o.add_argument("--top", type=int, default=15, help="rows per table (default 15)")
    o.add_argument("--defaults", help="a defaults file (schemaVersion 1) naming each settings class's keys and defaults")
    o.add_argument("--defaults-of", action="append", default=[], metavar="REPOSITORY",
                   help="a repository whose mods' defaults and labels its own command gives (config/installs.json, settingsDefaults); repeatable")
    o.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    o.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    p = argparse.ArgumentParser(prog="rimworld-settings", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", metavar="report")
    sub.add_parser("summary", parents=[common], help="mods with settings, values of chosen mods, files left behind")
    n = sub.add_parser("one", parents=[common], help="one mod's saved values")
    n.add_argument("which", help="its folder, Workshop number, package ID or settings file name")
    h = sub.add_parser("history", parents=[common], help="what changed in the mods' settings and when, newest first, from the safe copies")
    h.add_argument("--since", metavar="DATE", help="only changes from this day on (YYYY-MM-DD)")
    b = sub.add_parser("between", parents=[common], help="what differs in the mods' settings between two dates, from the safe copies")
    b.add_argument("first", help="the earlier day (YYYY-MM-DD, its end) or a time as history gives it (YYYYMMDD-HHMMSS)")
    b.add_argument("second", nargs="?", help="the later one (default: now)")
    t = sub.add_parser("put-back", parents=[common], help="put one settings file back as it was before a time history gives")
    t.add_argument("file", help="the settings file's name, as history gives it")
    t.add_argument("--from", dest="moment", required=True, metavar="TIME", help="the time its copy was set aside (YYYYMMDD-HHMMSS), or newest for the newest copy, as history gives it")
    t.add_argument("--expect", metavar="SHA256", help="what the preview gave as `current`: refused when the file has changed since")
    t.add_argument("--apply", action="store_true", help="put it back; without it, only what would change is said")
    s = sub.add_parser("snapshot", parents=[common], help="write every value now to a JSON file")
    s.add_argument("file", help="the JSON file to write")
    k = sub.add_parser("compare", parents=[common], help="what changed since a snapshot, or between two")
    k.add_argument("before", help="a snapshot file to compare from")
    k.add_argument("after", nargs="?", help="a later snapshot file (default: the settings now)")
    return p


def _texts(found):
    texts = [found.folder.lower(), found.path.name.lower(), found.key.lower()]
    if found.mod is not None:
        texts += [found.mod.name.lower(), found.mod.package_id]
    return texts


def _matches(found, patterns):
    return any(fnmatch.fnmatchcase(t, p.lower()) for p in patterns for t in _texts(found))


def _short(value):
    if value.startswith("[") and "] " in value:
        count, items = value[1:].split("] ", 1)
        parts = items.split("; ")
        if len(parts) > LIST_SHOWN:
            return f"[{count}] " + "; ".join(parts[:LIST_SHOWN]) + f"; ... ({len(parts) - LIST_SHOWN} more)"
    return value


def _state(found):
    return "active" if found.active else "not active" if found.mod else "not installed"


# ---------------------------------------------------------------- as data

def _cut(text):
    return text if text is None or len(text) <= LONG else text[:LONG] + f"… ({len(text) - LONG} more characters)"


def _owner(mod):
    return None if mod is None else {"name": mod.name, "packageId": mod.package_id, "folder": mod.folder.name,
                                     "source": mod.source, "workshopId": mod.workshop_id or None}


def file_data(found, defaults, reveal=False, values=True):
    """One mod's settings as plain data. A hidden value is never in it, only that it is hidden."""
    known = defaults.get(found.settings_class, {}) if defaults else {}
    data = {"key": found.key, "file": found.path.name, "folder": found.folder, "label": found.label, "state": _state(found),
            "position": found.position if found.active else None, "saved": found.saved, "class": found.settings_class,
            "mod": _owner(found.mod), "likelyOwner": _owner(found.likely_owner), "problem": found.problem or None,
            "count": len(found.values), "within": "HugsLib" if found.key != found.path.name else None,
            "known": bool(known)}
    if values:
        data["values"] = []
        for key, value in found.values.items():
            text, hidden = shown(key, value, reveal)
            data["values"].append({"key": shown_key(key, reveal), "label": known.get(key, {}).get("label"), "value": _cut(text), "hidden": hidden,
                                   "default": str(known[key].get("default", "")) if key in known else None})
        data["atDefault"] = [{"key": k, "label": e.get("label"), "default": str(e.get("default", ""))} for k, e in known.items() if k not in found.values]
    return data


def change_data(key, found, rows, reveal=False, defaults=None):
    known, values = (defaults or {}).get(found.settings_class, {}), []
    for name, before, after in rows[:VALUES_SHOWN]:
        hidden = False
        pair = []
        for text in (before, after):
            text, one = shown(name, text, reveal)
            hidden = hidden or one
            pair.append(_cut(text))
        values.append({"key": shown_key(name, reveal), "label": known.get(name, {}).get("label"), "before": pair[0], "after": pair[1], "hidden": hidden})
    return {"key": key, "label": found.label, "mod": _owner(found.mod), "count": len(rows), "values": values}


# ---------------------------------------------------------------- the reports

def summary_report(files, others, args, defaults):
    report = Report("RimWorld mod settings")
    active = sorted((f for f in files if f.active), key=lambda f: f.position)
    inactive = [f for f in files if not f.active and f.mod is not None]
    gone = [f for f in files if f.mod is None]
    report.lines.append(f"{len(files)} mod settings files: {len(active)} for active mods, {len(inactive)} for installed "
                        f"mods that are not active, {len(gone)} for mods not installed.")
    report.lines.append("RimWorld writes a value only when it differs from the mod's default: a file lists what the "
                        "player changed, and a value left at its default does not appear.")
    # With mods chosen, the lists are only counted (the point is those mods' values); --list shows them uncut.
    focused = (args.mod or args.all) and not args.list
    top = None if args.list else max(1, args.top)
    if not focused:
        rows = [[f.position, f.label, f.mod.package_id, len(f.values) if not f.problem else f.problem, f.saved, f.key]
                for f in sorted(active, key=lambda f: (-len(f.values), f.position))]
        report.section("Active mods with settings, most values first",
                       Table(["#", "Mod", "Package ID", "Values set", "Saved", "File"], rows[:top], total=len(rows),
                             more="add --list to see every one"))
        left = [[f.key, _left_why(f), f.saved] for f in sorted(inactive + gone, key=lambda f: f.saved, reverse=True)]
        if left:
            report.section("Files left by mods not active, newest first",
                           Table(["File", "Why", "Saved"], left[:top], total=len(left), more="add --list to see every one"),
                           "The game never deletes these; they do no harm. A mod merged into another or renamed leaves one.")
    chosen = files if args.all else [f for f in files if args.mod and _matches(f, args.mod)]
    if args.mod and not chosen:
        report.lines.append(f"No settings file matches {', '.join(args.mod)}: those mods' settings are all at default, "
                            "or the pattern names no mod.")
    for found in sorted(chosen, key=lambda f: (not f.active, f.position, f.key.lower())):
        report.sections.append(mod_section(found, defaults, args.reveal))
    if others:
        named = [name for name, _ in others]
        report.lines.append(f"{len(others)} other files in Config are not mod settings in this format "
                            f"({', '.join(named[:6])}{', ...' if len(others) > 6 else ''}).")
        theirs = [name for name, what in others if what.startswith("a mod's own file")]
        if theirs:
            report.lines.append(f"Of those, a mod's own, in a shape of its own: {', '.join(theirs)}.")
    return report


def _left_why(found):
    if found.mod is not None:
        return "installed, not active"
    if found.key != found.path.name:
        return "no one installed mod fits the name HugsLib knows it by"
    if found.likely_owner is not None:
        return f"no installed mod has this folder; likely {found.likely_owner.name} now ({found.likely_owner.folder.name})"
    return "no installed mod has this folder"


def mod_section(found, defaults, reveal=False):
    known = defaults.get(found.settings_class, {}) if defaults else {}
    heading = f"{found.label} ({_state(found)}; {found.key})"
    blocks = []
    if found.problem:
        return Section(heading, [found.problem])
    if found.settings_class:
        blocks.append(f"Settings class {found.settings_class}.")
    rows = []
    for key, value in found.values.items():
        text, _ = shown(key, value, reveal)
        row = [shown_key(key, reveal), _short(text)]
        if known:
            entry = known.get(key)
            if entry is None:
                row.append("not read by this version")
            elif same_value(value, entry.get("default", "")):
                row.append("= default (written anyway)")
            else:
                row.append(str(entry.get("default", "")))
        rows.append(row)
    headers = ["Key", "Value"] + (["Default"] if known else [])
    blocks.append(Table(headers, rows, widths={1: VALUE_WIDTH}) if rows else "Every value is at its default.")
    if known:
        at_default = [f"{k} = {e.get('default', '')}" for k, e in known.items() if k not in found.values]
        if at_default:
            blocks.append(Bullets([f"At default, so not in the file: {'; '.join(at_default)}"]))
        disagree = [f"{k}: field starts at {e['initial']}, but a missing key loads as {e.get('default', '')}"
                    for k, e in known.items() if "initial" in e and not same_value(str(e["initial"]), e.get("default", ""))]
        if disagree:
            blocks.append(Bullets(["Defaults that disagree (a new player and one upgrading get different values): "
                                   + "; ".join(disagree)]))
    return Section(heading, blocks)


def one_report(files, which, defaults, reveal):
    """(report, data) of the settings one mod keeps: all its files, and its part of HugsLib's."""
    wanted = which.lower()
    chosen = [f for f in files if wanted in _texts(f) or (f.mod is not None and wanted == f.mod.workshop_id)]
    report = Report(f"RimWorld mod settings: {chosen[0].label if chosen else which}")
    if not chosen:
        report.lines.append("No settings saved: every one is at its default, or the game has not saved this mod's yet.")
    for found in chosen:
        report.sections.append(mod_section(found, defaults, reveal))
    return report, {"which": which, "files": [file_data(f, defaults, reveal) for f in chosen]}


def compare_report(rows, before, after, reveal=False):
    report = Report("RimWorld mod settings: changes")
    report.lines.append(f"{len(rows)} differences between {before} and {after}." if rows else
                        f"No differences between {before} and {after}.")
    if rows:
        report.section("Changes", Table(["File", "Mod", "Key", "Before", "After"],
                                        [[f, m, k, _short(shown(k, str(a), reveal)[0]), _short(shown(k, str(b), reveal)[0])]
                                         for f, m, k, a, b in rows], widths={3: 60, 4: 60}))
    return report


LIMITS = ("A time is when the safe copies found the file changed and set the older one aside, not when it was changed in the game. A "
          "change made and undone between two runs is never seen.")


def _when(stamp):
    return datetime.strptime(stamp, past.STAMP).strftime("%Y-%m-%d %H:%M") if stamp else "now"


class Reader:
    """The settings files now, each with its mod, for naming what the copies hold too."""

    def __init__(self, files, installed, defaults=None):
        self.defaults = defaults
        self.files = {f.key: f for f in files}
        self.by_folder = {mod.folder.name: mod for mod in installed}

    def named(self, key, found):
        """A content read from a copy, with the mod its file belongs to now."""
        now = self.files.get(key)
        found.mod = now.mod if now is not None else self.by_folder.get(found.folder)
        return found


def history_report(history, reader, args):
    """(report, data): each change found, newest first, with the time the older content can be put back from."""
    changes = []
    since = _moment(args.since, start=True) if args.since else None
    for of_set, name in history.names():
        if not history.changed(of_set, name):
            continue
        versions = history.versions(of_set, name)
        for before, after in zip(versions, versions[1:]):
            if since and before.until < since:
                continue
            mods = [change_data(key, reader.named(key, found), rows, args.reveal, reader.defaults)
                    for key, found, rows in past.differences(of_set, name, before, after, reader.by_folder)
                    if not args.mod or _matches(reader.named(key, found), args.mod)]
            if mods:
                changes.append({"at": before.until, "file": name, "set": of_set, "gone": after.data is None, "from": before.until
                                if _set_aside(history, of_set, name, before.until) else safe_copies.NEWEST,
                                "written": after.written.isoformat(timespec="seconds") if after.written else None, "mods": mods})
    changes.sort(key=lambda c: (c["at"], c["file"]), reverse=True)
    report = Report("RimWorld mod settings: what changed, and when", [f"{len(changes)} changes. {LIMITS}"])
    rows = [[_when(c["at"]), m["label"], v["key"], _said(v["before"]), "(file gone)" if c["gone"] else _said(v["after"])]
            for c in changes for m in c["mods"] for v in m["values"]]
    if rows:
        top = None if args.list else max(1, args.top)
        report.section("Changes, newest first", Table(["When", "Mod", "Key", "Before", "After"], rows[:top], total=len(rows),
                                                      more="add --list to see every one", widths={3: 60, 4: 60}))
    return report, {"changes": changes, "limits": LIMITS}


def _set_aside(history, of_set, name, moment):
    """Whether a content is held in the copies' earlier folder, not only as the newest copy, which the next run sets aside."""
    return moment in history.moments.get(f"{past.GAME}/{of_set}/{name}", [])


def _said(value):
    return "(default)" if value is None else _short(value)


def _moment(text, start=False):
    """A day (its end, or its start) or a time as the copies name it."""
    if MOMENT.match(text):
        return text
    if day := DAY.match(text):
        return "".join(day.groups()) + ("-000000" if start else "-235959")
    raise SettingsError(f"{text!r} is not a day (YYYY-MM-DD) or a time as history gives it (YYYYMMDD-HHMMSS)")


def between_report(history, reader, args):
    first, second = _moment(args.first), _moment(args.second) if args.second else None
    if second and second < first:
        raise SettingsError("the first date must be the earlier one")
    mods, unknown = [], []
    for of_set, name in history.names():
        if not history.changed(of_set, name):
            continue
        versions = history.versions(of_set, name)
        before = past.content_at(versions, first)
        after = past.content_at(versions, second) if second else versions[-1]
        if before is None:
            unknown.append(name)
            continue
        if after is None or before.data == after.data:
            continue
        for key, found, rows in past.differences(of_set, name, before, after, reader.by_folder):
            if not args.mod or _matches(reader.named(key, found), args.mod):
                mods.append({**change_data(key, reader.named(key, found), rows, args.reveal, reader.defaults), "file": name, "gone": after.data is None})
    mods.sort(key=lambda m: m["label"].lower())
    told = f"{_when(first)} and {_when(second)}"
    report = Report("RimWorld mod settings: between two dates", [f"{len(mods)} mods differ between {told}. {LIMITS}"])
    if unknown:
        report.lines.append(f"No copy reaches back to {_when(first)} for {len(unknown)} files written since; what they held then is "
                            "not known.")
    rows = [[m["label"], v["key"], _said(v["before"]), _said(v["after"])] for m in mods for v in m["values"]]
    if rows:
        top = None if args.list else max(1, args.top)
        report.section("Differences", Table(["Mod", "Key", "Before", "After"], rows[:top], total=len(rows),
                                            more="add --list to see every one", widths={2: 60, 3: 60}))
    return report, {"first": first, "second": second, "mods": mods, "unknown": unknown, "limits": LIMITS}


def _defaults(args):
    """({settings class: its keys}, [why a repository's could not be read]) from --defaults and every --defaults-of."""
    found, notes = read_defaults(args.defaults) if args.defaults else {}, []
    for root in args.defaults_of:
        try:
            classes, why = install_checks.settings_defaults(root, installs.load_config(root))
        except installs.InstallsError as error:
            classes, why = None, str(error)
        if classes is None:
            notes.append(f"{Path(root).name}: {why}")
        else:
            found = {**found, **classes}
    return found, notes


def _busy():
    return "RimWorld is running, and writes its settings again as it closes" if game_running(mod_list.PROCESSES) else None


def put_back_report(history, reader, args, environ, settings_file):
    """(report, data): what one file would hold again, or, with --apply, holds again."""
    found = [(s, n) for s, n in history.names() if n.lower() == args.file.lower()]
    if len(found) != 1:
        raise SettingsError(f"{args.file} is not a mod settings file the safe copies hold")
    if args.moment != safe_copies.NEWEST and not MOMENT.match(args.moment):
        raise SettingsError(f"{args.moment!r} is not a time as history gives it (YYYYMMDD-HHMMSS, or newest)")
    of_set, name = found[0]
    key, target = f"{past.GAME}/{of_set}/{name}", history.live[of_set] / name
    held = safe_copies.earlier_file(history.folder, key, args.moment)
    then = past.Version(args.moment, path=held, data=safe_copies.packed.read_bytes(held))
    now = past.Version(path=target, data=target.read_bytes() if target.is_file() else None)
    if not past.values_of(of_set, name, then, reader.by_folder):
        raise SettingsError(f"the copy of {name} set aside at {args.moment} does not read as mod settings, so it is not put back")
    mods = [change_data(k, reader.named(k, one), rows, args.reveal, reader.defaults)
            for k, one, rows in past.differences(of_set, name, now, then, reader.by_folder)]
    done = safe_copies.put_back_file(key, args.moment, target, environ, settings_file, args.apply, args.expect, _busy)
    then_said = "at the last safe copy" if args.moment == safe_copies.NEWEST else f"before {_when(args.moment)}"
    title = "put back" if done["applied"] else "putting a file back"
    report = Report(f"RimWorld mod settings: {title}")
    if done["same"]:
        report.lines.append(f"{name} already holds what it held {then_said}: nothing to change.")
    elif done["applied"]:
        report.lines.append(f"{name} is as it was {then_said}."
                            + (f" What it held is kept, and can be put back from {done['kept']}." if done["kept"] else ""))
    else:
        report.lines.append(f"{name} would be as it was {then_said}. Nothing was changed; --apply does it.")
        if done["whyNot"]:
            report.lines.append(f"Not now: {done['whyNot']}.")
    if of_set == past.HUGSLIB_SET:
        report.lines.append("This one file holds the settings of every mod built on HugsLib: they all go back together.")
    rows = [[m["label"], v["key"], _said(v["before"]), _said(v["after"])] for m in mods for v in m["values"]]
    if rows:
        report.section("Values", Table(["Mod", "Key", "Now" if not done["applied"] else "It held", "Then"], rows,
                                       widths={2: 60, 3: 60}))
    return report, {"ok": True, **done, "mods": mods}


def _hidden(data):
    """How many values an answer says are hidden."""
    if isinstance(data, dict):
        return int(data.get("hidden") is True) + sum(_hidden(one) for one in data.values())
    return sum(_hidden(one) for one in data) if isinstance(data, list) else 0


def main(argv=None, settings_file=None, environ=None, out=None):
    out = out or sys.stdout
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or (argv[0].startswith("-") and argv[0] not in ("-h", "--help")):
        argv.insert(0, "summary")
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    settings_file = args.settings or settings_file
    if args.for_ai:
        args.reveal = FOR_AI
    redact, data = keep if args.no_redact else home_redactor(), None
    try:
        config = paths.config_path(args.config, environ, settings_file)
        hugslib = paths.hugslib_path(args.hugslib, environ, settings_file, config)
        game = paths.game_path(args.game, environ, settings_file)
        workshop = paths.workshop_path(game, args.workshop, environ, settings_file) if game else None
        index = ModIndex.scan(default_roots(game, workshop), assemblies=False)
        mods_config = Path(config) / "ModsConfig.xml"
        active = loading.resolve_active(index.mods, loading.read_mods_config(mods_config)[2]) if mods_config.is_file() else []
        files, names = scan(config, index.mods, active)
        files += scan_hugslib(hugslib, index.mods, active)
        others = other_files(names)
        defaults, notes = _defaults(args)
        if args.report == "snapshot":
            Path(args.file).write_text(json.dumps(snapshot(files), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            report = Report("RimWorld mod settings: snapshot", [f"Wrote {len(files)} files' values to {args.file}. It holds every value, "
                                                                "hidden ones too: keep it to yourself."])
        elif args.report == "compare":
            before = read_snapshot(args.before)
            after = read_snapshot(args.after) if args.after else snapshot(files)
            report = compare_report(compare(before, after), args.before, args.after or "now", args.reveal)
        elif args.report == "one":
            report, data = one_report(files, args.which, defaults, args.reveal)
        elif args.report in ("history", "between", "put-back"):
            history, reader = past.History(config, hugslib, environ, settings_file), Reader(files, index.mods, defaults)
            report, data = (put_back_report(history, reader, args, environ, settings_file) if args.report == "put-back" else
                            {"history": history_report, "between": between_report}[args.report](history, reader, args))
        else:
            report = summary_report(files, others, args, defaults)
            data = {"files": [file_data(f, defaults, args.reveal, args.all or (bool(args.mod) and _matches(f, args.mod))) for f in files],
                    "others": [{"name": name, "what": what} for name, what in others]}
        report.lines += notes
        if args.for_ai:
            hidden = _hidden(data)
            report.lines.append(f"{hidden} values are hidden here: an AI program is shown only true or false, numbers and short plain words. "
                                "The player can see the rest in D'thorga Companion, under Settings in play.")
            if isinstance(data, dict):
                data["hiddenCount"] = hidden
        if data is not None and args.defaults_of:
            data["notes"] = notes
        code = EXIT_OK
    except (SettingsError, past.HistoryError, safe_copies.SafeCopiesError) as error:
        report, code = Report("rimworld-settings: error", [str(error)]), EXIT_FAILED
        data = {"ok": False, "refusal": str(error)}
    print(envelope_text("rimworld-settings", report, redact, data) if args.json
          else render_markdown(report, redact), file=out)
    return code


# offered False: a mod may save a key or a password, and the name alone does not always say so. The reports server offers these only when
# started with --mod-settings, and then adds --for-ai to every call (1.341.0; the owner's card of 23 Dec 2026, "Offered, with marked values
# hidden"). It is a key of its own beside `offered`, so an older kit, which knows only that one, keeps them back.
MANIFEST = {"game": "rimworld", "parser": _parser, "effect": READS, "surface": "settings-in-play", "offered": False,
            "offeredWith": {"flag": "mod-settings", "adds": ["--for-ai"],
                            "hides": ["--reveal", "--config", "--hugslib", "--game", "--workshop", "--settings", "--defaults", "--defaults-of"]},
            "reports": {"summary": {"question": "What settings am I playing with?"},
                        "one": {"question": "What settings does one mod keep?"},
                        "history": {"question": "Which mod settings changed, and when?"},
                        "between": {"question": "Which mod settings differ between two dates?"},
                        "compare": {"offeredWith": None},           # it reads files the caller names
                        "put-back": {"effect": OWNER_PRESS, "when": "--apply", "surface": "settings-in-play",
                                     "note": "puts one file back from the safe copies and keeps the one it replaces; never an agent"},
                        "snapshot": {"effect": WRITES, "note": "writes the snapshot file you name"}}}
