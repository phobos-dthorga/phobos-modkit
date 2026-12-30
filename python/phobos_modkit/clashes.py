"""clashes: where two agent sessions' unfinished work would clash once both reach main, said before either gets there (1.374.0;
phobos-companion's docs/coordinator.md).

    clashes show                    every place, in every repository on the games list and every one a session works in
    clashes show --root REPO        one repository
    clashes show --mine             only what this session is one side of
    clashes at-edit                 what a hook asks after an edit (claude-hooks/note-edit.js), never typed

It joins every piece of unfinished work with every other one by the rules `land` joins files by (landing_join.py), in memory alone. A piece
is what one checkout or worktree holds that main does not, or a landing that is kept and not done. Three things come of it:

- **A clash**: the two cannot be joined; whoever lands second is stopped there. It names the file, the place and both sessions. Two sessions
  that gave different things one number (a version, a test row) are found so too.
- **A clash with main**: main changed the same place since a piece was begun.
- **Two in one file**: two sessions changed one file of one checkout. Nothing tells their lines apart but they themselves, so `land` asks.

Rules, fixed and the same each time: no AI decides anything here.

- **Who changes theirs**: never the one whose work a landing has taken already; of two landings the later; else whoever changed the file
  last. One whose session is known not to run is not asked while the other's runs. Of a session that only claims the file, no more is said.
- **Where nobody noted or claimed a file, the one running session that stands in that folder is named**, and said to be no more than that: no rule
  goes by it, and it is told nothing for it.
- **A repository with no remote is tried against its own main branch** (1.376.0). One with no main branch at all is not looked at.
- **Work nobody touched for seven days is left out**, and counted. So are the clean copies `land` and the installs make for themselves.
- **It only reads**: it fetches nothing and stops nobody. A session is told what it is one side of by the commands it runs itself,
  `land start` and `land look`, by `claims mine` as it starts, and once for each place right after an edit (`at-edit`, which keeps what it said).
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from itertools import combinations
import json
import os
from pathlib import Path
import re
import sys

from . import agent_programs, checkout_state, claims, claims_run, file_lock, games_list, landing, sessions_report, work_folders
from .landing_join import Clash, Rules
from .manifest import READS, WRITES
from .report import Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3
CLASH, MAIN, SHARED = "clash", "main", "shared"
KEPT = timedelta(days=7)
AT_ONCE = 6
SHOWN = 40
TOLD = 5                        # places said to a session at once
NAMED = 5                       # files of one piece named in one line
CLAIMED = "it holds a claim on the file, and nobody knows who changed it last"
THIS = "this"                   # a landing nobody has started yet, as `land look` asks of one
OWN_COPY = re.compile(r"[\\/]clean-copies[\\/]|[\\/]land-[0-9a-f]{8}[\\/]", re.I)


# ---------------------------------------------------------------- one piece of unfinished work

class Piece:
    """What one checkout, worktree or landing holds that main does not: its files, each with what it was made from, and whose each is."""

    def __init__(self, kind, name, folder, base):
        self.kind, self.name, self.folder, self.base = kind, name, str(folder), base
        self.files, self.at = {}, {}                            # {path: whose, [{name, id, state, at, claim}]}, {path: when it last changed}
        self.head = None                                        # its last commit, where it is a checkout
        self.ahead = False                                      # whether it has commits of its own

    def who(self, path):
        return self.files[path]

    def sides(self, held, path):
        """(what it holds, what that was made from)."""
        return landing.disk_side(self.folder, path), held(self.base, path)


class _Kept(Piece):
    """A landing that is kept and not done: its files as `land start` took them."""

    def __init__(self, data, sides):
        super().__init__("landing", data["id"], data["root"], None)
        self.data, self._sides = data, sides

    def sides(self, held, path):
        return self._sides[path]


def _paths(folder, words):
    return {p for p in (checkout_state._git(folder, *words) or "").split("\0") if p}


def _committed_at(folder, base):
    """{path: when the last commit that touched it was made} for a checkout's own commits."""
    found, when = {}, None
    parts = iter((checkout_state._git(folder, "log", "-z", "--no-renames", "--name-only", "--format=%x00%ct", f"{base}..HEAD") or "").split("\0"))
    for part in parts:
        if not part:                                            # an empty part stands before each commit's time, and no path is empty
            told = next(parts, "").strip()
            when = int(told) if told.isdecimal() else when
        else:
            found.setdefault(part.removeprefix("\n"), when)
    return found


