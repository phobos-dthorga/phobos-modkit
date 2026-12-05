"""power-cut: after the PC lost power, the files written in its last seconds that came back empty or full of zero bytes, and what brings each back (1.191.0).

    power-cut                          the last cut Windows recorded, and every damaged file since a little before it
    power-cut --root REPO [--root ...] those repositories instead of the games list's
    power-cut --since "2026-12-06 06:00"   from a time of your own (local time)
    power-cut --cuts                   only the cuts Windows recorded

Windows keeps a file's size safe through a cut but not its contents: a file being written in the last seconds comes back the right
size and full of zero bytes, or empty. This command finds them. It reads only, and deletes nothing: each damaged file comes with who
writes it and how it comes back (a build makes it again, git has the last committed copy, a safe copy has it, or nothing has).

Where it looks: every repository on the owner's games list (or each --root), with its worktrees and submodules, its ignored build
outputs included, and `git fsck` on each; every file git sees as changed, whatever its age; each listed game's own places through its
adapter (installed mods, the Workshop's copies, saves, settings); D'thorga Companion's data (the claims board with it); the kit's cache;
and the agents' notes (~/.claude: every memory folder and plans). Every file changed since a little before the cut is read.

The cut's time comes from Windows' System log, event 6008 ("the previous shutdown was unexpected"): its time is the system's last
regular note that it was running, so the cut came a little after it; the scan starts --before minutes before it (default 30).
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import xml.etree.ElementTree as ET

from .manifest import READS
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_DAMAGED, EXIT_USAGE = 0, 1, 2
BEFORE_MINUTES = 30
NO_CUT_HOURS = 6
WHOLE = 64 * 1024 * 1024
EDGE = 1024 * 1024
SMALL = 4096            # an all-zero file of an unknown kind below this is not judged (a game's 4-byte data file, 6 Dec 2026)
NUL_RUN = b"\0" * 512   # a run this long in a text file is damage (phobos-rimworld-19's scanner, 6 Dec 2026)
# EBWebView: the browser engine inside D'thorga Companion keeps its own cache, sets aside zero-filled files on purpose and locks
# what it uses; it rebuilds all of it by itself.
SKIP_DIRS = {"node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache", "EBWebView"}
TEXT = {".md", ".cs", ".py", ".json", ".jsonl", ".xml", ".txt", ".ts", ".js", ".svelte", ".rs", ".toml", ".yml", ".yaml", ".csproj",
        ".props", ".targets", ".sln", ".bbcode", ".ps1", ".sh", ".css", ".html", ".rws", ".ini", ".cfg", ".lua", ".mmd", ".svg"}
CONTENT = TEXT | {".png", ".jpg", ".jpeg", ".dds", ".dll", ".pdb", ".exe", ".ogg", ".wav", ".zip", ".pack", ".idx", ".db",
                  ".sqlite", ".safetensors", ".pt", ".vsix"}
XML_LIKE = {".xml", ".csproj", ".props", ".targets", ".rws"}
# Files that are empty by design: build stamps, lock files, package markers (phobos-rimworld-19, 6 Dec 2026).
NORMAL_EMPTY_SUFFIXES = (".up2date", ".stamp", ".lock", ".gitkeep", ".keep", ".typed")
NORMAL_EMPTY_NAMES = {"__init__.py", "LOCK", ".nojekyll"}
JSON_WITH_COMMENTS = re.compile(r"(^|[\\/])(tsconfig[^\\/]*|jsconfig[^\\/]*|\.vscode[\\/][^\\/]+|[^\\/]+\.jsonc)$", re.I)
BUILD_PARTS = {"obj", "bin", "dist", "target", "build", "assemblies", ".svelte-kit"}


# ---- The cut ----

def _systemtimes(binary_hex):
    """The (local, UTC) SYSTEMTIMEs in a 6008 event's binary data, or None."""
    try:
        raw = bytes.fromhex(binary_hex)
        local = struct.unpack_from("<8H", raw, 0)
        utc = struct.unpack_from("<8H", raw, 16)
    except (ValueError, struct.error):
        return None
    def made(t, zone):
        year, month, _, day, hour, minute, second, ms = t
        return datetime(year, month, day, hour, minute, second, ms * 1000, tzinfo=zone)
    try:
        return made(local, None), made(utc, timezone.utc)
    except ValueError:
        return None


