"""pictures: whether the pictures a game takes of a repository's own screens are older than the code that draws them (1.186.0; take, 1.188.0).

    pictures list --root REPO [--set NAME]   each set of pictures: fresh, stale, never taken, or with pictures missing
    pictures list --root REPO --gate         one line per set that is not fresh, exit 1 when there is one (an advisory gate step)
    pictures take --root REPO --set NAME [--apply]   starts the set's game so it takes them, then copies them in (1.188.0)

A repository lists its sets in `config/pictures.json`: for each, the folder its pictures live in, the source paths whose changes
make them stale, and how to take them again. The game takes the pictures itself (in phobos-rimworld, the UI kit's gallery, started
with an argument) and writes `pictures.json` beside them: when they were taken (`taken`, an ISO time) and which (`pieces`, each a
KEY.png in the folder). This command compares that time with the last commit to the set's sources, and with uncommitted changes to
them, and lists pictures named but not there.

`take` starts the game a set names with the argument it names, the folder being a staging folder in the kit's cache (no spaces
to quote, nothing half-written in the repository), waits for the game to close itself, and copies the pictures it wrote into the
set's folder. Only with --apply; refused while the game runs. It uses the graphics card: only on the owner's word, never while they
play.

`list` only reads, and it never fails a gate: with --gate it exits 1 when a set is not fresh, for a gate step marked advisory, which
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

from .manifest import READS, RUNS
from .paths import cache_root
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_NOT_FRESH, EXIT_USAGE, EXIT_REFUSED = 0, 1, 2, 3
CONFIG = Path("config") / "pictures.json"
TAKEN_FILE = "pictures.json"
TAKE_TIMEOUT = 1800      # seconds the game may take to load, take every picture and close itself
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
                      "take": entry.get("take") if isinstance(entry.get("take"), str) else "",
                      "game": entry.get("game") if isinstance(entry.get("game"), str) else "",
                      "argument": entry.get("argument") if isinstance(entry.get("argument"), str) else ""})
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


def staging(root, picture_set, environ=None):
    """Where the game writes a set's pictures before they are copied in: the kit's cache, one folder per repository and set."""
    return Path(cache_root(environ=environ)) / "pictures" / Path(root).resolve().name / picture_set["name"]


def _game(picture_set, environ=None):
    """The adapter of the game a set names, with its program, or a refusal saying what is missing."""
    from .games import mod_list_adapter, mod_list_game
    if not picture_set["game"] or "{folder}" not in picture_set["argument"]:
        raise PicturesError(f"set {picture_set['name']} names no game, or no argument with {{folder}} in it, so it cannot be taken here")
    row = mod_list_game(picture_set["game"])
    if row is None:
        raise PicturesError(f"the tools cannot start {picture_set['game']} yet")
    adapter = mod_list_adapter(row, environ)
    program = adapter.program() if hasattr(adapter, "program") else None
    if program is None:
        raise PicturesError(f"{adapter.name}'s own program was not found in its folder: check the game's folder in the settings")
    return adapter, Path(program)


class _Unguarded:
    """For a game whose adapter cannot say where its log is: nothing to guard."""

    def __enter__(self):
        return self

    def __exit__(self, *problem):
        return False


def take(root, picture_set, apply=False, environ=None, runner=subprocess.run, running=None, timeout=TAKE_TIMEOUT):
    """Starts the set's game with its argument so it takes the pictures into a staging folder, waits for it to close, and copies
    them into the set's folder. Without apply, says what it would do."""
    from .installs import game_running
    adapter, program = _game(picture_set, environ)
    found = (running or game_running)(list(getattr(adapter, "processes", ())))
    if found:
        raise PicturesError(f"{adapter.name} is running ({', '.join(sorted(found))}): close it first")
    stage = staging(root, picture_set, environ)
    argument = picture_set["argument"].replace("{folder}", str(stage))
    # 1.194.0: on a data folder of its own, as game-runs' runs are, so a run never writes the player's saves, settings or mod list
    own_data = hasattr(adapter, "prepare_run") and hasattr(adapter, "run_arguments")
    before = adapter.run_arguments(stage / "data") if own_data else []
    plan = {"program": str(program), "argument": argument, "arguments": [*before, argument], "staging": str(stage),
            "folder": picture_set["folder"], "applied": bool(apply), "copied": []}
    if not apply:
        return plan
    stage.mkdir(parents=True, exist_ok=True)
    if own_data:
        adapter.prepare_run(stage / "data", None)
    for old in list(stage.glob("*.png")) + [stage / TAKEN_FILE]:
        old.unlink(missing_ok=True)       # only our own staging folder's pictures, so a failed run is never taken for a good one
    from .game_runs import guard_folder
    from .log_guard import LogGuard, LogGuardError
    try:
        # 1.194.0: the player's Player.log is put back afterwards; the run's own log is kept in the staging folder's logs
        with LogGuard(adapter.log_folder(), guard_folder(adapter.game, environ), stage / "logs") if hasattr(adapter, "log_folder")                 else _Unguarded():
            runner([str(program), *before, argument], cwd=str(program.parent), timeout=timeout, check=False,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except LogGuardError as refused:
        raise PicturesError(str(refused)) from None
    except subprocess.TimeoutExpired:
        raise PicturesError(f"{adapter.name} had not closed itself after {timeout} s; close it, and read its log for why") from None
    written = _read_json(stage / TAKEN_FILE)
    if written is None:
        raise PicturesError(f"{adapter.name} closed without writing {TAKEN_FILE}: its log says why")
    target = Path(root) / picture_set["folder"]
    target.mkdir(parents=True, exist_ok=True)
    for piece in [p for p in written.get("pieces") or [] if isinstance(p, str)]:
        source = stage / f"{piece}.png"
        if source.is_file():
            (target / source.name).write_bytes(source.read_bytes())
            plan["copied"].append(source.name)
    (target / TAKEN_FILE).write_bytes((stage / TAKEN_FILE).read_bytes())
    plan["copied"].append(TAKEN_FILE)
    return plan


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
    t = sub.add_parser("take", help="starts the set's game so it takes its pictures, then copies them into the set's folder")
    t.add_argument("--root", required=True, help="the repository whose config/pictures.json lists the sets")
    t.add_argument("--set", required=True, help="the set to take")
    t.add_argument("--apply", action="store_true", help="start the game and copy the pictures; without it, what it would do")
    t.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    t.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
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
    if args.report == "take":
        try:
            done = take(args.root, listed[0], args.apply, environ)
        except PicturesError as refused:
            out.write((envelope_text("pictures", Report("Refused"), redact, {"ok": False, "refusal": str(refused)})
                       if args.json else f"Refused: {refused}") + "\n")
            return EXIT_REFUSED
        shown = Report(f"Pictures {listed[0]['name']}: " + ("taken" if args.apply else "would be taken"))
        shown.section("The run", Bullets([f"Runs {done['program']} with: {' '.join(done['arguments'])}",
                                          f"Then copies them into {done['folder']}"
                                          + (f": {', '.join(done['copied'])}." if done["copied"] else "."),
                                          "Done." if args.apply else "**Add --apply to start the game.** It uses the graphics card."]))
        out.write((envelope_text("pictures", shown, redact, done) if args.json else render_markdown(shown, redact)) + "\n")
        return EXIT_OK
    results = [check(args.root, s) for s in listed]
    if args.gate:
        lines = gate_lines(results)
        out.write("".join(redact(line) + "\n" for line in lines))
        return EXIT_NOT_FRESH if lines else EXIT_OK
    shown = report(results)
    out.write((envelope_text("pictures", shown, redact, {"sets": results}) if args.json else render_markdown(shown, redact)) + "\n")
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"list": {"question": "Are the pictures of our screens older than the code that draws them?"},
                        "take": {"effect": RUNS, "when": "--apply",
                                 "note": "starts the game, which writes into the kit's cache; then copies its pictures into the set's folder"}}}