def _gone_about(folder, path):
    """About when a file was taken away: when the folder it lay in last changed. Only good for "lately", never for "who was last"."""
    for parent in (Path(folder) / path).parents:
        try:
            return os.stat(parent).st_mtime
        except OSError:
            continue
    return None


def _tree(folder, first, main, since, whose, name):
    """One checkout as a piece, or None when it holds nothing main does not, or nothing touched lately."""
    base, head = ((checkout_state._git(folder, *words) or "").strip() for words in (("merge-base", "HEAD", main), ("rev-parse", "HEAD")))
    try:
        unfinished = set(landing.changed(folder))
    except (landing.Stopped, OSError):
        return None
    if not base:
        return None
    found = Piece("checkout" if first else "worktree", name, folder, base)
    committed = _paths(folder, ["diff", "--no-renames", "--name-only", "-z", base, "HEAD"])
    ahead = _committed_at(folder, base) if committed else {}    # commits of its own: each file's own time is its last commit's
    found.head, found.ahead, gone = head or None, bool(committed), []
    for path in unfinished | committed:
        try:
            at = os.stat(Path(folder) / path).st_mtime if path in unfinished else ahead.get(path)
        except OSError:
            at = None                                           # deleted: nobody can say when
            gone.append(_gone_about(folder, path))
        found.at[path] = at
    newest = max((at for at in [*found.at.values(), *gone] if at), default=0)
    if newest < since:
        return "old" if unfinished or committed else None
    for path in unfinished | committed:
        found.files[path] = whose(path)
    return found


def _whose(top, folder, board, names, held, repository, titles):
    """Who holds each file of a checkout: every session that claims it or wrote it since its last commit."""
    notes = landing.writers(board, folder)
    others = [s for s, _ in names.known]

    def of(path):
        found = {}
        noted = notes.get(os.path.normcase(path).replace("\\", "/"), {})
        if noted:
            told = (checkout_state._git(folder, "log", "-1", "--format=%ct", "--", path) or "").strip()
            since = int(told) if told.isdecimal() else 0
            for note in noted.values():
                at, session = agent_programs.seconds(note["at"]), note["session"]
                if at >= since:
                    found[session["id"]] = {"name": _name(names, session, titles), "id": session["id"], "state": agent_programs.state(session, others), "at": at,
                                            "claim": False}
        if Path(folder) == Path(top):                           # a claim names the repository, so it speaks of the checkout its sessions share
            for claim in checkout_state._claims_on(held, repository, path):
                session = claim.get("session") or {}
                if session.get("id") not in found and not any(claims.same_thing(w["name"]) == claims.same_thing(claim["by"]) for w in found.values()):
                    found[session.get("id") or claim["by"]] = {"name": claim["by"], "id": session.get("id"), "state": claims.state_of(claim, held), "at": None,
                                                                  "claim": True}    # it said so, and nothing shows it wrote there
        return sorted(found.values(), key=lambda w: w["name"].casefold())
    return of


def _name(names, session, titles):
    known = next((by for one, by in reversed(names.known) if agent_programs.same(one, session)), None)
    return known or titles.get(session.get("id")) or names.of(session)


# ---------------------------------------------------------------- the rehearsal

def _key(who):
    return who["id"] or who["name"]


def _pair(a, b, path):
    """Whose a file is on each side. One that only claims it here and wrote it there stands there alone: the change here is another's."""
    sides = a.who(path), b.who(path)
    wrote = [{_key(w) for w in who if not w.get("claim")} for who in sides]
    return tuple([w for w in who if not (w.get("claim") and _key(w) in there)] for who, there in zip(sides, reversed(wrote)))


