"""patch-watch: our patches waiting on another mod gaining a feature, and whether an update brought it.

A repository lists, in `config/patch-watch.json`, each patch of its own that exists only because another mod lacks a way to say
something in data (an exclusion, a flag, an extension point). For each, the watch names that mod and the **signs** that would show
the feature arrived: a type or a field in its assemblies, or words in its XML. This command reads the mod's own files on this PC
and says, per watch, whether a sign has appeared, and whether the mod changed after the watch was last checked by a person. `mark` gives the file's text with one watch marked as read.

It only reads: the repository's file, and the other mod's files through the game's mod-list reader (any game the kit reads the mods
of). Assemblies are read through their metadata, never loaded (dotnet_metadata). A sign found is a lead to read, never a verdict.

    python -m phobos_modkit patch-watch list --root REPO
    python -m phobos_modkit patch-watch list --root REPO --json
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

from .dotnet_metadata import read_assembly_types
from .games import mod_list_adapter, mod_list_game
from .manifest import READS
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_REFUSED, EXIT_USAGE = 0, 1, 2
CONFIG = Path("config", "patch-watch.json")
SCHEMA = 1
KINDS = ("type", "field", "text")
MAX_FILES = 4000                 # files of one mod read for signs
MAX_BYTES = 8 * 1024 * 1024      # a larger file is passed over
WAITING, FOUND, UPDATED, MISSING = "waiting", "sign-found", "updated", "not-installed"
SAID = {WAITING: "Waiting", FOUND: "A sign appeared", UPDATED: "Updated since last checked", MISSING: "Not on this PC"}


class WatchError(ValueError):
    """What is wrong with a repository's patch-watch.json, in words."""


def load(root):
    """A repository's watches, checked: [] when it has no file. Raises WatchError for a file that is not one."""
    path = Path(root) / CONFIG
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as why:
        raise WatchError(f"{CONFIG.as_posix()} can't be read: {why}") from None
    if not isinstance(data, dict) or data.get("schemaVersion") != SCHEMA or not isinstance(data.get("watches"), list):
        raise WatchError(f"{CONFIG.as_posix()} must hold schemaVersion {SCHEMA} and a list of watches.")
    seen, watches = set(), []
    for one in data["watches"]:
        for key in ("id", "game", "mod", "name", "ours", "waitsFor", "checked", "signs"):
            if not one.get(key):
                raise WatchError(f"A watch lacks {key!r}: {one.get('id') or one}")
        if one["id"] in seen:
            raise WatchError(f"Two watches are called {one['id']!r}.")
        seen.add(one["id"])
        try:
            datetime.strptime(one["checked"], "%Y-%m-%d")
        except ValueError:
            raise WatchError(f"{one['id']}: checked must be a date, YYYY-MM-DD.") from None
        for sign in one["signs"]:
            if sign.get("kind") not in KINDS or not str(sign.get("contains") or "").strip():
                raise WatchError(f"{one['id']}: each sign needs a kind ({', '.join(KINDS)}) and the words it contains.")
        watches.append(one)
    return watches


def _files(folder, suffix):
    found = []
    for path in sorted(Path(folder).rglob(f"*{suffix}")):
        if len(found) >= MAX_FILES:
            break
        try:
            if path.is_file() and path.stat().st_size <= MAX_BYTES:
                found.append(path)
        except OSError:
            continue
    return found


def signs_in(folder, signs):
    """Each sign's matches in a mod's folder: [(sign, [where, ...]), ...]. Matching ignores case; a sign's `ignore` list drops matches
    that were there already when it was written."""
    folder = Path(folder)
    types = {}
    if any(s["kind"] in ("type", "field") for s in signs):
        for dll in _files(folder, ".dll"):
            try:
                for name, info in read_assembly_types(dll).items():
                    types[name] = (info, dll.name)
            except (OSError, ValueError, IndexError):
                continue
    texts = []
    if any(s["kind"] == "text" for s in signs):
        for xml in _files(folder, ".xml"):
            try:
                texts.append((xml, xml.read_text(encoding="utf-8", errors="replace").lower()))
            except OSError:
                continue
    out = []
    for sign in signs:
        words = sign["contains"].lower()
        ignore = {str(x).lower() for x in sign.get("ignore") or []}
        hits = []
        if sign["kind"] == "type":
            hits = [f"{name} ({dll})" for name, (_, dll) in types.items() if words in name.lower() and name.lower() not in ignore]
        elif sign["kind"] == "field":
            hits = [f"{name}.{f} ({dll})" for name, (info, dll) in types.items() for f in (info.get("fields") or {})
                    if words in f.lower() and f"{name}.{f}".lower() not in ignore]
        else:
            hits = [path.relative_to(folder).as_posix() for path, text in texts
                    if words in text and path.relative_to(folder).as_posix().lower() not in ignore]
        out.append((sign, sorted(hits)[:20]))
    return out


def newest(folder):
    """The newest modification time of a mod's assemblies and XML, as a UTC datetime, or None."""
    times = [p.stat().st_mtime for suffix in (".dll", ".xml") for p in _files(folder, suffix)]
    return datetime.fromtimestamp(max(times), timezone.utc) if times else None


