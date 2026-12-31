"""What a player can point at against what the guide's pages cover, and which pages are older than what they cover (1.380.0;
docs/guide.md). Both read config/guide.json's own keys:

    "coverage": {"game": "rimworld", "mods": "mods/*", "leaveOut": {"ExampleThing_*": "why it needs no page"},
                 "windows": {"files": "src/**/*.cs", "name": "GuideName *=> *\\"([^\\"]+)\\""}},
    "code": {"kettles": ["src/Kettles"]},
    "readAgain": {"kettles": "2026-12-31"}

`coverage` names the game whose adapter (games/<game>/guide_things.py) lists the things, where the mods lie, the things no page
is wanted for, each with why, and how a window's name is found in the code. `code` names the folders, files or patterns of files
(* for any run of letters in one name, ** for any folders) a page also tells about, and `readAgain` the day a page was read again and still held. Game-free.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from fnmatch import fnmatchcase
from importlib import import_module
from pathlib import Path, PurePosixPath
import re

from ..changes import git
from .pages import CONFIG, GuideError

WINDOW = "window "
MARK = "\x1e"


@dataclass(frozen=True)
class Thing:
    """Something of ours a player meets: a machine, an item, a research project, a window."""
    name: str               # the game's name for it, as a covers line writes it
    label: str
    kind: str               # in plain words: building, item, vehicle, research
    mod: str
    file: str               # relative to the repository


@dataclass
class Reading:
    things: list
    known: set = field(default_factory=set)     # every name of ours, met by players or not
    notes: list = field(default_factory=list)
    partial: bool = False                       # read without the game, so some of our things could not be told from its own


@dataclass
class Coverage:
    covered: int
    left_out: int
    missing: list           # Thing
    faults: list            # rows of leaveOut that name nothing, or something a page covers
    unknown: list           # (page, name): a covers line that names nothing of ours


def adapter(game):
    """The game's guide_things module, or None when the kit has none for it (a game's tools may be installed apart)."""
    try:
        return import_module(f"..games.{game}.guide_things", __package__)
    except ImportError:
        return None


def matches(pattern, name):
    """A covers line's pattern against a name: * stands for any run of letters, and nothing else is special."""
    return fnmatchcase(name, re.sub(r"([\[?])", r"[\1]", pattern))


def windows(root, asked):
    """The windows whose code gives the guide a name, as Things."""
    if not asked:
        return []
    try:
        wanted = re.compile(asked["name"])
        files = asked["files"]
    except (KeyError, TypeError, re.error) as error:
        raise GuideError(f"{CONFIG}: coverage.windows needs files, a pattern of paths, and name, an expression ({error})") from None
    found = {}
    for path in sorted(Path(root).glob(files)):
        if "obj" in path.parts or "bin" in path.parts:
            continue
        for match in wanted.finditer(path.read_text(encoding="utf-8-sig", errors="replace")):
            relative = path.relative_to(root)
            name = WINDOW + match.group(1)
            found.setdefault(name, Thing(name, path.stem, "window", relative.parts[1] if len(relative.parts) > 2 else "",
                                         relative.as_posix()))
    return list(found.values())


def judge(pages, things, leave_out, known=(), partial=False):
    """Every thing against the pages' covers lines and the things left out on purpose. `partial`: some of `known` may be things too, so a row of
    leaveOut that names one of those is no fault."""
    patterns = [(page.name, name) for page in pages for cover in page.covers for name in cover.names]
    covered, left, missing, used, both = 0, 0, [], set(), set()
    for thing in things:
        by_page = any(matches(p, thing.name) for _, p in patterns)
        spared = [p for p in leave_out if matches(p, thing.name)]
        used.update(spared)
        if by_page:
            covered += 1
            both.update(p for p in spared if p == thing.name)
        elif spared:
            left += 1
        else:
            missing.append(thing)
    faults = [f"{p}: no thing of ours is called this; take it out of leaveOut" for p in leave_out
              if p not in used and not (partial and any(matches(p, n) for n in known))]
    faults += [f"{p}: a page covers it now; take it out of leaveOut" for p in sorted(both)]
    faults += [f"{p}: leaveOut gives no reason" for p, why in leave_out.items() if not str(why).strip()]
    names = {*known, *(t.name for t in things)}
    unknown = sorted((page, p) for page, p in patterns if not any(matches(p, n) for n in names)) if names else []
    return Coverage(covered, left, sorted(missing, key=lambda t: (t.mod, t.kind, t.name)), faults, unknown)