def _same_people(a, b):
    """Whether one session alone stands on both sides."""
    return len({_key(w) for w in [*a, *b]}) == 1 and bool(a) and bool(b)


def _join(rules, path, mine, base, theirs):
    """The join of land, for a submodule too: two pins that differ clash only when no join could tell, which git alone knows."""
    if any(isinstance(side, tuple) for side in (mine, base, theirs)):
        return mine if theirs == base or mine == theirs else theirs
    return rules.join(path, mine, base, theirs)


SIDES = re.compile(r"\bMine: (\".*?\")\. Main's: ", re.S)


def _place(clash, path):
    """The clash's own words without the file's name, which the report gives by itself."""
    return str(clash).removeprefix(f"{path}: ").removeprefix(f"{path} ")


def _changes(a, b, path, people):
    """Which of two pieces is to change its work (0 or 1), and why; (None, why) where the rules cannot say."""
    kept = [isinstance(p, _Kept) for p in (a, b)]
    if all(kept):
        later = 0 if a.data["began"] > b.data["began"] else 1
        return later, "its landing began later"
    if any(kept):
        return kept.index(False), "the other's landing has its files already"
    runs = [any(w["state"] != agent_programs.NOT_RUNNING for w in who) for who in people]
    if all(people) and runs[0] != runs[1]:                      # where nobody knows whose a side is, nobody knows whether it runs
        return runs.index(True), "the other's session is not running"
    times = [p.at.get(path) for p in (a, b)]
    if None in times:                                           # one of them took the file away
        return None, "nobody can say who changed it last"
    if times[0] == times[1]:
        return None, "both changed it at the same time"
    last = 0 if times[0] > times[1] else 1
    return last, CLAIMED if people[last] and all(w.get("claim") for w in people[last]) else "it changed the file last"


def _side(piece, path, who=None):
    who = piece.who(path) if who is None else who
    return {"where": piece.kind, "name": piece.name, "folder": piece.folder, "ahead": piece.ahead,
            "who": [{"name": w["name"], "id": w["id"], "state": w["state"], "claim": bool(w.get("claim"))} for w in who], "at": _stamp(piece.at.get(path))}


def _stamp(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="seconds") if seconds else None


def _asked(top, wanted):
    """Many files as commits hold them, by one git: {(commit, path): its bytes, or None when it is not there}. A submodule is left out."""
    wanted = [w for w in wanted if "\n" not in w[1]]
    if not wanted:
        return {}
    told, found, at = landing.git(top, "cat-file", "--batch", data="".join(f"{c}:{p}\n" for c, p in wanted).encode("utf-8")), {}, 0
    for one in wanted:
        end = told.index(b"\n", at)
        head = told[at:end].split(b" ")
        if len(head) >= 3 and head[-2] == b"blob" and head[-1].isdigit():
            size = int(head[-1])
            found[one], at = told[end + 1:end + 1 + size], end + size + 2
        else:                                                   # not there, or a submodule, which only the tree can say
            at = end + 1
            found[one] = landing.tree_side(top, *one)
    return found