def look(watches, environ=None, settings=None, adapters=None):
    """Each watch's state: the mod's folder, its newest change, and each sign's matches."""
    adapters = {} if adapters is None else adapters
    rows = []
    for watch in watches:
        row = {"id": watch["id"], "name": watch["name"], "mod": watch["mod"], "game": watch["game"], "ours": watch["ours"],
               "waitsFor": watch["waitsFor"], "retiresAs": watch.get("retiresAs", ""), "checked": watch["checked"],
               "state": MISSING, "folder": None, "changed": None, "signs": []}
        game = mod_list_game(watch["game"])
        if game is None:
            row["why"] = f"the tools cannot read {watch['game']}'s mods"
            rows.append(row)
            continue
        if game[0] not in adapters:
            adapters[game[0]] = mod_list_adapter(game, environ, settings)
        adapter = adapters[game[0]]
        key = adapter.key(watch["mod"])
        mod = next((m for m in adapter.installed() if adapter.key(m.id) == key and m.folder), None)
        if mod is None:
            rows.append(row)
            continue
        row["folder"] = str(mod.folder)
        changed = newest(mod.folder)
        row["changed"] = changed.date().isoformat() if changed else None
        row["signs"] = [{"kind": s["kind"], "contains": s["contains"], "found": hits} for s, hits in signs_in(mod.folder, watch["signs"])]
        if any(s["found"] for s in row["signs"]):
            row["state"] = FOUND
        elif row["changed"] and row["changed"] > watch["checked"]:
            row["state"] = UPDATED
        else:
            row["state"] = WAITING
        rows.append(row)
    return rows


def mark(text, watch_id, day, seen=None):
    """`config/patch-watch.json`'s text with one watch marked as read on `day` (YYYY-MM-DD): its `checked` moves to that day, and
    each match in `seen` (that watch's `signs` from `look`) joins its sign's `ignore` list, so the watch reads "waiting" again.
    Returns the new text, written as the kit writes JSON (two-space indent, UTF-8 kept). Raises WatchError for an unknown watch,
    a bad day, or `seen` that does not match the watch's signs."""
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except (TypeError, ValueError):
        raise WatchError("The day must be a date, YYYY-MM-DD.") from None
    try:
        data = json.loads(text)
    except ValueError as why:
        raise WatchError(f"{CONFIG.as_posix()} can't be read: {why}") from None
    watch = next((w for w in data.get("watches") or [] if isinstance(w, dict) and w.get("id") == watch_id), None)
    if watch is None:
        raise WatchError(f"No watch is called {watch_id!r}.")
    watch["checked"] = day
    for sign, one in zip(watch.get("signs") or [], seen or []):
        if (one.get("kind"), one.get("contains")) != (sign.get("kind"), sign.get("contains")):
            raise WatchError(f"{watch_id}: the signs read are not the watch's signs; read it again.")
        found = [str(f).rsplit(" (", 1)[0] for f in one.get("found") or []]
        ignore = list(sign.get("ignore") or [])
        ignore += [f for f in found if f.lower() not in {x.lower() for x in ignore}]
        if ignore:
            sign["ignore"] = ignore
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def report(rows, root):
    found = [r for r in rows if r["state"] == FOUND]
    updated = [r for r in rows if r["state"] == UPDATED]
    title = "Patch watch: a sign appeared" if found else "Patch watch"
    rep = Report(title)
    rep.lines.append(f"{len(rows)} patch(es) of {Path(root).name} wait on another mod; {len(found)} with a sign that the feature arrived, "
                     f"{len(updated)} whose mod changed since last checked.")
    rep.lines.append("A sign is a lead to read, never a verdict. Signs are read from the mod's own files on this PC.")
    if rows:
        rep.section("Watches", Table(["Mod", "Ours", "Waits for", "State", "Changed", "Checked"],
                                     [[r["name"], r["ours"], r["waitsFor"], SAID[r["state"]], r["changed"] or "", r["checked"]]
                                      for r in rows]))
    for r in found:
        rep.section(f"{r['name']}: signs", Bullets([f"{s['kind']} with \"{s['contains']}\": {', '.join(s['found'])}"
                                                    for s in r["signs"] if s["found"]]))
    return rep


def _parser():
    p = argparse.ArgumentParser(prog="patch-watch", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", required=True)
    one = sub.add_parser("list", help="each watched patch, the mod it waits on, and whether a sign of the feature appeared")
    one.add_argument("--root", required=True, help="the repository whose config/patch-watch.json lists the watches")
    one.add_argument("--settings", help="a JSON settings file with the games' paths")
    one.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    one.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    try:
        rows = look(load(args.root), environ, args.settings)
    except WatchError as why:
        rep = Report("Patch watch: the watch list can't be read")
        rep.lines.append(str(why))
        out.write((envelope_text("patch-watch", rep, redact, {"ok": False, "refusal": str(why)}) if args.json
                   else render_markdown(rep, redact)) + "\n")
        return EXIT_REFUSED
    rep = report(rows, args.root)
    out.write((envelope_text("patch-watch", rep, redact, {"watches": rows}) if args.json else render_markdown(rep, redact)) + "\n")
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS, "surface": "patch-watch",
            "question": "Which of our patches wait on another mod gaining a feature, and has an update brought it?",
            "reports": {"list": {}}}


if __name__ == "__main__":
    sys.exit(main())