def options(raw):
    """config/guide.json's coverage key, or an error in words when it is absent."""
    asked = raw.get("coverage")
    if not isinstance(asked, dict) or not asked.get("game"):
        raise GuideError(f'{CONFIG} has no "coverage" naming a game, so which things need a page cannot be told')
    return asked


# ---------------------------------------------------------------- pages older than what they tell about

@dataclass(frozen=True)
class Commit:
    hash: str
    day: str
    subject: str


@dataclass
class Stale:
    page: str
    since: str              # the day the page last changed, or was read again
    commits: list           # Commit, newest first
    files: list             # what they changed, of the files the page tells about


def sources(pages, things, code):
    """{page: the files and folders it tells about}: where the things its covers lines name are written, and the code the
    configuration names."""
    found = {page.name: set(code.get(page.name, ())) for page in pages}
    for page in pages:
        patterns = [n for c in page.covers for n in c.names]
        found[page.name].update(t.file for t in things if t.file and any(matches(p, t.name) for p in patterns))
    return found


def history(root):
    """Every commit on this branch as (Commit, the files it changed), newest first."""
    out = git(root, "log", "--no-merges", "--name-only", f"--format={MARK}%H%x1f%cs%x1f%s")
    commits = []
    for entry in out.split(MARK)[1:]:
        head, _, files = entry.partition("\n")
        parts = head.split("\x1f")
        commits.append((Commit(*parts[:3]), [f for f in files.splitlines() if f]))
    return commits


def _under(file, wanted):
    return any(PurePosixPath(file).full_match(w) if "*" in w else file == w or file.startswith(w.rstrip("/") + "/") for w in wanted)


def stale(pages, wanted, commits, read_again):
    """The pages with commits to what they tell about since they last changed, the longest behind first. A commit that changed
    the page too ends the count, and so does the day a page was read again. A commit that changed more than half the pages at
    once is a sweep (links, spelling), which nobody makes to bring a page up to date, so it does not end the count."""
    files_of_pages = {p.file for p in pages}
    sweeps = {c.hash for c, files in commits if len(pages) > 3 and len(files_of_pages.intersection(files)) * 2 > len(pages)}
    result = []
    for page in pages:
        again = read_again.get(page.name, "")
        own = [i for i, (_, files) in enumerate(commits) if page.file in files]
        end = next((i for i in own if commits[i][0].hash not in sweeps), own[-1] if own else len(commits))
        since = max(again, commits[end][0].day) if end < len(commits) else again
        behind, touched = [], set()
        for commit, files in commits[:end]:
            if again and commit.day <= again:
                continue
            hits = [f for f in files if _under(f, wanted[page.name])]
            if hits:
                behind.append(commit)
                touched.update(hits)
        if behind:
            result.append(Stale(page.name, since, behind, sorted(touched)))
    return sorted(result, key=lambda s: (-len(s.commits), s.page))


def check_config(raw, pages, root):
    """What is wrong with the code and readAgain keys, as messages."""
    names, faults = {p.name for p in pages}, []
    for key in ("code", "readAgain"):
        faults += [f"{CONFIG}: {key} names {n}, which is no page of the guide" for n in raw.get(key) or {} if n not in names]
    for name, wanted in (raw.get("code") or {}).items():
        faults += [f"{CONFIG}: code gives {name} the path {w}, which is not there" for w in wanted
                   if not (any(Path(root).glob(w)) if "*" in w else (Path(root) / w).exists())]
    for name, day in (raw.get("readAgain") or {}).items():
        try:
            date.fromisoformat(day)
        except (TypeError, ValueError):
            faults.append(f"{CONFIG}: readAgain gives {name} the day {day!r}; write it as 2026-12-31")
    return faults