def rehearse(top, main, pieces, rules):
    """Every place where two pieces, or a piece and main, would clash, or where one file of one checkout holds two sessions' work."""
    found, texts, brought = [], {}, {}
    moved = {p.base: _paths(top, ["diff", "--no-renames", "--name-only", "-z", p.base, main]) for p in pieces if p.base}
    several = Counter(path for p in pieces for path in p.files)
    blobs = _asked(top, sorted({(p.base, path) for p in pieces if p.base for path in p.files if several[path] > 1 or path in moved[p.base]}
                               | {(main, path) for p in pieces for path in p.files if several[path] > 1 or not p.base or path in moved[p.base]}))

    def held(commit, path):
        return blobs[commit, path] if (commit, path) in blobs else landing.tree_side(top, commit, path)

    def sides(piece, path):
        key = id(piece), path
        if key not in texts:
            texts[key] = piece.sides(held, path)
        return texts[key]

    def main_side(path):
        return held(main, path)

    def on_main(piece, path):
        """A piece's file as it would land now, or the clash that stops it."""
        key = id(piece), path
        if key not in brought:
            mine, base = sides(piece, path)
            try:
                brought[key] = _join(rules, path, mine, base, main_side(path)), None
            except Clash as clash:
                brought[key] = None, clash
        return brought[key]

    def taken(piece, path):
        """The landings begun from a checkout that speak for this file of it: they hold all of it, or it is the work of nobody else. What is to
        be said of the checkout is then said of them. One that took only some rows speaks for nobody else's."""
        if isinstance(piece, _Kept):
            return []
        wrote = {_key(w) for w in piece.who(path) if not w.get("claim")}
        return [k for k in pieces if isinstance(k, _Kept) and path in k.files and checkout_state._key(k.folder) == checkout_state._key(piece.folder)
                and (wrote <= {_key(w) for w in k.who(path)} or landing.same(sides(k, path)[0], sides(piece, path)[0]))]

    def start_of(a, b, common):
        """(the commit two checkouts both hold and main does not, where that one left main), or (None, None): where one was made from the
        other's own commits. Both may have taken main in since, so git gives more than one such commit."""
        both = (checkout_state._git(top, "merge-base", "--all", a.head, b.head) or "").split() if a.ahead and b.ahead else []
        both = next((c for c in both if not landing.is_ancestor(top, c, main)), None)
        fork = (checkout_state._git(top, "merge-base", both, main) or "").strip() if both else ""
        if not fork:
            return None, None
        blobs.update(_asked(top, sorted({(c, path) for c in (both, fork) for path in common} - blobs.keys())))
        return both, fork

    def without_main(side, base, fork, path):
        """A side less what it took in of main since the two had one start: that is main's, not the session's."""
        then = held(fork, path)
        if landing.same(base, then):
            return side
        try:
            return _join(rules, path, side, base, then)
        except Clash:
            return side

    for piece in pieces:
        groups = {}
        for path in sorted(piece.files):
            clash = on_main(piece, path)[1] if not piece.base or path in moved[piece.base] else None
            if clash and not any(on_main(k, path)[1] for k in taken(piece, path)):
                groups.setdefault(frozenset(_key(w) for w in piece.who(path)), []).append((path, clash))
        for stopped in groups.values():                         # one row for one piece's files of the same people: they are brought forward once
            path, clash = stopped[0]
            found.append({"kind": MAIN, "path": path, "place": SIDES.sub(r"This work: \1. Main's: ", _place(clash, path)), "sides": [_side(piece, path)],
                          "changes": 0, "why": "main holds the other already", "files": [p for p, _ in stopped], "main": main, "beside": len(groups) > 1})
        if piece.kind != "landing":
            for path, who in piece.files.items():
                if len(who) > 1:
                    found.append({"kind": SHARED, "path": path, "place": None, "sides": [_side(piece, path)], "changes": None,
                                  "why": "numbered" if rules.items_of(path) else "text"})
    pairs = {}
    for a, b in combinations(pieces, 2):
        # A landing and the checkout it was taken from are one work going on: `land` tells later edits there from the copy it took.
        if (isinstance(a, _Kept) or isinstance(b, _Kept)) and not (isinstance(a, _Kept) and isinstance(b, _Kept)) \
                and checkout_state._key(a.folder) == checkout_state._key(b.folder):
            continue
        # Two that are the same already need no join, and a worktree made from another holds much of the same.
        common = [p for p in sorted(a.files.keys() & b.files.keys()) if not landing.same(sides(a, p)[0], sides(b, p)[0])]
        both, fork = start_of(a, b, common) if common else (None, None)
        for path in common:
            people = _pair(a, b, path)
            if _same_people(*people):
                continue
            (first, stopped), (second, also) = on_main(a, path), on_main(b, path)
            try:
                (mine, base), (theirs, other) = sides(a, path), sides(b, path)
                if both:                                        # what both hold already is no difference between them
                    _join(rules, path, without_main(mine, base, fork, path), held(both, path), without_main(theirs, other, fork, path))
                elif stopped or also:                           # one of them is stopped by main first; what they are to each other is told from one start alone
                    if not landing.same(base, other):
                        continue
                    _join(rules, path, mine, base, theirs)
                else:
                    _join(rules, path, first, main_side(path), second)
            except Clash as clash:
                at, why = _changes(a, b, path, people)
                pairs[id(a), id(b), path] = a, b, {"kind": CLASH, "path": path, "place": SIDES.sub(r"The first: \1. The second: ", _place(clash, path)),
                                                   "sides": [_side(a, path, people[0]), _side(b, path, people[1])], "changes": at, "why": why}
    for (_, _, path), (a, b, clash) in pairs.items():           # a landing's clash is told once, not again of the checkout it was taken from
        if not any((id(x), id(y), path) in pairs for one, other in ((a, b), (b, a)) for k in taken(one, path) for x, y in ((k, other), (other, k))):
            found.append(clash)
    order = [CLASH, MAIN, SHARED]
    return sorted(found, key=lambda c: (order.index(c["kind"]), c["path"].casefold()))


