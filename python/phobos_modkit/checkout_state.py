"""`claims files`: whose each changed file of a shared checkout is, and which of its worktrees are behind (1.366.0; phobos-companion's
docs/session-coordination.md, SC39 to SC42).

Two things answer it: the claims board, and the notes `claude-hooks/note-edit.js` makes as a session edits a file: its path, the
session and the time, nothing of the file. They lie beside the board, one file for each session, and count for seven days.

- **An edit made by a script or a shell command leaves no note.** When a file changed again after its last note, the report says so.
- **A note older than the commit that last held the file** says nothing about how it is changed now, and is left out.
- **It only reads**, and never says that a file is safe to throw away.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
import os
from pathlib import Path
import re
import subprocess

from . import agent_programs, claims, claims_run

NOTES = "edit-notes"            # beside the board; note-edit.js writes there
KEPT = timedelta(days=7)
LATER_S = 5.0                   # a file changed so long after its last note was changed by something that leaves none
ONE, NOBODY, TWO = "one", "nobody", "two"
AT_ONCE = 8


class NotACheckout(claims.ClaimError):
    """The folder is no git checkout."""


def _git(folder, *words, timeout=60):
    try:
        done = subprocess.run(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(folder), *words], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


# ---------------------------------------------------------------- the notes

def notes_folder(board):
    return Path(board).with_name(NOTES)


def _key(path):
    return os.path.normcase(os.path.abspath(path))


def read_notes(board, now=None):
    """{file: its last note}, each {path, session, at}, from every session's notes of the last seven days. A line that does not read,
    as one cut short by a crash, is passed over."""
    since, found = (claims._now(now) - KEPT).timestamp(), {}
    try:
        files = sorted(notes_folder(board).glob("*.jsonl"))
    except OSError:
        return found
    for file in files:
        try:
            lines = file.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            try:
                note = json.loads(line)
                at, key = agent_programs.seconds(note["at"]), _key(note["path"])
            except (ValueError, KeyError, TypeError):
                continue
            if at is None or at < since or not isinstance(note.get("session"), dict):
                continue
            if key not in found or at >= agent_programs.seconds(found[key]["at"]):
                found[key] = note
    return found


# ---------------------------------------------------------------- the changed files

def changed_files(top):
    """[(path from the top, git's two letters)] for every changed or new file of a checkout, or None when git cannot say."""
    told = _git(top, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    if told is None:
        return None
    parts, found = told.split("\0"), []
    while parts:
        part = parts.pop(0)
        if len(part) < 4:
            continue
        found.append((part[3:], part[:2]))
        if part[0] in "RC" or part[1] in "RC":
            parts.pop(0)                                        # where it was before
    return found


AND = re.compile(r"\s*(?:,|;|\band\b)\s*")               # between several paths in one claim
CHANGES = {"?": "new", "A": "new", "D": "deleted", "R": "renamed", "U": "in conflict"}


def _change_words(letters):
    return next((CHANGES[c] for c in ("U", "?", "D", "A", "R") if c in letters), "changed")


def _claims_on(held, repository, path):
    """The claims that name a file, or a folder it lies in."""
    path, found = path.casefold(), []
    for claim in held:
        where = None                                            # the repository named once, before the first of several paths
        for part in AND.split(claims.same_thing(claim["what"])):
            words = part.split()
            if not 1 <= len(words) <= 2:
                continue
            where = words[0] if len(words) == 2 else where
            named = words[-1].replace("\\", "/").removeprefix("./")
            if where in (None, repository.casefold()) and (named == path or ("/" in named and path.startswith(named.rstrip("/") + "/"))):
                found.append(claim)
                break
    return found


class Names:
    """What to call the session of a note: the name the board, the line or its runs know it by."""

    def __init__(self, held, line):
        self.known = [(e["session"], e["by"]) for e in [*line["runs"], *line["line"], *held] if isinstance(e.get("session"), dict)]

    def of(self, session):
        name = next((by for known, by in reversed(self.known) if agent_programs.same(known, session)), None)
        return name or f"a session the board does not know ({str(session.get('id'))[:8]})"

    def state(self, session):
        return agent_programs.state(session, [s for s, _ in self.known])


def _judge(top, prefix, repository, path, letters, held, notes, names, now):
    """One changed file: whose it is, and why."""
    file = Path(top) / path
    found = {"path": path, "change": _change_words(letters), "claims": [], "lastEdit": None, "changedLater": False}
    on = _claims_on(held, repository, prefix + path)
    for claim in on:
        state = claims.state_of(claim, held)
        found["claims"].append({"what": claim["what"], "by": claim["by"], "state": state,
                                "words": claims.state_words(state, claim.get("session"), now)})
    note = notes.get(_key(file))
    if note:
        at = agent_programs.seconds(note["at"])
        committed = (_git(top, "log", "-1", "--format=%ct", "--", path) or "").strip()
        if committed.isdecimal() and int(committed) > at:
            note = None
    writer = None
    if note:
        writer = names.of(note["session"])
        mine = next((c for c in on if agent_programs.same(c.get("session"), note["session"])), None)
        writer = mine["by"] if mine else writer
        found["lastEdit"] = {"by": writer, "at": note["at"], "state": names.state(note["session"])}
        try:
            found["changedLater"] = file.stat().st_mtime - at > LATER_S
        except OSError:
            pass                                                # deleted
    holders = list(dict.fromkeys(c["by"] for c in on))
    if len(holders) > 1 or (holders and writer and writer not in holders):
        found["whose"] = TWO
    else:
        found["whose"] = ONE if holders else NOBODY
    found["who"] = list(dict.fromkeys([*holders, *([writer] if writer else [])]))
    return found


# ---------------------------------------------------------------- its worktrees

def _count(folder, words):
    told = (_git(folder, "rev-list", "--count", words) or "").strip()
    return int(told) if told.isdecimal() else None


def mains(top):
    """The main branch of each remote that has one, by its full name, then those of this PC alone. The remote this PC's own main follows comes
    first, then origin, then upstream: the project someone's own copy was made from."""
    usual = (_git(top, "config", "init.defaultBranch") or "").strip()
    names = [n for n in dict.fromkeys(("main", "master", usual)) if n]
    there = set((_git(top, "for-each-ref", "--format=%(refname)", "refs/remotes", *(f"refs/heads/{n}" for n in names)) or "").split())
    remotes = (_git(top, "remote") or "").split()
    local = [n for n in names if f"refs/heads/{n}" in there]
    follows = [(_git(top, "config", f"branch.{n}.remote") or "").strip() for n in local]
    found = [next((ref for name in ("HEAD", *names) if (ref := f"refs/remotes/{remote}/{name}") in there), None)
             for remote in dict.fromkeys([*follows, "origin", "upstream", *remotes]) if remote in remotes]
    found = [ref for ref in found if ref] + [f"refs/heads/{n}" for n in local]
    if not found and len(there) == 1:                           # one branch in all, whatever that is called
        found = list(there)
    return found


def main_branch(top):
    """What the checkout calls its main branch: a remote's, else one of this PC alone (1.376.0), else None. A branch that is merely checked
    out, or the only one that was pushed, is never taken for it while there is one by that name."""
    ref = next(iter(mains(top)), None)
    return ref and ((_git(top, "rev-parse", "--abbrev-ref", ref) or "").strip() or ref.removeprefix("refs/").partition("/")[2])


def trees(top):
    """Every checkout of this repository that is there, its first one first; a bare repository is none."""
    found = []
    for block in (_git(top, "worktree", "list", "--porcelain") or "").split("\n\n"):
        lines = block.splitlines()
        if lines and lines[0].startswith("worktree ") and "bare" not in lines and not any(x.startswith("prunable") for x in lines):
            found.append(Path(lines[0].removeprefix("worktree ")))
    if found and not (found[0] / ".git").exists():              # a submodule's, or one with its store elsewhere: git names the store, not the checkout
        own = (_git(found[0], "rev-parse", "--show-toplevel") or _git(top, "rev-parse", "--show-toplevel") or "").strip()
        found = list({_key(f): f for f in [*([Path(own)] if own else []), *found[1:]]}.values())
    return found


def _one_worktree(folder, main, notes, names):
    files = changed_files(folder)
    top = _key(folder) + os.sep
    inside = [n for key, n in notes.items() if key.startswith(top)]
    last = max(inside, key=lambda n: agent_programs.seconds(n["at"]), default=None)
    return {"folder": str(folder), "behind": main and _count(folder, f"HEAD..{main}"), "ahead": main and _count(folder, f"{main}..HEAD"),
            "unfinished": None if files is None else len(files),
            "lastEdit": {"by": names.of(last["session"]), "at": last["at"], "state": names.state(last["session"])} if last else None}


def worktrees(top, main, notes, names):
    """Every checkout of this repository, this one first: how far behind its main branch, and how many files are unfinished."""
    folders = [f for f in trees(top) if _key(f) != _key(top)]
    with ThreadPoolExecutor(AT_ONCE) as pool:
        return list(pool.map(lambda folder: _one_worktree(folder, main, notes, names), [Path(top), *folders]))


# ---------------------------------------------------------------- all of it

def look(root, board, now=None):
    """The state of the checkout holding `root`, as plain data."""
    top = (_git(root, "rev-parse", "--show-toplevel") or "").strip()
    if not top:
        raise NotACheckout(f"{root} is in no git checkout")
    top = Path(top)
    named, home = claims._repository_of(top.resolve())
    prefix = top.resolve().relative_to(home.resolve()).as_posix()
    prefix = "" if prefix == "." else prefix + "/"              # a submodule's checkout: its files are claimed by the outer repository's name
    held, trouble = claims.board_or_copy(board)
    try:
        line = claims_run.read_line(board)
    except claims_run.LineUnreadable:
        line = claims_run._fresh()
    notes, names = read_notes(board, now), Names(held, line)
    files = changed_files(top)
    if files is None:
        raise NotACheckout(f"git could not say what changed in {top}")
    with ThreadPoolExecutor(AT_ONCE) as pool:
        judged = list(pool.map(lambda f: _judge(top, prefix, named, *f, held, notes, names, now), files))
    main = main_branch(top)
    left = [{"what": c["what"], "by": c["by"], "command": c["run"].get("command")} for c in held if claims_run.left_behind(c, now)]
    return {"repository": named, "root": str(top), "main": main, "files": judged, "worktrees": worktrees(top, main, notes, names),
            "leftBehind": left, "notes": len(notes), "boardTrouble": str(trouble) if trouble else None}
