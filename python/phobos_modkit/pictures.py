"""pictures: whether the pictures a game takes of a repository's own screens are older than the code that draws them (1.186.0).

    pictures list --root REPO [--set NAME]   each set of pictures: fresh, stale, never taken, or with pictures missing
    pictures list --root REPO --gate         one line per set that is not fresh, exit 1 when there is one (an advisory gate step)

A repository lists its sets in `config/pictures.json`: for each, the folder its pictures live in, the source paths whose changes
make them stale, and how to take them again. The game takes the pictures itself (in phobos-rimworld, the UI kit's gallery, started
with an argument) and writes `pictures.json` beside them: when they were taken (`taken`, an ISO time) and which (`pieces`, each a
KEY.png in the folder). This command compares that time with the last commit to the set's sources, and with uncommitted changes to
them, and lists pictures named but not there.

It only reads, and it never fails a gate: with --gate it exits 1 when a set is not fresh, for a gate step marked advisory, which
shows its lines as a note and never fails (1.187.0). A stale picture is a reason to take them again, not a fault (the owner's card of 6 Dec 2026,
"the game takes them, the gate checks"). Pictures may lag behind the code for a while; the guides that show them say so.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

from .manifest import READS
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_NOT_FRESH, EXIT_USAGE, EXIT_REFUSED = 0, 1, 2, 3
CONFIG = Path("config") / "pictures.json"
TAKEN_FILE = "pictures.json"
FRESH, STALE, CHANGED, NEVER, MISSING = "fresh", "stale", "changed, not committed", "never taken", "pictures missing"


class PicturesError(ValueError):
    """A request this command refuses, with the reason in words."""


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            found = json.load(handle)
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def _time(text):
    """An ISO time as an aware datetime (UTC when it names no zone), or None."""
    if not isinstance(text, str) or not text:
        return None
    try:
        when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def _git(root, *arguments):
    try:
        done = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(root), *arguments], capture_output=True, text=True,
                              encoding="utf-8", stdin=subprocess.DEVNULL, check=False)
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def sets(root):
    """The sets `config/pictures.json` lists, each a dict with name, folder, sources and take."""
    config = _read_json(Path(root) / CONFIG)
    if config is None:
        raise PicturesError(f"{CONFIG.as_posix()} is missing or not a JSON object")
    found = []
    for entry in config.get("sets") or []:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not isinstance(entry.get("folder"), str):
            raise PicturesError(f"every set in {CONFIG.as_posix()} needs a name and a folder")
        sources = entry.get("sources") or []
        if not isinstance(sources, list) or not all(isinstance(s, str) for s in sources):
            raise PicturesError(f"set {entry['name']}: sources must be a list of paths")
        found.append({"name": entry["name"], "folder": entry["folder"], "sources": sources,
                      "what": entry.get("what") if isinstance(entry.get("what"), str) else "",
                      "take": entry.get("take") if isinstance(entry.get("take"), str) else ""})
    return found


def check(root, picture_set):
    """One set's state: its status, when its pictures were taken, when its sources last changed, and which pictures are missing."""
    root = Path(root)
    folder = root / picture_set["folder"]
    taken_file = _read_json(folder / TAKEN_FILE)
    taken = _time(taken_file.get("taken")) if taken_file else None
    pieces = [p for p in (taken_file.get("pieces") or []) if isinstance(p, str)] if taken_file else []
    missing = [p for p in pieces if not (folder / f"{p}.png").is_file()]
    changed = None
    uncommitted = []
    if picture_set["sources"]:
        changed = _time((_git(root, "log", "-1", "--format=%cI", "--", *picture_set["sources"]) or "").strip())
        status = _git(root, "status", "--porcelain", "--", *picture_set["sources"]) or ""
        uncommitted = [line[3:] for line in status.splitlines() if len(line) > 3]
    if taken is None:
        state = NEVER
    elif missing:
        state = MISSING
    elif changed is not None and changed > taken:
        state = STALE
    elif uncommitted:
        state = CHANGED
    else:
        state = FRESH
    return {"name": picture_set["name"], "folder": picture_set["folder"], "state": state,
            "taken": taken.isoformat() if taken else None, "changed": changed.isoformat() if changed else None,
            "pieces": pieces, "missing": missing, "uncommitted": uncommitted,
            "made_by": {k: v for k, v in (taken_file or {}).items() if k not in ("taken", "pieces") and isinstance(v, str)},
            "what": picture_set["what"], "take": picture_set["take"]}