# ---------------------------------------------------------------- one repository

def look(root, board, now=None, environ=None, titles=None, begun=None, running=file_lock.running):
    """The rehearsal of one repository, as plain data. `begun` is a landing nobody has started: (its files, its session, its name)."""
    known = work_folders.first_checkout(root)
    if not known:
        raise checkout_state.NotACheckout(f"{root} is in no git checkout")
    top = known[1]
    repository, main = claims._repository_of(top.resolve())[0], checkout_state.main_branch(top)
    found = {"repository": repository, "root": str(top), "main": main, "pieces": 0, "old": 0, "clashes": [], "refusal": None}
    if main is None:
        return {**found, "refusal": "it has no main branch, so nothing is on its way there; git config init.defaultBranch NAME says which one is"}
    since = (claims._now(now) - KEPT).timestamp()
    held, _ = claims.board_or_copy(board)
    try:
        line = claims_run.read_line(board)
    except claims_run.LineUnreadable:
        line = claims_run._fresh()
    names = checkout_state.Names(held, line)
    titles = _titles(environ) if titles is None else titles
    try:
        rules = landing.Config(top).rules
    except landing.Refused:
        rules = Rules()                                         # no landing.json: git's own join of text
    folders = [f for f in _worktrees(top) if not OWN_COPY.search(str(f)) or f == top]

    def one(folder):
        name = "the shared checkout" if folder == top else folder.name
        return _tree(folder, folder == top, main, since, _whose(top, folder, board, names, held, repository, titles), name)

    with ThreadPoolExecutor(AT_ONCE) as pool:
        trees = [t for t in pool.map(one, folders) if t]
    pieces = [t for t in trees if t != "old"]
    others = claims.sessions_on(held)

    def as_landing(data, sides):
        piece, session = _Kept(data, sides), data.get("session")
        who = [{"name": data["by"], "id": (session or {}).get("id"), "state": agent_programs.state(session, others), "at": None}] if data["by"] else []
        began = agent_programs.seconds(data["began"])
        piece.files, piece.at = {p: who for p in sides}, {p: began for p in sides}
        piece.ahead = any(p.ahead and checkout_state._key(p.folder) == checkout_state._key(piece.folder) for p in pieces)
        return piece

    for kept in landing.Landing.all(environ):
        try:
            if not kept.unfinished or kept.data.get("commit"):
                continue
            its = work_folders.first_checkout(kept.data["root"])
            if its and checkout_state._key(its[1]) == checkout_state._key(top):
                pieces.append(as_landing(kept.data, kept.sides()))
        except (landing.Stopped, OSError, KeyError, IndexError, TypeError):
            continue                                            # its worktree is gone, or it was dropped just now: the others are still told
    if begun:
        sides, session, by = begun
        by = by or (_name(names, session, titles) if session else None)
        pieces.append(as_landing({"id": THIS, "root": str(landing.top_of(root)), "by": by, "session": session, "began": _stamp(claims._now(now).timestamp())}, sides))
    clashes = rehearse(top, main, pieces, rules)
    nobody = [(clash, side) for clash in clashes for side in clash["sides"] if not side["who"] and side["where"] != "landing"]
    if nobody:
        standing = _standing(environ, running)
        for clash, side in nobody:
            there = standing.get(checkout_state._key(side["folder"]), ())
            others = {w["id"] for s in clash["sides"] for w in s["who"]}    # one that works on the other side is no guess for this one
            if len(there) == 1 and there[0]["id"] not in others:
                side["who"] = there
    return {**found, "pieces": len(pieces), "old": trees.count("old"), "clashes": clashes}