def parse_events(text):
    """Each cut in wevtutil's XML of events 41 and 6008, newest first: when Windows noted it last ran (UTC), and when it came back."""
    cuts = []
    for event in re.findall(r"<Event[ >].*?</Event>", text, re.S):
        try:
            node = ET.fromstring(re.sub(r"\sxmlns='[^']*'", "", event, count=1))
        except ET.ParseError:
            continue
        if (node.findtext("System/EventID") or "").strip() != "6008":
            continue
        back = node.find("System/TimeCreated")
        times = _systemtimes(node.findtext("EventData/Binary") or "")
        if back is None or times is None:
            continue
        came_back = datetime.fromisoformat(back.get("SystemTime").rstrip("Z")[:26]).replace(tzinfo=timezone.utc)
        cuts.append({"lastRunning": times[1], "cameBack": came_back})
    return sorted(cuts, key=lambda c: c["lastRunning"], reverse=True)


def cuts(runner=subprocess.run, count=20):
    """The cuts Windows recorded, newest first; empty elsewhere than Windows or when the log cannot be read."""
    if sys.platform != "win32" and runner is subprocess.run:
        return []
    try:
        done = runner(["wevtutil", "qe", "System", "/q:*[System[(EventID=6008)]]", f"/c:{count}", "/rd:true", "/f:xml"],
                      capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return []
    return parse_events(done.stdout or "")


# ---- Judging one file ----

def normal_empty(path):
    name = path.name
    return name in NORMAL_EMPTY_NAMES or name.lower().endswith(NORMAL_EMPTY_SUFFIXES)


def judge(path, size=None):
    """(damage, worth a look): what is wrong with the file, each None when nothing is."""
    ext = path.suffix.lower()
    size = path.stat().st_size if size is None else size
    if size == 0:
        return ("empty (0 bytes)" if ext in CONTENT and not normal_empty(path) else None), None
    with open(path, "rb") as f:
        if size <= WHOLE:
            data = f.read()
            head, tail = data[:EDGE], data[-EDGE:]
        else:
            data, head = None, f.read(EDGE)
            f.seek(-EDGE, os.SEEK_END)
            tail = f.read(EDGE)
    if not head.strip(b"\0") and not tail.strip(b"\0") and (data is None or not data.strip(b"\0")):
        if ext not in CONTENT and size < SMALL:    # a small file of a kind we do not know may be zeros by design
            return None, None
        return f"all zero bytes ({size:,} bytes)", None
    if ext in TEXT and data is not None:
        at = data.find(NUL_RUN)
        if at >= 0:
            return f"a run of zero bytes from byte {at:,} ({size:,} bytes)", None
    elif head.startswith(NUL_RUN):
        return "starts with zero bytes", None
    if ext == ".png":
        if not head.startswith(b"\x89PNG\r\n\x1a\n"):
            return "not a PNG any more (its first bytes are wrong)", None
        if data is not None and b"IEND" not in data[-64:]:
            return "a PNG cut short (no end)", None
    if data is None:
        return None, None
    look = None
    try:
        if ext == ".json" and not JSON_WITH_COMMENTS.search(str(path)):
            json.loads(data.decode("utf-8-sig"))
        elif ext == ".jsonl":
            for line in data.decode("utf-8-sig").splitlines():
                if line.strip():
                    json.loads(line)
        elif ext in XML_LIKE:
            ET.fromstring(data)
    except (ValueError, ET.ParseError) as e:
        look = f"does not read as {ext[1:].upper()} any more: {str(e)[:80]}"
    return None, look


# ---- Where to look ----

@dataclass
class Place:
    kind: str            # repository, worktree, submodule, game, companion, cache, notes
    label: str
    folder: Path
    repo: Path = None    # the repository a worktree or submodule is of, for git's questions
    checked: int = 0
    damaged: list = field(default_factory=list)
    looks: list = field(default_factory=list)
    fsck: str = ""


def _git(folder, *args, timeout=600):
    try:
        return subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(folder), *args], capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None


def _lines(done):
    return done.stdout.decode("utf-8", "replace").splitlines() if done is not None and done.returncode == 0 else []


