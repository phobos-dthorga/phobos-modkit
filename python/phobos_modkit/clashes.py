"""clashes: where two agent sessions' unfinished work would clash once both reach main, said before either gets there (1.374.0;
phobos-companion's docs/coordinator.md).

    clashes show                    every place, in every repository on the games list and every one a session at work stands in
    clashes show --root REPO        one repository
    clashes show --mine             only what this session is one side of

It joins every piece of unfinished work with every other one by the rules `land` joins files by (landing_join.py), in memory alone. A piece
is what one checkout or worktree holds that main does not, or a landing that is kept and not done. Three things come of it:

- **A clash**: the two cannot be joined; whoever lands second is stopped there. It names the file, the place and both sessions. Two sessions
  that gave different things one number (a version, a test row) are found so too.
- **A clash with main**: main changed the same place since a piece was begun.
- **Two in one file**: two sessions changed one file of one checkout. Nothing tells their lines apart but they themselves, so `land` asks.

Rules, fixed and the same each time: no AI decides anything here.

- **Who changes theirs**: never the one whose work a landing has taken already; of two landings the later; else whoever changed the file
  last. One whose session is not running is not asked while the other's runs.
- **Work nobody touched for seven days is left out**, and counted. So are the clean copies `land` and the installs make for themselves.
- **It only reads**: it fetches nothing, writes nothing and stops nobody. A session is told what it is one side of by the commands it runs
  itself: `land start` and `land look`, and `claims mine` as it starts.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from itertools import combinations
import os
from pathlib import Path
import re
import sys

from . import agent_programs, checkout_state, claims, claims_run, file_lock, games_list, landing, sessions_report
from .landing_join import Clash, Rules
from .manifest import READS
from .report import Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3
CLASH, MAIN, SHARED = "clash", "main", "shared"
KEPT = timedelta(days=7)
AT_ONCE = 6
SHOWN = 40
TOLD = 5                        # places said to a session at once
OWN_COPY = re.compile(r"[\\/]clean-copies[\\/]|[\\/]land-[0-9a-f]{8}[\\/]", re.I)


# ---------------------------------------------------------------- one piece of unfinished work

class Piece:
    """What one checkout, worktree or landing holds that main does not: its files, each with what it was made from, and whose each is."""

    def __init__(self, kind, name, folder, base):
        self.kind, self.name, self.folder, self.base = kind, name, str(folder), base
        self.files, self.at = {}, {}                            # {path: whose, [{name, id, state, at}]}, {path: when it last changed}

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


def _tree(folder, first, main, since, whose, name):
    """One checkout as a piece, or None when it holds nothing main does not, or nothing touched lately."""
    told = checkout_state.changed_files(folder)
    base = (checkout_state._git(folder, "merge-base", "HEAD", main) or "").strip()
    if told is None or not base:
        return None
    unfinished = {path for path, _ in told}
    found = Piece("checkout" if first else "worktree", name, folder, base)
    committed = _paths(folder, ["diff", "--no-renames", "--name-only", "-z", base, "HEAD"])
    ahead = {}
    if committed:                                               # commits of its own: each file's own time is its last commit's
        when = None
        for line in (checkout_state._git(folder, "log", "--no-renames", "--name-only", "--format=@%ct", f"{base}..HEAD") or "").splitlines():
            if line.startswith("@"):
                when = int(line[1:])
            elif line:
                ahead.setdefault(line, when)
    for path in unfinished | committed:
        try:
            at = os.stat(Path(folder) / path).st_mtime if path in unfinished else ahead.get(path)
        except OSError:
            at = None                                           # deleted: nobody can say when
        found.at[path] = at
    newest = max((at for at in found.at.values() if at), default=0)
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
                    found[session["id"]] = {"name": _name(names, session, titles), "id": session["id"], "state": agent_programs.state(session, others), "at": at}
        if Path(folder) == Path(top):                           # a claim names the repository, so it speaks of the checkout its sessions share
            for claim in checkout_state._claims_on(held, repository, path):
                session = claim.get("session") or {}
                if session.get("id") not in found and not any(claims.same_thing(w["name"]) == claims.same_thing(claim["by"]) for w in found.values()):
                    found[session.get("id") or claim["by"]] = {"name": claim["by"], "id": session.get("id"), "state": claims.state_of(claim, held), "at": None}
        return sorted(found.values(), key=lambda w: w["name"].casefold())
    return of


def _name(names, session, titles):
    known = next((by for one, by in reversed(names.known) if agent_programs.same(one, session)), None)
    return known or titles.get(session.get("id")) or names.of(session)


# ---------------------------------------------------------------- the rehearsal

def _same_people(a, b):
    """Whether one session alone stands on both sides."""
    keys = {w["id"] or w["name"] for w in [*a, *b]}
    return len(keys) == 1 and bool(a) and bool(b)


def _join(rules, path, mine, base, theirs):
    """The join of land, for a submodule too: two pins that differ clash only when no join could tell, which git alone knows."""
    if any(isinstance(side, tuple) for side in (mine, base, theirs)):
        return mine if theirs == base or mine == theirs else theirs
    return rules.join(path, mine, base, theirs)


SIDES = re.compile(r"\bMine: (\".*?\")\. Main's: ", re.S)


def _place(clash, path):
    """The clash's own words without the file's name, which the report gives by itself."""
    return str(clash).removeprefix(f"{path}: ").removeprefix(f"{path} ")


def _changes(a, b, path):
    """Which of two pieces is to change its work (0 or 1), and why; (None, why) where the rules cannot say."""
    kept = [isinstance(p, _Kept) for p in (a, b)]
    if all(kept):
        later = 0 if a.data["began"] > b.data["began"] else 1
        return later, "its landing began later"
    runs = [any(w["state"] != agent_programs.NOT_RUNNING for w in p.who(path)) and bool(p.who(path)) for p in (a, b)]
    if any(kept):
        return kept.index(False), "the other's landing has its files already"
    if runs[0] != runs[1]:
        return runs.index(True), "the other's session is not running"
    times = [p.at.get(path) or 0 for p in (a, b)]
    if times[0] == times[1]:
        return None, "both changed it at the same time"
    return (0 if times[0] > times[1] else 1), "it changed the file last"


def _side(piece, path):
    return {"where": piece.kind, "name": piece.name, "folder": piece.folder, "who": [{k: w[k] for k in ("name", "id", "state")} for w in piece.who(path)],
            "at": _stamp(piece.at.get(path))}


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

    for piece in pieces:
        stopped = [(path, clash) for path in sorted(piece.files) if not piece.base or path in moved[piece.base] for clash in [on_main(piece, path)[1]] if clash]
        if stopped:                                             # one piece, one row: it is brought forward once
            path, clash = stopped[0]
            found.append({"kind": MAIN, "path": path, "place": _place(clash, path), "sides": [_side(piece, path)], "changes": 0,
                          "why": "main holds the other already", "files": [p for p, _ in stopped]})
        if piece.kind != "landing":
            for path, who in piece.files.items():
                if len(who) > 1:
                    found.append({"kind": SHARED, "path": path, "place": None, "sides": [_side(piece, path)], "changes": None,
                                  "why": "numbered" if rules.items_of(path) else "text"})
    for a, b in combinations(pieces, 2):
        # A landing and the checkout it was taken from are one work going on: `land` tells later edits there from the copy it took.
        if (isinstance(a, _Kept) or isinstance(b, _Kept)) and not (isinstance(a, _Kept) and isinstance(b, _Kept)) \
                and checkout_state._key(a.folder) == checkout_state._key(b.folder):
            continue
        for path in sorted(a.files.keys() & b.files.keys()):
            if _same_people(a.who(path), b.who(path)):
                continue
            (first, stopped), (second, also) = on_main(a, path), on_main(b, path)
            try:
                if stopped or also:                             # one of them is stopped by main first; what they are to each other is told from one start alone
                    (mine, base), (theirs, other) = sides(a, path), sides(b, path)
                    if not landing.same(base, other):
                        continue
                    _join(rules, path, mine, base, theirs)
                else:
                    _join(rules, path, first, main_side(path), second)
            except Clash as clash:
                at, why = _changes(a, b, path)
                found.append({"kind": CLASH, "path": path, "place": SIDES.sub(r"The first: \1. The second: ", _place(clash, path)),
                              "sides": [_side(a, path), _side(b, path)], "changes": at, "why": why})
    order = [CLASH, MAIN, SHARED]
    return sorted(found, key=lambda c: (order.index(c["kind"]), c["path"].casefold()))


# ---------------------------------------------------------------- one repository

def look(root, board, now=None, environ=None, titles=None):
    """The rehearsal of one repository, as plain data."""
    top = (checkout_state._git(root, "rev-parse", "--show-toplevel") or "").strip()
    if not top:
        raise checkout_state.NotACheckout(f"{root} is in no git checkout")
    top = landing.main_checkout(Path(top))
    repository, main = claims._repository_of(top.resolve())[0], checkout_state.main_branch(top)
    found = {"repository": repository, "root": str(top), "main": main, "pieces": 0, "old": 0, "clashes": [], "refusal": None}
    if main is None:
        return {**found, "refusal": "it has no main branch on a remote, so nothing is on its way there"}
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
    folders = [Path(f) for f in _worktrees(top) if not OWN_COPY.search(str(f)) or Path(f) == top]

    def one(folder):
        name = "the shared checkout" if folder == top else folder.name
        return _tree(folder, folder == top, main, since, _whose(top, folder, board, names, held, repository, titles), name)

    with ThreadPoolExecutor(AT_ONCE) as pool:
        trees = [t for t in pool.map(one, folders) if t]
    pieces = [t for t in trees if t != "old"]
    others = claims.sessions_on(held)
    for kept in landing.Landing.all(environ):
        if not kept.unfinished or kept.data.get("commit") or landing.main_checkout(Path(kept.data["root"])) != top:
            continue
        sides, session = kept.sides(), kept.data.get("session")
        piece = _Kept(kept.data, sides)
        who = [{"name": kept.data["by"], "id": (session or {}).get("id"), "state": agent_programs.state(session, others), "at": None}]
        began = agent_programs.seconds(kept.data["began"])
        piece.files, piece.at = {p: who for p in sides}, {p: began for p in sides}
        pieces.append(piece)
    return {**found, "pieces": len(pieces), "old": trees.count("old"), "clashes": rehearse(top, main, pieces, rules)}


def _worktrees(top):
    found = []
    for block in (checkout_state._git(top, "worktree", "list", "--porcelain") or "").split("\n\n"):
        lines = block.splitlines()
        if lines and lines[0].startswith("worktree ") and "bare" not in lines and not any(x.startswith("prunable") for x in lines):
            found.append(lines[0].removeprefix("worktree "))
    return found[:1] + sorted(found[1:], key=str.casefold)


def _titles(environ, running=file_lock.running):
    """What each running session is called by its own program."""
    return {s["id"]: s["name"] for s in sessions_report.own_files(sessions_report.own_folder(environ), running)[0] if s["name"]}


def everywhere(environ=None, running=file_lock.running):
    """Every repository to look in when none is named: those on the games list, and those the sessions at work stand in."""
    try:
        listed = [Path(f) for f in games_list.repositories(games_list.games_file(environ=environ))]
    except games_list.GamesListError:
        listed = []                                             # no games list: where the sessions stand is enough
    stands = {s["cwd"] for s in sessions_report.own_files(sessions_report.own_folder(environ), running)[0] if s["cwd"]}
    known, more = {checkout_state._key(f) for f in listed}, []
    for folder in sorted(stands):
        top = (checkout_state._git(folder, "rev-parse", "--show-toplevel") or "").strip()
        if top and checkout_state._key(top) not in known:
            known.add(checkout_state._key(top))
            more.append(Path(top))
    return listed + more


def of_session(clash, session, by=None):
    """Whether a session is one side of a clash."""
    return any((session and w["id"] == session.get("id")) or (by and claims.same_thing(w["name"]) == claims.same_thing(by))
               for side in clash["sides"] for w in side["who"])


def told(root, board, environ=None, session=None, by=None, kinds=(CLASH, SHARED)):
    """What one session is to hear of its repository, a sentence for each place. Never a reason for the command around it to fail."""
    try:
        found = look(root, board, None, environ)["clashes"]
    except (claims.ClaimError, landing.Stopped, OSError, ValueError):
        return []
    mine = [c for c in found if c["kind"] in kinds and of_session(c, session, by)]
    said = [f"{c['path']}: {' and '.join(side_words(s) for s in c['sides'])}. "
            + (f"{c['place'][0].upper()}{c['place'][1:]}. " if c["kind"] == CLASH else "Both changed this one file. ") + f"{next_words(c)}." for c in mine[:TOLD]]
    return said + ([f"And {len(mine) - TOLD} more: clashes show --mine"] if len(mine) > TOLD else [])


# ---------------------------------------------------------------- the words

def side_words(side):
    who = " and ".join(w["name"] + (" (not running)" if w["state"] == agent_programs.NOT_RUNNING else "") for w in side["who"]) or "nobody known"
    where = {"checkout": "", "worktree": f", in the worktree {side['name']}", "landing": f", landing {side['name']}"}[side["where"]]
    return who + where


def next_words(clash):
    """What is to be done about it, in a sentence."""
    if clash["kind"] == SHARED:
        return ("Each lands its own rows of it (land start --rows)" if clash["why"] == "numbered"
                else "Whoever lands first gives a copy with only its own changes (land start --own), or both agree that all of it goes (--whole)")
    if clash["kind"] == MAIN:
        return "Bring the checkout forward (land forward) and mend it there"
    if clash["changes"] is None:
        return "Agree which of you changes it, by a message"
    side = clash["sides"][clash["changes"]]
    who = " and ".join(w["name"] for w in side["who"]) or f"whoever works in {side['name']}"
    return f"{who} changes it: {clash['why']}"


def rows(found):
    return [[c["path"] + (f", and {len(c['files']) - 1} more" if len(c.get("files", ())) > 1 else ""), " / ".join(side_words(s) for s in c["sides"]),
             {SHARED: "Both changed this one file", MAIN: f"main changed it too: {c['place']}"}.get(c["kind"], c["place"]), next_words(c)] for c in found]


COLUMNS = ["File", "Whose", "The place", "What next"]


def _many(count, one, several):
    return f"{count} {one if count == 1 else several}"


def show(folders, board, environ=None, now=None):
    titles = _titles(environ)

    def one(folder):
        try:
            return look(folder, board, now, environ, titles)
        except (claims.ClaimError, landing.Stopped, OSError) as refused:
            return {"repository": Path(folder).name, "root": str(folder), "main": None, "pieces": 0, "old": 0, "clashes": [], "refusal": str(refused)}
    with ThreadPoolExecutor(AT_ONCE) as pool:
        found = list(pool.map(one, folders))
    return sorted({f["root"]: f for f in found}.values(), key=lambda f: (-len(f["clashes"]), f["repository"].casefold()))


def _parser():
    p = argparse.ArgumentParser(prog="clashes", description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("show", help="every place where two sessions' unfinished work would clash, whose it is, and who changes theirs")
    s.add_argument("--root", action="append", metavar="FOLDER", help="only this repository, by any folder in it (repeatable; default: those on the games list and those sessions stand in)")
    s.add_argument("--mine", action="store_true", help="only what the session running this is one side of")
    s.add_argument("--by", metavar="SESSION", help="only what this session is one side of, by its name")
    s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def _show(args, environ):
    folders = args.root or everywhere(environ)
    found = show([Path(f) for f in folders], claims.board_file(environ), environ)
    if args.mine or args.by:
        session = agent_programs.current(environ) if args.mine else None
        if args.mine and not session and not args.by:
            raise claims.ClaimError("this agent program gives no session ID here, so name the session with --by")
        for one in found:
            one["clashes"] = [c for c in one["clashes"] if of_session(c, session, args.by)]
    counts = {kind: sum(c["kind"] == kind for one in found for c in one["clashes"]) for kind in (CLASH, MAIN, SHARED)}
    said = [_many(counts[CLASH], "place where two sessions' work would clash", "places where two sessions' work would clash")] if counts[CLASH] else []
    said += [_many(counts[MAIN], "piece would clash with main", "pieces would clash with main")] if counts[MAIN] else []
    said += [_many(counts[SHARED], "file with two sessions' work in it", "files with two sessions' work in them")] if counts[SHARED] else []
    report = Report("; ".join(said) if said else "Nothing would clash: every piece of unfinished work joins with every other")
    report.lines.append(f"{sum(f['pieces'] for f in found)} pieces of unfinished work tried in {_many(len(found), 'repository', 'repositories')}"
                        + (f"; {sum(f['old'] for f in found)} untouched for seven days left out" if any(f["old"] for f in found) else "") + ".")
    for one in found:
        if one["clashes"]:
            report.section(one["repository"], Table(COLUMNS, rows(one["clashes"][:SHOWN])))
            if len(one["clashes"]) > SHOWN:
                report.sections[-1].blocks.append(f"{len(one['clashes']) - SHOWN} more are left out here; --json has every one.")
    refused = [f"{f['repository']}: {f['refusal']}" for f in found if f["refusal"]]
    if refused:
        report.lines.append("Not looked at: " + "; ".join(refused) + ".")
    return report, {"repositories": found, "counts": counts, "at": claims._now(None).isoformat(timespec="seconds")}


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    try:
        (report, data), code = _show(args, environ), EXIT_OK
    except (claims.ClaimError, landing.Stopped) as refused:
        report, data, code = Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)}, EXIT_REFUSED
    out.write((envelope_text("clashes", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return code


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"show": {"question": "Would any two sessions' unfinished work clash once both land, and who changes theirs?"}}}

if __name__ == "__main__":
    sys.exit(main())