def _worktrees(top):
    found = checkout_state.trees(top)
    return found[:1] + sorted(found[1:], key=lambda f: str(f).casefold())


def _standing(environ, running):
    """{checkout: the running sessions that stand in it}. Standing there is no proof of having written there, so each says it only stands."""
    found = {}
    for own in sessions_report.own_files(sessions_report.own_folder(environ), running)[0]:
        top = (checkout_state._git(own["cwd"], "rev-parse", "--show-toplevel") or "").strip() if own["cwd"] else ""
        if top:
            found.setdefault(checkout_state._key(top), []).append({"name": own["name"] or f"a session in {own['folder']}", "id": own["id"],
                                                                   "state": agent_programs.RUNNING, "claim": False, "stands": True})
    return found


def _titles(environ, running=file_lock.running):
    """What each running session is called by its own program."""
    return {s["id"]: s["name"] for s in sessions_report.own_files(sessions_report.own_folder(environ), running)[0] if s["name"]}


def of_session(clash, session, by=None):
    """Whether a session is one side of a clash. One that only stands in the folder is not."""
    return any((session and w["id"] == session.get("id")) or (by and claims.same_thing(w["name"]) == claims.same_thing(by))
               for side in clash["sides"] for w in side["who"] if not w.get("stands"))


def told(root, board, environ=None, session=None, by=None, landed=None, begun=None):
    """What one session is to hear of its repository, a sentence for each place; with a landing's ID, or one not begun, of that landing alone.
    Never a reason for the command around it to fail, so any fault at all is silence."""
    try:
        found = look(root, board, None, environ, begun=begun)["clashes"]
        landed = THIS if begun else landed
        mine = [c for c in found if (any(s["where"] == "landing" and s["name"] == landed for s in c["sides"]) if landed else of_session(c, session, by))]
        return sentences(mine)
    except Exception:
        return []


def sentences(found):
    """A sentence for each place, the first few of them."""
    return ([f"{names_of(c)}: {' and '.join(side_words(s) for s in c['sides'])}. {place_words(c)}. {next_words(c)}." for c in found[:TOLD]]
            + ([f"And {len(found) - TOLD} more: clashes show --mine"] if len(found) > TOLD else []))


# ---------------------------------------------------------------- right after an edit

TOLD_FILE = ".told.json"        # beside a session's edit notes; note-edit.js asks again only when it is some minutes old, and takes old ones away


def _said_before(clash, root, identity):
    """What makes one clash the one already told: the file, the kind of it and who stands there besides. Its lines move with every edit."""
    others = sorted({_key(w) for side in clash["sides"] for w in side["who"] if not w.get("stands")} - {identity}) or sorted(s["name"] for s in clash["sides"])
    return "|".join([str(root), clash["kind"], clash["path"], *others])


def at_edit(data, environ=None, now=None):
    """What a session is to hear right after an edit, or None (the owner's yes of 30 Dec 2026, by card: "Yes, a warning"): what it is one side
    of in that repository and has not been told here. The edit stands, whatever is said."""
    given = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    file, identity = given.get("file_path") or given.get("notebook_path"), str(data.get("session_id") or "")
    if not isinstance(file, str) or not re.fullmatch(r"[\w-]{1,200}", identity) or not agent_programs.asking(data, environ):
        return None
    board = claims.board_file(environ)
    memory = checkout_state.notes_folder(board) / f"{identity}{TOLD_FILE}"
    try:
        before = [str(x) for x in json.loads(memory.read_text(encoding="utf-8"))]
    except (OSError, ValueError, TypeError):
        before = []
    memory.parent.mkdir(parents=True, exist_ok=True)
    memory.write_text(json.dumps(before), encoding="utf-8")     # asked now, whatever comes of it
    found = look((Path(str(data.get("cwd") or ".")) / file).parent, board, now, environ)
    new = {_said_before(c, found["root"], identity): c for c in found["clashes"] if of_session(c, {"id": identity})}
    new = {key: c for key, c in new.items() if key not in before}
    if not new:
        return None
    memory.write_text(json.dumps([*before, *new]), encoding="utf-8")
    return ("Your unfinished work here would clash once it reaches main. Your edit stands and nothing is stopped; it is easier to settle now than "
            "after the wait. This is said once for each:\n- " + "\n- ".join(sentences(list(new.values()))))