def repository_places(root):
    """The repository, its worktrees and its submodules. A worktree or submodule has a .git file, not a folder."""
    root = Path(root)
    found = [Place("repository", root.name, root, root)]
    for line in _lines(_git(root, "worktree", "list", "--porcelain")):
        if line.startswith("worktree "):
            tree = Path(line[len("worktree "):])
            if tree.resolve() != root.resolve() and (tree / ".git").exists():
                found.append(Place("worktree", f"{root.name}: {tree.name}", tree, tree))
    for line in _lines(_git(root, "submodule", "status", "--recursive")):
        parts = line[1:].split()
        if len(parts) >= 2 and (root / parts[1] / ".git").exists():
            found.append(Place("submodule", f"{root.name}: {parts[1]}", root / parts[1], root / parts[1]))
    return found


def game_places(game_ids, environ=None):
    """Each game's own places, through its adapter's places() (RimWorld: installed mods, Workshop copies, saves, settings)."""
    from .games import mod_list_adapter, mod_list_game
    found = []
    for game in game_ids:
        row = mod_list_game(game)
        try:
            adapter = mod_list_adapter(row, environ) if row else None
            places = adapter.places() if adapter is not None and hasattr(adapter, "places") else {}
        except (OSError, ValueError):
            places = {}
        for label, folder in places.items():
            if folder and Path(folder).is_dir():
                found.append(Place("game", f"{adapter.name}: {label}", Path(folder)))
    return found


def other_places(environ=None, home=None):
    from .paths import cache_root, companion_data
    home = Path(home) if home else Path.home()
    found = [Place("companion", "D'thorga Companion's data (the claims board with it)", companion_data(environ)),
             Place("cache", "the kit's cache", Path(cache_root(None, environ)))]
    notes = home / ".claude"
    found += [Place("notes", f"notes: {folder.parent.name}", folder) for folder in sorted((notes / "projects").glob("*/memory"))]
    if (notes / "plans").is_dir():
        found.append(Place("notes", "notes: plans", notes / "plans"))
    return [p for p in found if p.folder.is_dir()]


# ---- Scanning ----