def gate_lines(results):
    """One line per set that is not fresh, for an advisory gate step's note."""
    lines = []
    for r in results:
        if r["state"] == FRESH:
            continue
        detail = {STALE: f"its code changed {r['changed']}, after the pictures of {r['taken']}",
                  CHANGED: f"{len(r['uncommitted'])} of its sources changed since the last commit",
                  MISSING: "missing " + ", ".join(f"{p}.png" for p in r["missing"]),
                  NEVER: "no pictures.json in " + r["folder"]}[r["state"]]
        lines.append(f"Pictures {r['name']}: {r['state']} ({detail}). To take them again: "
                     + (r["take"] or "see the repository's guide") + ".")
    return lines


def report(results):
    waiting = [r for r in results if r["state"] != FRESH]
    title = f"Pictures: {len(results) - len(waiting)} of {len(results)} sets fresh"
    out = Report(title)
    if not results:
        out.section("Sets", Bullets(["No sets are listed."]))
        return out
    out.section("Sets", Table(["Set", "State", "Taken", "Code last changed", "Pictures", "Folder"],
                              [[r["name"], r["state"], r["taken"] or "", r["changed"] or "", str(len(r["pieces"])), r["folder"]]
                               for r in results]))
    for r in waiting:
        lines = []
        if r["what"]:
            lines.append(r["what"])
        if r["missing"]:
            lines.append("Named in pictures.json but not in the folder: " + ", ".join(f"{p}.png" for p in r["missing"]) + ".")
        if r["uncommitted"]:
            lines.append("Changed since the last commit: " + ", ".join(r["uncommitted"][:10])
                         + (f", and {len(r['uncommitted']) - 10} more" if len(r["uncommitted"]) > 10 else "") + ".")
        lines.append("To take them again: " + (r["take"] or "the set names no way; see its repository's guide") + ".")
        out.section(f"{r['name']}: {r['state']}", Bullets(lines))
    out.section("What this means", Bullets([
        "A stale set is a reason to take its pictures again, never a fault: this report never fails a gate.",
        "Pictures may lag behind the code for a while; the guides that show them say so."]))
    return out


def _parser():
    p = argparse.ArgumentParser(prog="pictures", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("list", help="each set of pictures: fresh, stale, never taken, or with pictures missing")
    s.add_argument("--root", required=True, help="the repository whose config/pictures.json lists the sets")
    s.add_argument("--set", help="only the set of this name")
    s.add_argument("--gate", action="store_true",
                   help="for an advisory gate step: one line per set that is not fresh, and exit 1 when there is one")
    s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    try:
        listed = sets(args.root)
        if args.set is not None:
            listed = [s for s in listed if s["name"] == args.set]
            if not listed:
                raise PicturesError(f"no set is named {args.set}")
    except PicturesError as refused:
        out.write((envelope_text("pictures", Report("Refused"), redact, {"ok": False, "refusal": str(refused)})
                   if args.json else f"Refused: {refused}") + "\n")
        return EXIT_REFUSED
    results = [check(args.root, s) for s in listed]
    if args.gate:
        lines = gate_lines(results)
        out.write("".join(redact(line) + "\n" for line in lines))
        return EXIT_NOT_FRESH if lines else EXIT_OK
    shown = report(results)
    out.write((envelope_text("pictures", shown, redact, {"sets": results}) if args.json else render_markdown(shown, redact)) + "\n")
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"list": {"question": "Are the pictures of our screens older than the code that draws them?"}}}