# ---------------------------------------------------------------- the words

def names_of(clash):
    """The file a row is about, and the others of it."""
    files = clash.get("files") or [clash["path"]]
    more = files[1:NAMED] + ([f"{len(files) - NAMED} more"] if len(files) > NAMED else [])
    return files[0] + (f", and also {', '.join(more)}" if more else "")


def side_words(side):
    who = " and ".join(w["name"] + (" (works in that folder)" if w.get("stands") else " (not running)" if w["state"] == agent_programs.NOT_RUNNING else "")
                       for w in side["who"]) or "nobody known"
    where = {"checkout": "", "worktree": f", in the worktree {side['name']}",
             "landing": ", this landing" if side["name"] == THIS else f", landing {side['name']}"}[side["where"]]
    return who + where


def place_words(clash):
    """Where in the file it is, or why nobody can tell."""
    if clash["kind"] == MAIN:
        return f"main changed it too: {clash['place']}"
    if clash["kind"] == CLASH:
        return clash["place"][0].upper() + clash["place"][1:]
    only = [w["name"] for w in clash["sides"][0]["who"] if w.get("claim")]
    if only:                                                    # `land` asks all the same: a claim says "leave this to me"
        return f"{' and '.join(only)} {'holds a claim' if len(only) == 1 else 'hold claims'} on it, and nothing shows a change there of that session's own"
    return "Both changed this one file"


def next_words(clash):
    """What is to be done about it, in a sentence."""
    if clash["kind"] == SHARED:
        return ("Each lands its own rows of it (land start --rows)" if clash["why"] == "numbered"
                else "Whoever lands first gives a copy with only its own changes (land start --own), or both agree that all of it goes (--whole)")
    if clash["kind"] == MAIN:
        side, main = clash["sides"][0], clash.get("main") or "main"
        if side["where"] == "landing":
            return f"{landing.brought_forward(main, side.get('ahead'))}. Then land resume"
        if side.get("ahead"):
            return f"Commit there what is unfinished in the files main changed too, then merge {main} into it, and git shows the place"
        waits = ". land forward waits until the other session's files here join too" if clash.get("beside") and main == landing.MAIN else ""
        return landing.brought_forward(main) + waits
    if clash["changes"] is None:
        return "Agree which of you changes it, by a message"
    side = clash["sides"][clash["changes"]]
    who = " and ".join(w["name"] + (", who works in that folder," if w.get("stands") else "") for w in side["who"]) or f"whoever works in {side['name']}"
    return f"{who} changes it: {clash['why']}"


def rows(found):
    return [[names_of(c), " / ".join(side_words(s) for s in c["sides"]),
             place_words(c), next_words(c)] for c in found]


COLUMNS = ["File", "Whose", "The place", "What next"]


def _many(count, one, several):
    return f"{count} {one if count == 1 else several}"


def show(folders, board, environ=None, now=None):
    titles = _titles(environ)

    def one(folder):
        try:
            return look(folder, board, now, environ, titles)
        except (claims.ClaimError, landing.Stopped, OSError, ValueError, KeyError) as refused:
            return {"repository": Path(folder).name, "root": str(folder), "main": None, "pieces": 0, "old": 0, "clashes": [], "refusal": str(refused)}
    with ThreadPoolExecutor(AT_ONCE) as pool:
        found = list(pool.map(one, folders))
    return sorted({f["root"]: f for f in found}.values(), key=lambda f: (-len(f["clashes"]), f["repository"].casefold()))