def _changed_in_git(place):
    """Files git sees as changed or new in a repository or worktree, whatever their age."""
    done = _git(place.folder, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignore-submodules=all")
    if done is None or done.returncode:
        return []
    entries = [e for e in done.stdout.decode("utf-8", "replace").split("\0") if e]
    found, skip = [], False
    for entry in entries:
        if skip:
            skip = False
            continue
        skip = entry[0] in "RC"
        found.append(place.folder / entry[3:])
    return found


def _recent(folder, since):
    for base, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            path = Path(base) / name
            try:
                st = path.stat()
            except OSError:
                continue
            if st.st_mtime >= since:
                yield path, st.st_size


def comes_back(place, path):
    """Who writes a damaged file, and how it comes back."""
    if place.kind in ("repository", "worktree", "submodule"):
        relative = path.relative_to(place.folder).as_posix()
        if relative.startswith(".git/") or relative == ".git":
            return "git's own file: run `git fsck`; ask before repairing anything in .git"
        ignored = _git(place.folder, "check-ignore", "-q", "--", relative)
        if ignored is not None and ignored.returncode == 0:
            if {p.lower() for p in Path(relative).parts} & BUILD_PARTS or path.suffix.lower() in (".dll", ".pdb", ".cache"):
                return ("a build writes it: delete it, then build again (the next gate does); never restore it, or an incremental "
                        "build copies the zeros on")
            return "ignored by git, so git has no copy: whatever writes it makes it again, or a safe copy has it"
        tracked = _git(place.folder, "ls-files", "--error-unmatch", "--", relative)
        if tracked is not None and tracked.returncode == 0:
            return ("git has the last committed copy: `git restore -- " + relative + "` if the change since is not wanted, else "
                    "the session that was writing it redoes the change (see the claims board)")
        return "new and never committed, so git has no copy: the session that was writing it writes it again"
    return {"game": "the game's own file: a save or setting from the safe copies (`safe-copies`); an installed mod by installing it "
                    "again (the Companion, or Steam's file check for the Workshop)",
            "companion": "D'thorga Companion's own data: close the Companion, then bring it back from its records copy (`records`), "
                         "or delete it so the Companion starts it afresh",
            "cache": "the kit's derived data: delete it; the tool that made it makes it again",
            "notes": "an agent's notes: a safe copy has them (the notes list of `safe-copies`); else written again"}.get(
        place.kind, "look at it")


def claimed_paths(claims):
    """(path, session) of each claim on the board that names a file (1.192.0, phobos-rimworld-a9's idea of 6 Dec 2026): its last word
    when that holds a / ("phobos-rimworld docs/development/x.md") or ends in a letter extension ("phobos-rimworld AGENTS.md"), as a
    path within a repository. Versions ("PhobosFramework 0.477.0") and test rows are not files."""
    found = []
    for claim in claims:
        words = str(claim.get("what", "")).split()
        last = words[-1].replace("\\", "/").strip("/") if words else ""
        if claim.get("by") and ("/" in last or _FILE_NAME.search(last)):
            found.append((last, str(claim["by"])))
    return found


_FILE_NAME = re.compile(r"[^.]\.[A-Za-z][A-Za-z0-9]*$")


def _claimed_by(relative, paths):
    """Who claimed this file. A claimed path with a folder may sit below the repository's top (a submodule's own path); a bare file
    name matches only at the top, so a claimed README.md does not name every README below it."""
    for claimed, by in paths:
        if relative == claimed or ("/" in claimed and relative.endswith("/" + claimed)):
            return by
    return None


def scan(places, since, fsck=True, claims=()):
    paths = claimed_paths(claims)
    for place in places:
        seen = set()
        if place.kind in ("repository", "worktree", "submodule"):     # the files sessions said they were writing
            seen.update(p for p in (place.folder / claimed for claimed, _ in paths) if p.is_file())
        if place.kind in ("repository", "worktree"):
            for path in _changed_in_git(place):
                if path.is_file():
                    seen.add(path)
        for path, _ in _recent(place.folder, since):
            seen.add(path)
        for path in sorted(seen):
            try:
                damage, look = judge(path)
            except FileNotFoundError:     # gone since it was listed: a lock or temporary file, not damage
                continue
            except PermissionError:
                damage, look = None, "in use by a program, so it could not be read"
            except OSError as e:
                damage, look = f"cannot be read: {e}", None
            place.checked += 1
            try:
                relative = path.relative_to(place.folder).as_posix()
            except ValueError:
                relative = str(path)
            if damage:
                by = _claimed_by(relative, paths)
                back = comes_back(place, path)
                place.damaged.append({"path": str(path), "file": relative, "what": damage, "claimedBy": by,
                                      "comesBack": f"claimed by {by} on the claims board, who was writing it: {back}" if by else back})
            elif look:
                place.looks.append({"path": str(path), "file": relative, "what": look})
        if fsck and place.kind in ("repository", "submodule"):
            done = _git(place.folder, "fsck", "--no-dangling", "--no-progress", timeout=1800)
            said = "" if done is None else (done.stdout + done.stderr).decode("utf-8", "replace").strip()
            place.fsck = "could not run" if done is None else ("ok" if done.returncode == 0 and not said else said[:600])
    return places


# ---- The command ----

def _parser():
    p = argparse.ArgumentParser(prog="power-cut", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    p.add_argument("--root", action="append", default=[],
                   help="a repository to scan, with its worktrees and submodules (repeatable; default: every one on the games list)")
    p.add_argument("--since", help="scan files changed since this local time, YYYY-MM-DD HH:MM, instead of a little before the last cut")
    p.add_argument("--before", type=float, default=BEFORE_MINUTES,
                   help=f"minutes before the last cut's time to start from (default {BEFORE_MINUTES})")
    p.add_argument("--cuts", action="store_true", help="only list the cuts Windows recorded")
    p.add_argument("--no-fsck", action="store_true", help="leave out git fsck, which reads every object and takes minutes")
    p.add_argument("--no-games", action="store_true", help="leave out the games' own places")
    p.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    p.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def _local(when):
    return when.astimezone().strftime("%Y-%m-%d %H:%M:%S")


def main(argv=None, out=None, environ=None, runner=subprocess.run, home=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    recorded = cuts(runner)
    if args.cuts:
        shown = Report(f"Power cuts: {len(recorded)} recorded" if recorded else "Power cuts: none recorded")
        if recorded:
            shown.section("The cuts", Table(["Last known running", "Came back", "Off for"], [
                [_local(c["lastRunning"]), _local(c["cameBack"]), f"{(c['cameBack'] - c['lastRunning']).total_seconds() / 60:.0f} min"]
                for c in recorded]))
        data = {"cuts": [{k: v.isoformat() for k, v in c.items()} for c in recorded]}
        out.write((envelope_text("power-cut", shown, redact, data) if args.json else render_markdown(shown, redact)) + "\n")
        return EXIT_OK
    if args.since:
        try:
            start = datetime.strptime(args.since, "%Y-%m-%d %H:%M").astimezone()
        except ValueError:
            out.write("power-cut: --since is YYYY-MM-DD HH:MM\n")
            return EXIT_USAGE
        why = f"since {args.since}, as asked"
    elif recorded:
        start = recorded[0]["lastRunning"] - timedelta(minutes=args.before)
        why = (f"since {args.before:g} min before {_local(recorded[0]['lastRunning'])}, the last time Windows noted it was running "
               "before the latest cut (the cut came a little after)")
    else:
        start = datetime.now(timezone.utc) - timedelta(hours=NO_CUT_HOURS)
        why = f"Windows recorded no cut here, so the last {NO_CUT_HOURS} hours"
    roots, game_ids = [Path(r) for r in args.root], []
    if not roots:
        from .games_list import GamesListError, entries, games_file
        try:
            listed = entries(games_file(None, environ))
        except GamesListError:
            listed = []
        roots = [e.folder for e in listed if e.folder.is_dir()]
        game_ids = list(dict.fromkeys(e.game for e in listed if e.game))
    places = [p for root in roots for p in repository_places(root)]
    if not args.no_games:
        places += game_places(game_ids, environ)
    places += other_places(environ, home)
    from .claims import board_file, read_board
    scan(places, start.timestamp(), fsck=not args.no_fsck, claims=read_board(board_file(environ)))
    damaged = [dict(d, place=p.label) for p in places for d in p.damaged]
    looks = [dict(d, place=p.label) for p in places for d in p.looks]
    bad_fsck = [p for p in places if p.fsck and p.fsck != "ok"]
    title = (f"Power cut: {len(damaged)} damaged file{'' if len(damaged) == 1 else 's'}" if damaged else "Power cut: nothing damaged")
    if bad_fsck:
        title += f"; git found faults in {len(bad_fsck)} repositor{'y' if len(bad_fsck) == 1 else 'ies'}"
    shown = Report(title)
    shown.lines.append(f"Files changed {why}, and every file git sees as changed. Nothing was changed or deleted.")
    if damaged:
        shown.section("Damaged, and how each comes back", Table(["Where", "File", "What is wrong", "How it comes back"],
                                                                [[d["place"], d["file"], d["what"], d["comesBack"]] for d in damaged]))
    if bad_fsck:
        shown.section("git fsck found faults", Bullets([f"{p.label}: {p.fsck}" for p in bad_fsck]))
    if looks:
        shown.section("Worth a look (may be the file's own format)", Bullets([f"{d['place']}, {d['file']}: {d['what']}" for d in looks]))
    busy = [p for p in places if p.checked or p.damaged or p.fsck]
    shown.section("What was read", Table(["Place", "Kind", "Files read", "Damaged", "git fsck"],
                                         [[p.label, p.kind, p.checked, len(p.damaged), p.fsck or ""] for p in busy]))
    quiet = len(places) - len(busy)
    if quiet:
        shown.lines.append(f"{quiet} other place{'' if quiet == 1 else 's'} had no file changed since then.")
    data = {"since": start.isoformat(), "cuts": [{k: v.isoformat() for k, v in c.items()} for c in recorded[:1]],
            "damaged": damaged, "worthALook": looks,
            "places": [{"label": p.label, "kind": p.kind, "folder": str(p.folder), "read": p.checked, "damaged": len(p.damaged),
                        "fsck": p.fsck} for p in places]}
    out.write((envelope_text("power-cut", shown, redact, data) if args.json else render_markdown(shown, redact)) + "\n")
    return EXIT_DAMAGED if damaged or bad_fsck else EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "question": "After a power cut, which files came back empty or full of zero bytes, and how does each come back?",
            "note": "reads only and deletes nothing; exits 1 when a file is damaged or git fsck finds a fault"}


if __name__ == "__main__":
    sys.exit(main())
