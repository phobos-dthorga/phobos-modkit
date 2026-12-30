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

A Workshop folder that has gone is noticed too (1.268.0; after 15 Dec 2026, when Steam deleted all of RimWorld's after a cut, and
this look said "nothing damaged"): for each listed game Steam has installed, a Workshop folder missing or holding far fewer mods than
Steam's record or the last safe copy lists, or Steam's record of them (appworkshop_<app id>.acf) missing, with how they come back
(workshop_look.py). Left out with --root, and with --no-games.

The cut's time comes from Windows' System log, event 6008 ("the previous shutdown was unexpected"): its time is the system's last
regular note that it was running, so the cut came a little after it; the scan starts --before minutes before it (default 30).
"""
from __future__ import annotations

import argparse
import codecs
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
CONTENT = TEXT | {".png", ".jpg", ".jpeg", ".dds", ".dll", ".pdb", ".exe", ".ogg", ".wav", ".zip", ".zst", ".pack", ".idx", ".db",
                  ".sqlite", ".safetensors", ".pt", ".vsix"}
XML_LIKE = {".xml", ".csproj", ".props", ".targets", ".rws"}
# Files that are empty by design: build stamps, lock files, package markers (phobos-rimworld-19, 6 Dec 2026).
NORMAL_EMPTY_SUFFIXES = (".up2date", ".stamp", ".lock", ".gitkeep", ".keep", ".typed")
NORMAL_EMPTY_NAMES = {"__init__.py", "LOCK", ".nojekyll"}
JSON_WITH_COMMENTS = re.compile(r"(^|[\\/])(tsconfig[^\\/]*|jsconfig[^\\/]*|\.vscode[\\/][^\\/]+|[^\\/]+\.jsonc)$", re.I)
# Kinds a game or tool never writes as anything but text; a .txt, .cfg, .ini, .lua or .rws may be compiled or packed on purpose.
ALWAYS_TEXT = TEXT - {".txt", ".cfg", ".ini", ".lua", ".rws"}
CONTROLS = bytes(b for b in range(1, 32) if b not in b"\t\n\r\f\x1b")
SCRAMBLED_SHARE = 0.03  # random bytes are about a tenth control characters (agent default)
SAMPLE = 64 * 1024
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


def _by_design(path, ext, size):
    """A small all-zero file of a kind we do not know may be zeros on purpose (a game's 4-byte data file); git's own never is."""
    return ext not in CONTENT and size < SMALL and ".git" not in path.parts


def _judge_binary(path, ext, size):
    """A file not read as text: its first bytes decide at once, as `zeroed` always did (1.193.0), so a look reaching back days
    over builds and saves costs little. Only a file starting with zero bytes is read on."""
    with open(path, "rb") as f:
        head = f.read(len(NUL_RUN))
        if head.count(0) != len(head):
            return None
        while True:
            chunk = f.read(EDGE)
            if not chunk:
                break
            if chunk.count(0) != len(chunk):
                return "starts with zero bytes" if len(head) == len(NUL_RUN) else None
    return None if _by_design(path, ext, size) else f"all zero bytes ({size:,} bytes)"


def _scrambled(ext, head):
    """Whether a file of a kind that is always text starts with bytes that are no text at all (1.333.0: a cut on 24 Dec 2026 left the
    claims board its right size and full of random bytes): not UTF-8, no mark of another encoding, and many control characters,
    which text saved in an old code page does not have."""
    if ext not in ALWAYS_TEXT or head.startswith((b"\xff\xfe", b"\xfe\xff")):
        return False
    if len(head) - len(head.translate(None, CONTROLS)) <= len(head) * SCRAMBLED_SHARE:
        return False
    try:
        codecs.getincrementaldecoder("utf-8")().decode(head)      # a letter the sample cuts in two is no fault
        return False
    except UnicodeDecodeError:
        return True


def judge(path, size=None, looks=True):
    """(damage, worth a look): what is wrong with the file, each None when nothing is. With `looks` false, JSON and XML are not
    parsed for a worth-a-look line (zeroed's look over days of changes, 1.193.0: parsing every changed file was the slow part)."""
    path = Path(path)
    ext = path.suffix.lower()
    size = path.stat().st_size if size is None else size
    if size == 0:
        return ("empty (0 bytes)" if ext in CONTENT and not normal_empty(path) else None), None
    if ext not in TEXT and ext != ".png":
        return _judge_binary(path, ext, size), None
    with open(path, "rb") as f:
        if size <= WHOLE:
            data = f.read()
            head, tail = data[:EDGE], data[-EDGE:]
        else:
            data, head = None, f.read(EDGE)
            f.seek(-EDGE, os.SEEK_END)
            tail = f.read(EDGE)
    if not head.strip(b"\0") and not tail.strip(b"\0") and (data is None or not data.strip(b"\0")):
        return f"all zero bytes ({size:,} bytes)", None
    if ext in TEXT and data is not None:
        at = data.find(NUL_RUN)
        if at >= 0:
            return f"a run of zero bytes from byte {at:,} ({size:,} bytes)", None
        if _scrambled(ext, head[:SAMPLE]):
            return f"not text any more: random bytes ({size:,} bytes)", None
    elif head.startswith(NUL_RUN):
        return "starts with zero bytes", None
    if ext == ".png":
        if not head.startswith(b"\x89PNG\r\n\x1a\n"):
            return "not a PNG any more (its first bytes are wrong)", None
        if data is not None and b"IEND" not in data[-64:]:
            return "a PNG cut short (no end)", None
    if data is None or not looks:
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
    from . import native
    from .paths import cache_root, companion_data
    home = Path(home) if home else Path.home()
    found = [Place("companion", "D'thorga Companion's data (the claims board with it)", companion_data(environ)),
             Place("cache", "the kit's cache", Path(cache_root(None, environ))),
             Place("build", "the kit's build folder", Path(native.build_dir(environ)))]
    notes = home / ".claude"
    found += [Place("notes", f"notes: {folder.parent.name}", folder) for folder in sorted((notes / "projects").glob("*/memory"))]
    if (notes / "plans").is_dir():
        found.append(Place("notes", "notes: plans", notes / "plans"))
    found += copies_places(environ)
    return [p for p in found if p.folder.is_dir()]


def copies_places(environ=None):
    """The safe copies' own folder (1.336.0): what brings other files back must itself be whole."""
    from . import safe_copies
    return [Place("copies", "the safe copies", d.path) for d in safe_copies.destinations(environ)
            if d.name == "local" and not d.problem]


def root_places(roots):
    """The places for folders named on the command line: a repository with its worktrees and submodules, else the folder alone."""
    found = []
    for root in map(Path, roots):
        found += repository_places(root) if (root / ".git").exists() else [Place("folder", root.name, root)]
    return found


def default_places(environ=None, games=None, home=None, with_games=True):
    """Every place a cut can damage: each repository on the games list (`games`, else the Companion's) with its worktrees and
    submodules, the games' own places, D'thorga Companion's data, the kit's cache and build folder, and agents' notes."""
    from .games_list import GamesListError, entries, games_file
    try:
        listed = entries(games_file(games, environ))
    except GamesListError:
        listed = []
    folders = dict.fromkeys(e.folder.resolve() for e in listed if e.folder.is_dir())   # a repository may serve several games
    places = [p for folder in folders for p in repository_places(folder)]
    if with_games:
        places += game_places(list(dict.fromkeys(e.game for e in listed if e.game)), environ)
    return places + other_places(environ, home)


def board_claims(environ=None):
    """The board's claims, from its last good copy when a cut damaged the board itself."""
    from .claims import board_file, board_or_copy
    return board_or_copy(board_file(environ))[0]


def _judge_board(path, board, damage, look):
    """(damage, look, how it comes back) for the claims board and the files beside it (1.333.0). The board either reads as one or is
    damaged, with nothing in between; a copy set aside is what an earlier cut left, already dealt with."""
    from . import claims, claims_run
    if path == board:
        _, trouble = claims.board_or_copy(board)
        if trouble is None:
            return None, None, None
        return (trouble.why, None, trouble.way_back()) if trouble.damaged else (None, trouble.why, None)
    if path.name.startswith(board.name + claims.SET_ASIDE):
        return None, "the claims board as it was found damaged, set aside; `claims list` shows the board as it is now", None
    if path.name.startswith(claims_run.line_file(board).name + claims.SET_ASIDE):
        return None, "the line for the PC's heavy run as it was found damaged, set aside; waiting runs put themselves back", None
    if path == claims_run.line_file(board) and damage:
        return damage, None, "the next claims run sets it aside; a session that was waiting runs its command again"
    if path == claims.last_good(board) and damage:
        return damage, None, "its last good copy, for a cut that damages the board: the next claim taken or released writes it again"
    return damage, look, None


def kept_places(environ=None):
    """The places in the line for the PC's heavy run, which a cut leaves behind with nobody waiting there (1.365.0)."""
    from . import claims_run
    from .claims import ClaimError, board_file
    try:
        return [{"what": e["what"], "by": e["by"], "command": e.get("command"), "joinedAt": e.get("joinedAt")}
                for e in claims_run.read_line(board_file(environ))["line"]]
    except (claims_run.LineUnreadable, ClaimError):
        return []                                               # damage of its own, told among the files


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


def cut_windows(recorded, since, before_minutes=BEFORE_MINUTES):
    """[(start, end)] in seconds since 1970, oldest first: for each recorded cut the PC came back from at or after `since`, from
    before_minutes before Windows last noted it running to when it came back (1.212.0, the owner's choice by card of 7 Dec 2026:
    only files written near a cut can have been damaged by it). A file a cut left zero-filled or cut short was being written when
    the power went, so its time is at or before the cut, which came between Windows' last note and its return; nothing is written
    while the PC is off. The margin before (power-cut's own 30 minutes, an agent default) is wide because the time a folder listing
    shows can lag a file's last write while a program holds it open, and because Windows notes it is running only now and then."""
    found = []
    for cut in recorded:
        back = cut["cameBack"].timestamp()
        if back >= since:
            found.append((max(since, cut["lastRunning"].timestamp() - before_minutes * 60), back))
    return sorted(found)


def _within(mtime, windows):
    return windows is None or any(start <= mtime <= end for start, end in windows)


def _recent(folder, since, windows=None):
    """(path, size) of each file under the folder written at or after `since`, and with `windows` ([(start, end)], cut_windows)
    only in one of them. The dates come with the folder listing (on Windows os.scandir's entries carry them), so no file is asked
    about one by one: zeroed's way since 1.81.0, and the difference between minutes and seconds over the Workshop's copies
    (1.193.0). Every folder is still listed: a folder's own time changes only when an entry is added, removed or renamed in it,
    never when a file in it, or anything below it, is written over, so it cannot say that nothing below it is new."""
    waiting = [str(folder)]
    while waiting:
        try:
            entries = list(os.scandir(waiting.pop()))
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    if entry.name not in SKIP_DIRS:
                        waiting.append(entry.path)
                elif entry.is_file(follow_symlinks=False):
                    st = entry.stat(follow_symlinks=False)
                    if st.st_mtime >= since and _within(st.st_mtime, windows):
                        yield Path(entry.path), st.st_size
            except OSError:
                continue


REPOSITORY_KINDS = ("repository", "worktree", "submodule")
# What a damaged file is, for D'thorga Companion's Home and `zeroed`'s rows (their names since zeroed 1.81.0).
TRACKED, COMMITTED, UNTRACKED, GIT_STORE, BUILT, COMPANION, GAME, CACHE, NOTES, OTHER = (
    "tracked", "committed", "untracked", "git's own store", "built", "Companion data", "the game's own", "the kit's cache",
    "agents' notes", "other")
BUILD_TEXT = ("a build writes it: delete it, then build again (the next gate does); never restore it, or an incremental build copies "
              "the zeros on")
PLACE_KINDS = {
    "build": (BUILT, BUILD_TEXT),
    "game": (GAME, "the game's own file: a save or setting from the safe copies (`safe-copies`); an installed mod by installing it "
                   "again (the Companion, or Steam's file check for the Workshop)"),
    "companion": (COMPANION, "D'thorga Companion's own data: close the Companion, then bring it back from its records copy "
                             "(`records`), or delete it so the Companion starts it afresh"),
    "cache": (CACHE, "the kit's derived data: delete it; the tool that made it makes it again"),
    "copies": (OTHER, "a safe copy: the next run of `safe-copies` makes the newest one again from its source; `safe-copies verify` "
                      "finds every damaged one, and an earlier copy does not come back"),
    "notes": (NOTES, "an agent's notes: a safe copy has them (the notes list of `safe-copies`); else written again"),
}


def whose(place, path):
    """What a damaged file is: {kind, comesBack (who writes it and how it comes back), repository, restorable}. `restorable` is
    true when git tracks it and its last commit holds a whole copy, which `zeroed restore --apply` writes back."""
    found = {"kind": OTHER, "comesBack": "look at what made it", "repository": "", "restorable": False}
    try:
        relative = Path(path).relative_to(place.folder).as_posix()
    except ValueError:
        relative = None
    if ".git" in (Path(relative) if relative is not None else Path(path)).parts:
        return dict(found, kind=GIT_STORE, comesBack="git's own file: run `git fsck` in that repository; ask before repairing "
                                                    "anything in .git")
    if place.kind not in REPOSITORY_KINDS or relative is None:
        kind, text = PLACE_KINDS.get(place.kind, (OTHER, found["comesBack"]))
        return dict(found, kind=kind, comesBack=text)
    found["repository"] = str(place.folder)
    ignored = _git(place.folder, "check-ignore", "-q", "--", relative)
    if ignored is not None and ignored.returncode == 0:
        if {p.lower() for p in Path(relative).parts} & BUILD_PARTS or Path(path).suffix.lower() in (".dll", ".pdb", ".cache"):
            return dict(found, kind=BUILT, comesBack=BUILD_TEXT)
        return dict(found, kind=UNTRACKED, comesBack="ignored by git, so git has no copy: whatever writes it makes it again, or "
                                                     "a safe copy has it")
    tracked = _git(place.folder, "ls-files", "--error-unmatch", "--", relative)
    if tracked is None or tracked.returncode != 0:
        return dict(found, kind=UNTRACKED, comesBack="new and never committed, so git has no copy: the session that was writing "
                                                     "it writes it again")
    copy = committed_copy(place.folder, relative)
    if copy is None or copy.count(0) == len(copy):
        return dict(found, kind=COMMITTED, comesBack="git's last commit holds the damage too: an older commit or a safe copy is "
                                                     "needed")
    return dict(found, kind=TRACKED, restorable=True,
                comesBack=f"git has the last committed copy: Put back in D'thorga Companion, `zeroed restore --apply` or `git "
                          f"restore -- {relative}`, if the change since is not wanted; else the session that was writing it redoes "
                          "the change (see the claims board)")


def committed_copy(repository, relative):
    """The last commit's copy of a file, or None when git has none."""
    done = _git(repository, "show", f"HEAD:{relative}")
    return done.stdout if done is not None and done.returncode == 0 else None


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


def scan(places, since, fsck=True, claims=(), progress=None, looks=True, windows=None, board=None):
    """Reads each place's files changed since `since` (seconds since 1970), only those within `windows` when given (cut_windows),
    git's changed files and the claimed ones, and notes on each place what is damaged and (with `looks`) what is worth a look.
    `progress(label, step, of)` hears each place begin. `board` is the claims board, read whatever its age in the place holding it."""
    paths = claimed_paths(claims)
    board = Path(board) if board else None
    for n, place in enumerate(places):
        if progress:
            progress(f"Looking through {place.label}", n, len(places))
        seen = set()
        if place.kind in ("repository", "worktree", "submodule"):     # the files sessions said they were writing
            seen.update(p for p in (place.folder / claimed for claimed, _ in paths) if p.is_file())
        if place.kind in ("repository", "worktree"):
            for path in _changed_in_git(place):
                if path.is_file():
                    seen.add(path)
        for path, _ in _recent(place.folder, since, windows):
            seen.add(path)
        if board is not None and board.parent == place.folder and board.is_file():
            seen.add(board)
        for path in sorted(seen):
            back = None
            try:
                damage, look = judge(path, looks=looks)
            except FileNotFoundError:     # gone since it was listed: a lock or temporary file, not damage
                continue
            except PermissionError:
                damage, look = None, "in use by a program, so it could not be read"
            except OSError as e:
                damage, look = f"cannot be read: {e}", None
            if board is not None and path.parent == board.parent:
                damage, look, back = _judge_board(path, board, damage, look)
                look = look if looks else None
            place.checked += 1
            try:
                relative = path.relative_to(place.folder).as_posix()
            except ValueError:
                relative = str(path)
            if damage:
                by = _claimed_by(relative, paths)
                found = whose(place, path)
                if back:
                    found["comesBack"] = f"the claims board: {back}"
                if by:
                    found["comesBack"] = f"claimed by {by} on the claims board, who was writing it: {found['comesBack']}"
                try:
                    stat = path.stat()
                    size, changed = stat.st_size, stat.st_mtime
                except OSError:
                    size, changed = 0, 0
                place.damaged.append({"path": str(path), "file": relative, "what": damage, "claimedBy": by, "size": size,
                                      "changed": changed, **found})
            elif look:
                place.looks.append({"path": str(path), "file": relative, "what": look})
        if fsck and place.kind in ("repository", "submodule"):
            done = _git(place.folder, "fsck", "--no-dangling", "--no-progress", timeout=1800)
            said = "" if done is None else (done.stdout + done.stderr).decode("utf-8", "replace").strip()
            place.fsck = "could not run" if done is None else ("ok" if done.returncode == 0 and not said else said[:600])
    if progress:
        progress("Done", len(places), len(places))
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
    places = (root_places(args.root) if args.root else
              default_places(environ, home=home, with_games=not args.no_games))
    from .claims import board_file
    scan(places, start.timestamp(), fsck=not args.no_fsck, claims=board_claims(environ), board=board_file(environ))
    from . import workshop_look
    workshop = [] if args.root or args.no_games else workshop_look.look(environ, since=start.timestamp())
    if not args.root:
        from .zeroed import remember_check
        remember_check(environ)
    damaged = [dict(d, place=p.label) for p in places for d in p.damaged]
    looks = [dict(d, place=p.label) for p in places for d in p.looks]
    bad_fsck = [p for p in places if p.fsck and p.fsck != "ok"]
    title = (f"Power cut: {len(damaged)} damaged file{'' if len(damaged) == 1 else 's'}" if damaged else "Power cut: nothing damaged")
    if bad_fsck:
        title += f"; git found faults in {len(bad_fsck)} repositor{'y' if len(bad_fsck) == 1 else 'ies'}"
    if workshop:
        title += f"; {workshop_look.title(workshop)}"
    shown = Report(title)
    shown.lines.append(f"Files changed {why}, and every file git sees as changed. Nothing was changed or deleted.")
    workshop_look.add_to(shown, workshop)
    if damaged:
        shown.section("Damaged, and how each comes back", Table(["Where", "File", "What is wrong", "How it comes back"],
                                                                [[d["place"], d["file"], d["what"], d["comesBack"]] for d in damaged]))
    if bad_fsck:
        shown.section("git fsck found faults", Bullets([f"{p.label}: {p.fsck}" for p in bad_fsck]))
    if looks:
        shown.section("Worth a look (may be the file's own format)", Bullets([f"{d['place']}, {d['file']}: {d['what']}" for d in looks]))
    waiting = [] if args.root else kept_places(environ)
    if waiting:
        shown.section("Places in line, kept for a day", Table(["For", "By", "Command"], [[w["what"], w["by"], w["command"] or ""] for w in waiting]),
                      "A session takes its place up by running the same command again.")
    busy = [p for p in places if p.checked or p.damaged or p.fsck]
    shown.section("What was read", Table(["Place", "Kind", "Files read", "Damaged", "git fsck"],
                                         [[p.label, p.kind, p.checked, len(p.damaged), p.fsck or ""] for p in busy]))
    quiet = len(places) - len(busy)
    if quiet:
        shown.lines.append(f"{quiet} other place{'' if quiet == 1 else 's'} had no file changed since then.")
    data = {"since": start.isoformat(), "cuts": [{k: v.isoformat() for k, v in c.items()} for c in recorded[:1]],
            "damaged": damaged, "worthALook": looks, "workshop": workshop, "waiting": waiting,
            "places": [{"label": p.label, "kind": p.kind, "folder": str(p.folder), "read": p.checked, "damaged": len(p.damaged),
                        "fsck": p.fsck} for p in places]}
    out.write((envelope_text("power-cut", shown, redact, data) if args.json else render_markdown(shown, redact)) + "\n")
    return EXIT_DAMAGED if damaged or bad_fsck or workshop else EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "question": "After a power cut, which files came back empty or full of zero bytes, and how does each come back?",
            "note": "reads only and deletes nothing; exits 1 when a file is damaged, git fsck finds a fault or a Workshop folder "
                    "is gone"}


if __name__ == "__main__":
    sys.exit(main())