def _parser():
    p = argparse.ArgumentParser(prog="clashes", description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("show", help="every place where two sessions' unfinished work would clash, whose it is, and who changes theirs")
    s.add_argument("--root", action="append", metavar="FOLDER", help="only this repository, by any folder in it (repeatable; default: those on the games list and those sessions work in)")
    s.add_argument("--mine", action="store_true", help="only what the session running this is one side of")
    s.add_argument("--by", metavar="SESSION", help="only what this session is one side of, by its name")
    s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    sub.add_parser("at-edit", help="what claude-hooks/note-edit.js asks after an edit: the hook's input on standard input, its answer on standard output")
    return p


def _show(args, environ):
    folders = args.root or work_folders.everywhere(environ)
    found = show([Path(f) for f in folders], claims.board_file(environ), environ)
    if args.mine or args.by:
        session = agent_programs.current(environ) if args.mine else None
        if args.mine and not session and not args.by:
            raise claims.ClaimError("this agent program gives no session ID here, so name the session with --by")
        for one in found:
            one["clashes"] = [c for c in one["clashes"] if of_session(c, session, args.by)]
    counts = {kind: sum(c["kind"] == kind for one in found for c in one["clashes"]) for kind in (CLASH, SHARED)}
    counts[MAIN] = len({(one["root"], *(c["sides"][0][part] for part in ("where", "name", "folder"))) for one in found for c in one["clashes"] if c["kind"] == MAIN})
    said = [_many(counts[CLASH], "place where two sessions' work would clash", "places where two sessions' work would clash")] if counts[CLASH] else []
    said += [_many(counts[MAIN], "piece would clash with main", "pieces would clash with main")] if counts[MAIN] else []
    said += [_many(counts[SHARED], "file with two sessions' work in it", "files with two sessions' work in them")] if counts[SHARED] else []
    refused = [f"{f['repository']}: {f['refusal']}" for f in found if f["refusal"]]
    nothing = ("Nothing could be looked at" if len(refused) == len(found) else "Nothing of this session's would clash" if args.mine or args.by
               else "Nothing would clash: every piece of unfinished work joins with every other")
    report = Report(("; ".join(said) or nothing) + (f"; {_many(len(refused), 'repository', 'repositories')} not looked at" if refused and len(refused) < len(found) else ""))
    report.lines.append(f"{_many(sum(f['pieces'] for f in found), 'piece', 'pieces')} of unfinished work tried in {_many(len(found), 'repository', 'repositories')}"
                        + (f"; {sum(f['old'] for f in found)} untouched for seven days left out" if any(f["old"] for f in found) else "") + ".")
    for one in found:
        if one["clashes"]:
            report.section(one["repository"], Table(COLUMNS, rows(one["clashes"][:SHOWN]), widths={0: 400, 3: 400}))
            if len(one["clashes"]) > SHOWN:
                report.sections[-1].blocks.append(f"{len(one['clashes']) - SHOWN} more are left out here; --json has every one.")
    if refused:
        report.lines.append("Not looked at: " + "; ".join(refused) + ".")
    return report, {"repositories": found, "counts": counts, "at": claims._now(None).isoformat(timespec="seconds")}


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    if args.report == "at-edit":
        try:
            words = at_edit(json.loads(sys.stdin.buffer.read().decode("utf-8")), environ)
        except (claims.ClaimError, landing.Stopped, OSError, ValueError, KeyError, AttributeError):
            words = None                                        # a hook has nobody to tell of a fault
        if words:
            out.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": words}}))
        return EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    try:
        (report, data), code = _show(args, environ), EXIT_OK
    except (claims.ClaimError, landing.Stopped, games_list.GamesListError) as refused:
        report, data, code = Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)}, EXIT_REFUSED
    out.write((envelope_text("clashes", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return code


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"show": {"question": "Would any two sessions' unfinished work clash once both land, and who changes theirs?"},
                        "at-edit": {"effect": WRITES, "note": "notes which clashes a session was told of, so each is said once"}}}

if __name__ == "__main__":
    sys.exit(main())
