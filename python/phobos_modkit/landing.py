"""land: a session's finished work checked, committed and pushed to main as one command (1.369.0; phobos-companion's
docs/session-coordination.md, sc-s6).

    land start --by SESSION -F MESSAGE [--lands X] [--after Y] -- PATH...   keeps those files' changes, waits in the line, checks, commits, pushes
    land resume --by SESSION                    goes on with this checkout's landing after a mended fault or a crash
    land look -- PATH...                        what start would do, and what it would refuse; changes nothing
    land list                                   the landings kept here: where each stands, and what stopped it
    land drop ID                                forgets one that will not go on; no file of the checkout is touched
    land forward                                brings a checkout up to its main, keeping everybody's unfinished lines

What a repository's landing needs is data, config/landing.json: its gate, and how its own files are joined (landing_join.py).

- **From the checkout itself when only this session has work there**, else from a lasting clean worktree (in `cleanCopiesPath`), made with
  git's file watcher off. Which of the two is judged when the turn comes, and said.
- **The files are kept as they are at `start`**, so the checkout is free for the next piece of work at once.
- **A file two sessions changed is never split by guess.** It is refused at `start`, naming who: `--rows` takes a session's own rows of a
  numbered list, `--own PATH=COPY` a copy the session made itself, `--whole PATH` says that all of it goes.
- **A named file of which nothing would land is never dropped in silence** (1.394.2): it is refused, or said where only its folder was named.
  `--rows` cuts only lists numbered by plain whole numbers; a changelog, whose things are versions, is taken as any other file.
- **The quick checks come before the wait** (1.384.0, slice sc-s11): the files joined with main in a small clean copy of their own, and the steps
  the gate marks `quick` run there. A fault stops the landing in seconds. The whole gate still decides, in its turn.
- **A file this session changed and did not name is said** (1.388.0, slice cc-s27): at once, in `look`, and again where the landing stops, since the
  file left out is often why. It holds nothing up. A change made by a script leaves no note, so only a claim can tell of that one.
- **main moved**: joined and checked again, twice at most.
- **The shared checkout is then brought forward**: its unfinished files keep every line they have. A place both changed stops that step
  alone, with nothing written.
- **Never `--no-verify`, never a force-push.** Every step is written down, so `resume` goes on from there.
"""
from __future__ import annotations

import argparse
from datetime import timedelta
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import time

from . import agent_programs, checkout_state, claims, claims_line, claims_run, file_lock, installs_committed, this_pc
from .files import atomic_write
from .landing_join import Clash, Rules, is_text, lf
from .manifest import READS, RUNS, WRITES
from .paths import resolve
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_STOPPED, EXIT_USAGE, EXIT_REFUSED = 0, 1, 2, 3
CONFIG = Path("config") / "landing.json"
PC = "PC heavy run"
AGAIN = 2                       # how often a landing is joined and checked again because main moved
KEPT = timedelta(days=7)        # a finished landing's record, and what stood in a file before it was joined
STOPS_KEPT = 20
LANDING = "PHOBOS_LANDING"      # which landing the command in the turn is for: never in its words, so its usual time can be told
MODULE = "160000"
HERE, COPY = "checkout", "copy"
LOCKED = re.compile(r"index\.lock|Unable to create|could not lock", re.I)


class Refused(claims.ClaimError):
    """Not begun, with the reason in words."""


class Stopped(Exception):
    """A landing that cannot go on by itself, with the place in words. What was done stays written down."""


class Moved(Exception):
    """main moved before the push."""


# ---------------------------------------------------------------- git

def git(folder, *words, data=None, ok=(0,), tries=40):
    """git's output as bytes; Stopped when it fails. Another git holding the index for a moment is waited for."""
    command = ["git", "-c", "core.fsmonitor=false", "-c", "core.quotepath=false", "-c", "core.longpaths=true", "-C", str(folder), *words]
    # A hook's own variables would send this to another repository; paths are words, never patterns.
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_PREFIX")}
    env.update(GIT_LITERAL_PATHSPECS="1", GIT_TERMINAL_PROMPT="0")
    for attempt in range(tries):
        done = subprocess.run(command, capture_output=True, env=env, **({"input": data} if data is not None else {"stdin": subprocess.DEVNULL}))
        if done.returncode in ok:
            return done.stdout
        said = done.stderr.decode("utf-8", "replace").strip()
        if attempt == tries - 1 or not LOCKED.search(said):
            raise Stopped(f"git {words[0]} failed: {said[-600:] or done.stdout.decode('utf-8', 'replace').strip()[-600:]}")
        time.sleep(0.25)
    raise AssertionError


def line(folder, *words):
    return git(folder, *words).decode("utf-8", "replace").strip()


def is_ancestor(folder, older, newer):
    try:
        git(folder, "merge-base", "--is-ancestor", older, newer)
        return True
    except Stopped:
        return False


def nul(raw):
    return [part for part in raw.decode("utf-8", "replace").split("\0") if part]


def tree_side(folder, commit, path):
    """A file as a commit holds it: its bytes, None when it is not there, or ("module", commit) for a submodule."""
    told = nul(git(folder, "ls-tree", "-z", commit, "--", path))
    if not told:
        return None
    mode, _, sha = told[0].split("\t")[0].split(" ")
    return ("module", sha) if mode == MODULE else git(folder, "cat-file", "blob", sha)


def disk_side(folder, path):
    """A file as it lies in a checkout."""
    file = Path(folder) / path
    if (file / ".git").exists():
        return "module", line(file, "rev-parse", "HEAD")
    return file.read_bytes() if file.is_file() else None


def same(a, b):
    if a == b or not (isinstance(a, bytes) and isinstance(b, bytes)):
        return a == b
    return is_text(a) and is_text(b) and lf(a) == lf(b)


def changed(folder):
    """Every path of a checkout that differs from its last commit, new ones too."""
    return sorted({entry[3:] for entry in nul(git(folder, "--no-optional-locks", "status", "--porcelain=v1", "-z", "--no-renames",
                                                  "--untracked-files=all", "--ignore-submodules=dirty"))})


def write(folder, path, side):
    """Writes a file in the line endings it has there; None takes it away. A submodule is left to git."""
    file = Path(folder) / path
    if side is None:
        file.unlink(missing_ok=True)
    elif isinstance(side, bytes):
        crlf = file.is_file() and b"\r\n" in file.read_bytes() and b"\0" not in side
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(lf(side).replace(b"\n", b"\r\n") if crlf else side)


# ---------------------------------------------------------------- what a repository says of itself

class Config:
    def __init__(self, top):
        try:
            read = json.loads((Path(top) / CONFIG).read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise Refused(f"{Path(top).name} has no {CONFIG.as_posix()}, which names its gate: docs/landing.md shows one") from None
        except ValueError as error:
            raise Refused(f"{CONFIG.as_posix()} does not read: {error}") from None
        if not isinstance(read, dict) or not isinstance(read.get("gate") or {}, dict):
            raise Refused(f"{CONFIG.as_posix()} does not read: it is no object that names a gate")
        self.gate = read.get("gate") or {}
        if not self.gate.get("run"):
            raise Refused(f"{CONFIG.as_posix()} names no gate")
        self.quick = read.get("quick") or {}
        if not isinstance(self.quick, dict) or (self.quick and not self.quick.get("run")):
            raise Refused(f"{CONFIG.as_posix()} does not read: its quick names no command to run")
        self.setup, self.prepare = read.get("setup") or [], read.get("prepare") or []
        self.lend, self.touch = read.get("lend") or [], read.get("touch") or []
        try:
            self.rules = Rules(read.get("items") or (), read.get("versions") or (), bool(self.prepare), read.get("both") or (), read.get("lists") or (),
                               read.get("adds") or ())
        except (re.error, KeyError, TypeError, AttributeError, ValueError) as error:
            raise Refused(f"{CONFIG.as_posix()} does not read: {error!r} among its items, versions, both, lists or adds") from None


# ---------------------------------------------------------------- the records

def landings_folder(environ=None):
    base = resolve(*installs_committed.CLEAN, None, None, environ)
    if base is None:
        from . import cache
        base = cache.folder(installs_committed.CLEAN_FOLDER, environ=environ)
    return Path(base) / "landings"


class Landing:
    """One landing, written down after every step. Its files lie beside it by number, so no path is too long."""

    def __init__(self, folder, data):
        self.folder, self.data = Path(folder), data

    ALWAYS = ("id", "root", "repository", "by", "stage", "message")

    @staticmethod
    def all(environ=None):
        """Every landing kept here. A record that does not read, or lacks what each has, is passed over by every reader."""
        found = []
        for file in sorted(landings_folder(environ).glob("*/landing.json")):
            try:
                read = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(read, dict) and all(isinstance(read.get(name), str) for name in Landing.ALWAYS):
                found.append(Landing(file.parent, read))
        return found

    def save(self, **fields):
        self.data.update(fields)
        self.folder.mkdir(parents=True, exist_ok=True)
        atomic_write(self.folder / "landing.json", (json.dumps(self.data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))

    def did(self, words):
        """Notes a step, and says it."""
        self.save(steps=[*self.data.get("steps", []), {"at": claims_run._stamp(), "what": words}])
        print(f"land: {words}", flush=True)

    def keep_side(self, side):
        """Keeps one copy of a file; returns how to find it again."""
        if side is None or not isinstance(side, bytes):
            return {"gone": True} if side is None else {"module": side[1]}
        name = hashlib.sha256(side).hexdigest()[:20]
        (self.folder / "files").mkdir(parents=True, exist_ok=True)
        (self.folder / "files" / name).write_bytes(side)
        return {"file": name}

    def side(self, kept):
        if kept.get("gone"):
            return None
        return ("module", kept["module"]) if "module" in kept else (self.folder / "files" / kept["file"]).read_bytes()

    def sides(self):
        """{path: (mine, base)}."""
        return {f["path"]: (self.side(f["mine"]), self.side(f["base"])) for f in self.data["files"]}

    def keep_files(self, sides):
        self.save(files=[{"path": p, "mine": self.keep_side(mine), "base": self.keep_side(base)} for p, (mine, base) in sorted(sides.items())])

    def stopped_by(self, why):
        """Writes a stop down, with those before it, so that the same one twice can be told; and returns what to say of a file left out."""
        stop = {"at": claims_run._stamp(), "why": str(why)}
        self.save(stopped=stop, stops=[*self.data.get("stops", []), stop][-STOPS_KEPT:])
        left = self.data.get("notNamed")
        return (f"\nland: NOT NAMED, and it may be why: you changed {_and_more(left)} too. `land resume` takes only what was named: land drop {self.data['id']}, "
                "then land start with every file of yours") if left else ""

    @property
    def unfinished(self):
        return self.data["stage"] != "done"


def tidy(environ=None):
    """Drops the records of landings that ended over a week ago."""
    for landing in Landing.all(environ):
        if not landing.unfinished and (claims_run._since(landing.data.get("ended")) or 0) > KEPT.total_seconds():
            shutil.rmtree(landing.folder, ignore_errors=True)


# ---------------------------------------------------------------- whose

def writers(board, top):
    """{file from the top: {session ID: its last note}} of the edit notes: every session that wrote each file, not only the last."""
    found, start = {}, checkout_state._key(top) + os.sep
    for file in sorted(checkout_state.notes_folder(board).glob("*.jsonl")):
        for text in file.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                note = json.loads(text)
                key = checkout_state._key(note["path"])
                identity = note["session"]["id"]
                at = agent_programs.seconds(note["at"])
            except (ValueError, KeyError, TypeError):
                continue
            if at is not None and key.startswith(start):
                found.setdefault(key[len(start):].replace("\\", "/"), {})[identity] = note
    return found


class Whose:
    """Which changed files of a checkout are this session's alone."""

    def __init__(self, top, board, by, session):
        self.top, self.by, self.session = Path(top), " ".join(str(by or "").split()), session
        held, _ = claims.board_or_copy(board)
        try:
            kept = claims_run.read_line(board)
        except claims_run.LineUnreadable:
            kept = claims_run._fresh()
        self.held, self.names, self.notes = held, checkout_state.Names(held, kept), writers(board, top)
        self.repository = claims._repository_of(self.top.resolve())[0]

    def _mine(self, session, by):
        return agent_programs.same(session, self.session) is True or (bool(self.by) and by == self.by)

    def others(self, path):
        """The other sessions that claim a file or edited it since it was last committed, by name."""
        found = [c["by"] for c in checkout_state._claims_on(self.held, self.repository, path) if not self._mine(c.get("session"), c["by"])]
        notes = self.notes.get(os.path.normcase(path).replace("\\", "/"), {})
        if notes:
            told = line(self.top, "log", "-1", "--format=%ct", "--", path)
            since = int(told) if told.isdecimal() else 0
            for note in notes.values():
                name = self.names.of(note["session"])
                if agent_programs.seconds(note["at"]) >= since and not self._mine(note["session"], name):
                    found.append(name)
        return list(dict.fromkeys(found))

    def mine(self, path):
        """Whether this session, and nobody else, is known to hold or have edited a file."""
        if self.others(path):
            return False
        claimed = checkout_state._claims_on(self.held, self.repository, path)
        noted = self.notes.get(os.path.normcase(path).replace("\\", "/"), {})
        return bool(claimed) or any(self._mine(n["session"], self.names.of(n["session"])) for n in noted.values())

    def touched(self, path):
        """Whether this session claims a file, or edited it since it was last committed, whoever else did."""
        if any(self._mine(c.get("session"), c["by"]) for c in checkout_state._claims_on(self.held, self.repository, path)):
            return True
        noted = [agent_programs.seconds(n["at"]) for n in self.notes.get(os.path.normcase(path).replace("\\", "/"), {}).values()
                 if self._mine(n["session"], self.names.of(n["session"]))]
        if not noted:
            return False
        told = line(self.top, "log", "-1", "--format=%ct", "--", path)
        return max(noted) >= (int(told) if told.isdecimal() else 0)


def not_named(top, whose, named, environ=None):
    """The changed files this session touched and did not name, but for those another landing of its own holds."""
    held = {f["path"] for x in Landing.all(environ) if x.unfinished and Path(x.data["root"]) == Path(top) and whose._mine(x.data.get("session"), x.data["by"])
            for f in x.data.get("files", ())}
    return [p for p in changed(top) if p not in named and p not in held and whose.touched(p)]


def _and_more(paths, most=8):
    return ", ".join(paths[:most]) + (f" and {len(paths) - most} more" if len(paths) > most else "")


# ---------------------------------------------------------------- taking the files

def top_of(root):
    try:
        return Path(line(root, "rev-parse", "--show-toplevel"))
    except Stopped:
        raise Refused(f"{root} is in no git checkout") from None


def has_rows(rule, path, *sides):
    """Whether a list's things are known by plain whole numbers, which is what --rows gives. A changelog's are versions, another list's file names."""
    return any(name is not None and name.isdecimal() for side in sides if isinstance(side, bytes)
               for name, _ in rule.split(path, lf(side).decode("utf-8")))


def own_rows(rule, path, mine, base, rows):
    """A numbered list with only this session's rows changed: the rest as the last commit has it."""
    before, now = ("" if side is None else lf(side).decode("utf-8") for side in (base, mine))
    was, new = ({n: t for n, t in rule.split(path, text) if n is not None} for text in (before, now))
    words = ["".join(t for n, t in rule.split(path, text) if n is None) for text in (before, now)]
    if words[0] != words[1]:
        raise Refused(f"{path}: words outside its rows changed too, and --rows cannot say whose they are. Give your own copy: --own {path}=FILE")
    left = {n for n in {*was, *new} if n not in rows}
    # Everybody else's rows are given their old text on both sides, so only the wanted ones differ.
    kept = "".join(t if n is None or n not in left else was.get(n, "") for n, t in rule.split(path, now))
    lost = [n for n in left if n in was and n not in new]
    if lost:
        raise Refused(f"{path}: rows {', '.join(sorted(lost))} are gone and are not yours. Give your own copy: --own {path}=FILE")
    if rule.comma:
        kept = "".join(rule._comma(rule.split(path, kept)))
    return kept.encode("utf-8")


def numbers(words):
    """{"3800", "3801"} of "3800-3801, 3805"."""
    found = set()
    for part in re.split(r"[,\s]+", ",".join(words or ())):
        span = re.fullmatch(r"(\d+)(?:-(\d+))?", part) if part else None
        if span:
            found.update(str(n) for n in range(int(span[1]), int(span[2] or span[1]) + 1))
        elif part:
            raise Refused(f"--rows takes numbers, as 3800-3805,3810: not {part}")
    return found


def _in_git(top, named):
    """A path as git writes it, of one given in any way."""
    at = Path(named)
    if at.is_absolute():
        try:
            named = at.resolve().relative_to(top.resolve()).as_posix()
        except ValueError:
            raise Refused(f"{named} is outside {top}") from None
    return named.replace("\\", "/").removeprefix("./").rstrip("/")


def chosen(top, paths, everything):
    """The changed files the named paths mean: a file, or every changed file of a folder."""
    if not paths:
        raise Refused("name the files, or folders, that are yours after --")
    found = []
    for named in paths:
        word = _in_git(top, named)
        hits = [p for p in everything if p == word or p.startswith(word + "/")]
        if not hits:
            raise Refused(f"nothing is changed at {named}")
        found += hits
    return sorted(set(found))


def take_sides(args, config, top, whose):
    """({path: (mine, base)} of the named files, {path: why} of those in a named folder of which nothing would land). Refused where a file holds
    another session's work too, or where nothing would land of a file named itself."""
    everything, own, rows = changed(top), {}, numbers(args.rows)
    for given in args.own or ():
        path, _, copy = given.partition("=")
        if not copy or not Path(copy).is_file():
            raise Refused(f"--own takes PATH=FILE, and FILE must be there: {given}")
        own[path.replace("\\", "/").removeprefix("./")] = Path(copy).read_bytes()
    whole = {w.replace("\\", "/").removeprefix("./") for w in args.whole or ()}
    sides, mixed, empty = {}, [], {}
    for path in chosen(top, [*args.paths, *own, *whole], everything):
        mine, base = disk_side(top, path), tree_side(top, "HEAD", path)
        rule, why = config.rules.items_of(path), "only its line endings differ from the last commit"
        if path in own:
            mine, why = own[path], "the copy --own gives for it is the same as the last commit"
        elif rows and rule and isinstance(mine, bytes) and has_rows(rule, path, mine, base):
            mine, why = own_rows(rule, path, mine, base, rows), "no row that --rows names is changed in it"
        elif path not in whole:
            others = whose.others(path)
            if others:
                mixed.append(f"{path}: {', '.join(others)} works on it too")
                continue
        if not same(mine, base):
            sides[path] = (mine, base)
        else:
            empty[path] = why
    if mixed:
        raise Refused("a file with another session's work in it is never split by guess. " + "; ".join(mixed) + ". Give your own rows of a "
                      "numbered list (--rows 3800-3805), a copy with only your changes (--own PATH=FILE), or, when all of it is to go and "
                      "they agree, --whole PATH")
    itself = {*own, *whole, *(_in_git(top, named) for named in args.paths)}
    lost = {path: why for path, why in empty.items() if path in itself}
    if lost:
        raise Refused(f"nothing would land of {_reasons(lost)}. Give its changes another way, or leave it out of the files you name")
    if not sides:
        raise Refused("nothing of yours differs from the last commit" + (f": {_reasons(empty)}" if empty else ""))
    return sides, empty


def _reasons(empty):
    return "; ".join(f"{path} ({why})" for path, why in empty.items())


# ---------------------------------------------------------------- bringing a checkout forward

def forward(top, rules, mine=None, before=None, target="origin/main"):
    """Moves a checkout to `target`. Its unfinished files keep every line they have, each joined with what main made of it: `mine` gives,
    for files that just landed from here, the copy that was taken, which later edits are told from. Stopped, with nothing written, where both
    changed one place, or the checkout has commits of its own. Returns how many unfinished files were joined."""
    mine = mine or {}
    head, new = line(top, "rev-parse", "HEAD"), line(top, "rev-parse", target)
    if head == new:
        return 0
    if not is_ancestor(top, head, new):
        raise Stopped(f"{top} has commits of its own that main does not hold, so it was left where it is")
    unfinished, modules, plan = set(changed(top)), [], []
    raw = nul(git(top, "diff", "--no-renames", "--raw", "-z", "--no-abbrev", head, new))
    for told, path in zip(raw[::2], raw[1::2]):
        old_mode, new_mode, _, sha, _ = told.lstrip(":").split(" ")
        if MODULE in (old_mode, new_mode):
            modules.append(path)
            continue
        if path not in unfinished:
            continue
        now, theirs = disk_side(top, path), tree_side(top, new, path)
        base = mine[path] if path in mine else tree_side(top, head, path)
        try:
            joined = rules.join(path, now, base, theirs)
        except Clash as clash:
            raise Stopped(f"{top} was left where it is, with nothing in it changed: {clash}") from None
        plan.append((path, now, joined, new_mode, sha))
    pinned = {p: tree_side(top, head, p) for p in modules}
    follows = [p for p in modules if same(disk_side(top, p), pinned[p]) or disk_side(top, p) is None]
    for path, now, joined, _, _ in plan:
        if not same(now, joined):
            if before is not None and isinstance(now, bytes):
                before(path, now)
            write(top, path, joined)
    # The index takes main's own copy of each such file first, so git moves on and leaves the files themselves alone.
    index = "".join(f"0 {'0' * 40}\t{p}\0" if mode == "000000" else f"{mode} {sha} 0\t{p}\0" for p, _, _, mode, sha in plan)
    for path in modules:
        side = tree_side(top, new, path)
        if side and path in unfinished:
            index += f"{MODULE} {side[1]} 0\t{path}\0"
    if index:
        git(top, "update-index", "-z", "--add", "--index-info", data=index.encode("utf-8"))
    git(top, "merge", "--ff-only", "--quiet", new)
    for path in follows:
        if tree_side(top, new, path):
            git(top, "submodule", "update", "--init", "--quiet", "--", path)
    return sum(not same(now, joined) for _, now, joined, _, _ in plan)


# ---------------------------------------------------------------- the clean copy

def main_checkout(top):
    """The repository's first checkout, which its worktrees belong to."""
    return Path(nul(git(top, "worktree", "list", "--porcelain", "-z"))[0].removeprefix("worktree "))


def copy_folder(top, environ=None, kind="land"):
    own = main_checkout(top)
    # The folder's own name is the repository's, which tools read; short, since Windows' paths are.
    return landings_folder(environ).parent / f"{kind}-{hashlib.sha256(str(own).casefold().encode('utf-8')).hexdigest()[:8]}" / own.name


def clean_copy(landing, top, environ=None, kind="land"):
    """The lasting clean worktree, at the newest main. It is this command's own: whatever an earlier landing left in it goes. The quick checks
    have another of their own, since they run while somebody else's landing may be using this one."""
    folder = copy_folder(top, environ, kind)
    if not (folder / ".git").exists():
        landing.did("Making the clean copy (once)" if kind == "land" else "Making the clean copy the quick checks use (once)")
        folder.parent.mkdir(parents=True, exist_ok=True)
        git(top, "worktree", "prune")
        git(top, "worktree", "add", "--detach", str(folder), "origin/main")
    git(folder, "reset", "--quiet", "--hard", "origin/main")
    git(folder, "clean", "-ffdq")
    if (folder / ".gitmodules").is_file():
        git(folder, "submodule", "update", "--init", "--force", "--quiet")
    return folder


def lend(config, folder, top):
    """Copies the ignored files a clean copy borrows from the checkout, such as its local settings."""
    for path in config.lend:
        own = main_checkout(top) / path
        if own.is_file():
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(own, folder / path)


def get_ready(landing, config, folder, top):
    """What a clean copy needs that git does not carry: lent settings, and set-up commands whose files changed."""
    lend(config, folder, top)
    ran_file = folder.parent / f"{folder.name}.setup.json"
    try:
        ran = json.loads(ran_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        ran = {}
    for step in config.setup:
        key = " ".join(step["run"])
        mark = hashlib.sha256(b"".join(lf((folder / p).read_bytes()) for p in step.get("when", []) if (folder / p).is_file())).hexdigest()
        if ran.get(key) != mark:
            landing.did(f"Setting up the clean copy: {key}")
            run_step(landing, step, folder, "setup.txt")
            ran_file.write_text(json.dumps({**ran, key: mark}), encoding="utf-8")


def run_step(landing, step, folder, output):
    """Runs one of the repository's own commands, its output kept in the landing's folder; Stopped when it fails."""
    words = [w.replace("{python}", sys.executable).replace("{root}", str(folder)) for w in step["run"]]
    words[0] = shutil.which(words[0]) or words[0]
    env = {k: v for k, v in os.environ.items() if k not in (LANDING, "PYTHONPATH")}
    env["PYTHONIOENCODING"] = "utf-8"
    out = landing.folder / output
    with open(out, "wb") as told:
        done = subprocess.run(words, cwd=folder / step.get("cwd", "."), env=env, stdout=told, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    if done.returncode:
        said = [text for text in out.read_text(encoding="utf-8", errors="replace").splitlines() if text.strip()]
        heads = [text for text in said if text.startswith("#")][:20] or said[-12:]
        raise Stopped(f"{' '.join(step['run'])} failed (exit code {done.returncode}). All it said is in {out}:\n" + "\n".join(heads))


# ---------------------------------------------------------------- one try

MAIN = "origin/main"            # the one main branch `land` lands on


def brought_forward(main=MAIN, ahead=False):
    """What is to be done in a checkout whose change and main's cannot be joined, in a sentence. `land forward` refuses such a file, and one
    with commits of its own altogether, so the change is set aside first; `clashes` says it too, of a main branch that is not land's as well."""
    reads, moves = (("its last commit has it (git show HEAD:FILE)", f"git merge {main}") if ahead else
                    (f"main has it (git show {main}:FILE)", "land forward" if main == MAIN else f"git merge --ff-only {main}"))
    return f"Keep a copy of the change, make the file there read as {reads}, then {moves}, and put the change back so that it holds both"


def join_all(rules, folder, sides, commit, ahead=False):
    """{path: how each named file will be on `commit`}; Stopped at the first place both changed."""
    found = {}
    for path, (mine, base) in sides.items():
        theirs = tree_side(folder, commit, path)
        if any(isinstance(side, tuple) for side in (mine, base, theirs)):
            found[path] = _module(folder, path, mine, base, theirs)
            continue
        try:
            found[path] = rules.join(path, mine, base, theirs)
        except Clash as clash:
            raise Stopped(f"main changed the same place meanwhile. {clash}. {brought_forward(ahead=ahead)}. Then land resume") from None
    return found


def _module(folder, path, mine, base, theirs):
    if same(mine, theirs) or same(theirs, base):
        return mine
    if same(mine, base):
        return theirs
    inside = Path(folder) / path
    if isinstance(mine, tuple) and isinstance(theirs, tuple) and (inside / ".git").exists():
        git(inside, "fetch", "--quiet", "origin")
        for older, newer in ((mine, theirs), (theirs, mine)):
            if is_ancestor(inside, older[1], newer[1]):
                return newer
    raise Stopped(f"both sides moved {path}, and neither commit holds the other")


def lay(folder, joined):
    """Puts the joined files into a clean copy, and stages them."""
    modules = {p: s[1] for p, s in joined.items() if isinstance(s, tuple)}
    for path, side in joined.items():
        if path not in modules:
            write(folder, path, side)
    named = "".join(p + "\0" for p in joined if p not in modules).encode("utf-8")
    if named:
        git(folder, "add", "-A", "--pathspec-from-file=-", "--pathspec-file-nul", data=named)
    for path, sha in modules.items():
        git(folder, "update-index", "--add", "--cacheinfo", f"{MODULE},{sha},{path}")
        git(folder, "submodule", "update", "--init", "--quiet", "--", path)


def refuse_taken(landing, environ):
    """A version main already holds, or passed, is somebody else's by now."""
    lands = landing.data.get("lands") or []
    held = claims_run.Main.of(environ).landed(lands, fetch=False) if lands else {}
    for product, version in map(claims_line.split, lands):
        if held.get(product) and not claims_line.older(held[product], version):
            raise Stopped(f"main holds {product} {held[product]} already, so {version} is taken. Take the next free number, then land resume")


def where_from(landing, top, whose, sides):
    """(HERE or COPY, why): from the checkout itself only when nothing in it is anybody else's, and the named files are still as they were taken."""
    head = line(top, "rev-parse", "HEAD")
    if not is_ancestor(top, head, "origin/main"):
        return COPY, "this checkout has commits of its own that main does not hold"
    named = set(sides)
    others = [p for p in changed(top) if p not in named and not whose.mine(p)]
    if others:
        who = list(dict.fromkeys(name for p in others for name in whose.others(p)))
        return COPY, (f"{len(others)} unfinished file{'' if len(others) == 1 else 's'} here {'is' if len(others) == 1 else 'are'} not this "
                      f"session's ({', '.join(who) or 'nobody claims them'})")
    moved_on = [p for p, (mine, _) in sides.items() if not same(disk_side(top, p), mine)]
    if moved_on:
        return COPY, f"{len(moved_on)} of the files changed here since they were taken"
    return HERE, "nobody else has unfinished work in this checkout"


def attempt(landing, config, top, whose, environ):
    """Joins, checks, commits and pushes once; Moved when main went on meanwhile."""
    git(top, "fetch", "--quiet", "origin")
    if _committed_before(landing, top):
        return
    refuse_taken(landing, environ)
    sides = landing.sides()
    where, why = where_from(landing, top, whose, sides)
    landing.save(where=where)
    landing.did(f"From {'this checkout' if where == HERE else 'a clean copy'}: {why}")
    if where == HERE:
        folder, old = top, line(top, "rev-parse", "HEAD")
        behind = line(top, "rev-parse", "origin/main") != old
        if behind:
            joined = forward(top, config.rules, {p: base for p, (_, base) in sides.items()}, _before(landing))
            landing.did(f"Brought this checkout up to main; {joined} of its unfinished files were joined with it")
            sides = {p: (disk_side(top, p), tree_side(top, "HEAD", p)) for p in sides}
            landing.keep_files(sides)
        joined = {p: mine for p, (mine, _) in sides.items()}
    else:
        folder = clean_copy(landing, top, environ)
        behind = True
        joined = join_all(config.rules, folder, sides, "origin/main", not is_ancestor(top, line(top, "rev-parse", "HEAD"), "origin/main"))
        lay(folder, joined)
        get_ready(landing, config, folder, top)
    if behind and config.prepare:                               # what is written from the whole repository is written again on the joined one
        already = set(changed(folder))
        for step in config.prepare:
            run_step(landing, step, folder, "prepare.txt")
        made = [p for p in changed(folder) if p not in already]
        joined.update({p: disk_side(folder, p) for p in made})
        if made:
            landing.did(f"Written again on the newest main: {', '.join(made[:6])}{' and more' if len(made) > 6 else ''}")
    # A build folder two checkouts share takes the newer build for both. That holds for a session's own worktree and for the shared checkout as
    # it does for the clean copy, so all are renewed (31 Dec 2026: a landing from a worktree failed on a function that was plainly there).
    for pattern in config.touch:
        for file in folder.glob(pattern):
            os.utime(file)
    landing.did(f"Checking {len(joined)} file{'' if len(joined) == 1 else 's'} on {line(folder, 'rev-parse', '--short', 'HEAD')}")
    run_step(landing, config.gate, folder, "gate.txt")
    commit(landing, folder, where, joined)
    push(landing, top)


QUICK_WAIT_S, QUICK_STALE_S = 300.0, 1800.0


def check_quickly(landing, config, top, environ, waits=False):
    """The steps the gate marks quick, on the files joined with main, before the wait for the PC; Stopped at a fault. With `waits` (what must
    land first is not on main yet, and may be what is missing) a fault is only said. Whatever keeps the checks themselves from running is said,
    and holds nothing up: the whole gate comes in its turn."""
    if not config.quick or landing.data["stage"] != "taken":
        return
    folder = copy_folder(top, environ, "quick")
    folder.parent.mkdir(parents=True, exist_ok=True)
    try:
        with file_lock.held(folder.parent / "quick.lock", QUICK_WAIT_S, QUICK_STALE_S):
            try:
                git(top, "fetch", "--quiet", "origin")
                clean_copy(landing, top, environ, "quick")
                lend(config, folder, top)
            except (Stopped, OSError) as fault:
                landing.did(f"The quick checks could not be made ready, so the whole check decides in its turn: {fault}")
                return
            refuse_taken(landing, environ)
            began = time.monotonic()
            try:
                lay(folder, join_all(config.rules, folder, landing.sides(), "origin/main",
                                     not is_ancestor(top, line(top, "rev-parse", "HEAD"), "origin/main")))
                run_step(landing, config.quick, folder, "quick.txt")
            except Stopped as fault:
                if not waits:
                    raise Stopped(f"Before the wait for the PC: {fault}") from None
                landing.did(f"The quick checks found a fault. It may be what this landing waits for, so it goes on: {fault}")
                return
            landing.did(f"The quick checks passed, in {time.monotonic() - began:.0f} s")
    except file_lock.LockBusy:
        landing.did("Another landing's quick checks took too long, so the whole check decides in its turn")


def _quickly(landing, config, top, args, environ):
    """Whether a landing may join the line: the quick checks' answer, said and written down as a stop in the turn is."""
    try:
        check_quickly(landing, config, top, environ, bool(args.after))
    except (Stopped, claims.ClaimError, OSError) as stopped:
        left = landing.stopped_by(stopped)
        print(f"land: STOPPED. {stopped}\nland: nobody waited for this. Mend it, then: land resume --by \"{landing.data['by']}\"{left}", flush=True)
        return False
    return True


def newer_pins(top, sides, environ=None):
    """In a sentence each: a submodule these files move, where somebody in the line brings a newer version of it than the one they pin (SC72).
    Only said: the newer of two pins stands anyway, and what a late one costs is a landing of its own."""
    known, found = claims.known_names(environ), []
    try:
        board = claims.board_file(environ)
        held, _ = claims.board_or_copy(board)
        coming = [*claims_run.read_line(board)["line"], *({**c["run"], "by": c["by"]} for c in held if c.get("run"))]
    except (claims_run.LineUnreadable, claims.ClaimError):
        return []
    for path, (mine, _) in sorted(sides.items()):
        inside = Path(top) / path
        if not isinstance(mine, tuple) or not (inside / ".git").exists():
            continue
        try:
            pinned = line(inside, "describe", "--tags", "--abbrev=0", "--match", "v[0-9]*", mine[1]).removeprefix("v")
        except Stopped:
            continue
        ours = {product for product, repository, _ in known.products if repository == inside.name}
        newer = [(product, version, entry["by"]) for entry in coming for product, version in map(claims_line.split, entry.get("lands") or [])
                 if product in ours and version and claims_line.number(pinned) and claims_line.older(pinned, version)]
        if newer:
            product, version, by = max(newer, key=lambda n: claims_line.number(n[1]))
            found.append(f"{by} brings {product} {version}, and this pins {pinned}. To take it along, wait for it: --after \"{product} {version}\"")
    return found


def _committed_before(landing, top):
    """After a crash: whether the commit was made already and is on main now, pushed here if it was not. A commit main has gone past is
    taken back first where it stands on the shared checkout, its files unfinished again."""
    data = landing.data
    if not data.get("commit") and data.get("where") == HERE and line(top, "log", "-1", "--format=%B") == data["message"].strip():
        head = line(top, "rev-parse", "HEAD")
        landing.save(commit=None if is_ancestor(top, head, "origin/main") else head)
    if not data.get("commit"):
        return False
    if is_ancestor(top, data["commit"], "origin/main"):
        return True
    if is_ancestor(top, "origin/main", data["commit"]):
        push(landing, top)
        return True
    _take_back(landing, top)
    return False


def _take_back(landing, top):
    """Forgets a commit that was never pushed. On the shared checkout it is this landing's own: its files go back to being unfinished."""
    if landing.data.get("where") == HERE and line(top, "rev-parse", "HEAD") == landing.data["commit"]:
        git(top, "reset", "--quiet", "--soft", f"{landing.data['commit']}^")
    landing.save(commit=None, stage="taken")


def _before(landing):
    """Keeps what stood in a file of the shared checkout before it was joined, a week long."""
    def keep_it(path, data):
        kept = landing.keep_side(data)
        landing.save(before=[*landing.data.get("before", []), {"path": path, "at": claims_run._stamp(), **kept}])
    return keep_it


def known(folder, names):
    """Those of the names git's index holds. Asked for whole: 540 names as words are more than Windows takes on one command line."""
    return set(nul(git(folder, "ls-files", "-z"))).intersection(names)


def commit(landing, folder, where, joined):
    message = landing.folder / "message.txt"
    message.write_bytes(landing.data["message"].encode("utf-8"))
    named = "".join(p + "\0" for p in joined).encode("utf-8")
    words = ["--pathspec-from-file=-", "--pathspec-file-nul"]
    # A deletion that is staged already is known to git's last commit alone, and `add` would not find it.
    held = known(folder, joined)
    git(folder, "add", "-A", *words, data="".join(p + "\0" for p in joined if p in held or disk_side(folder, p) is not None).encode("utf-8"))
    # In a shared checkout only the named paths go, whatever another session has staged; a clean copy holds nothing else.
    git(folder, "commit", "--quiet", "-F", str(message), *(words if where == HERE else ()), data=named if where == HERE else None)
    landing.save(commit=line(folder, "rev-parse", "HEAD"), stage="committed")
    landing.did(f"Committed {landing.data['commit'][:9]}")


def push(landing, top):
    try:
        git(top, "push", "--quiet", "origin", f"{landing.data['commit']}:refs/heads/main")
    except Stopped as refused:
        git(top, "fetch", "--quiet", "origin")
        if is_ancestor(top, "origin/main", landing.data["commit"]):
            raise Stopped(f"main did not move, yet the push was refused: {refused}") from None
        _take_back(landing, top)
        raise Moved from None
    landing.save(stage="pushed")
    landing.did(f"Pushed {landing.data['commit'][:9]} to main")


def afterwards(landing, config, top):
    """After the push: the tag, then the shared checkouts brought forward. A checkout that cannot be is said, and is no failure."""
    data = landing.data
    if data.get("tag"):
        if not line(top, "tag", "--list", data["tag"]):
            git(top, "tag", data["tag"], data["commit"])
        elif line(top, "rev-parse", f"{data['tag']}^{{commit}}") != data["commit"]:
            raise Stopped(f"the tag {data['tag']} is there already, on another commit, and a tag is never moved: land resume --tag gives another")
        git(top, "push", "--quiet", "origin", f"refs/tags/{data['tag']}")
        landing.did(f"Tagged {data['tag']}")
    git(top, "fetch", "--quiet", "origin")
    left, sides = [], landing.sides()
    for checkout in dict.fromkeys((top, main_checkout(top))):
        try:
            joined = forward(checkout, config.rules, {p: mine for p, (mine, _) in sides.items()} if checkout == top else None, _before(landing))
            landing.did(f"{checkout} is at main" + (f"; {joined} unfinished file{'' if joined == 1 else 's'} there joined with it" if joined else ""))
            if data.get("where") == COPY:
                unfinished = set(changed(checkout))
                for pattern in config.touch:
                    for file in checkout.glob(pattern):
                        if file.relative_to(checkout).as_posix() not in unfinished:
                            os.utime(file)
        except Stopped as stopped:
            left.append(str(stopped))
            landing.did(f"NOT brought forward: {stopped}")
    landing.save(stage="done", ended=claims_run._stamp(), stopped=None, notForward=left)


def go(identity, environ=None):
    """The part of a landing that has the PC: run by `start` and `resume` inside `claims run`."""
    landing = next((x for x in Landing.all(environ) if x.data["id"] == identity), None)
    if landing is None:
        raise Refused(f"no landing {identity} is kept here")
    data = landing.data
    top = Path(data["root"])
    config = Config(top)
    landing.save(stopped=None)
    try:
        if data["stage"] != "pushed":
            for again in range(AGAIN + 1):
                whose = Whose(top, claims.board_file(environ), data["by"], data.get("session"))
                try:
                    attempt(landing, config, top, whose, environ)
                    break
                except Moved:
                    if again == AGAIN:
                        raise Stopped(f"main moved {again + 1} times while this was checked, so it stopped. land resume tries again") from None
                    landing.did("main moved meanwhile: joining and checking again")
            landing.save(stage="pushed")
        afterwards(landing, config, top)
    except (Stopped, claims.ClaimError, OSError) as stopped:
        left = landing.stopped_by(stopped)
        print(f"land: STOPPED. {stopped}\nland: mend it, then: land resume --by \"{data['by']}\"{left}", flush=True)
        return EXIT_STOPPED
    print(f"land: done. {data['commit'][:9]} is on main.", flush=True)
    return EXIT_OK


# ---------------------------------------------------------------- the command

def _parser():
    p = argparse.ArgumentParser(prog="land", description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("start", help="keeps the named files' changes, waits in the line for the PC, checks them, commits and pushes them to main")
    r = sub.add_parser("resume", help="goes on with a landing that stopped: takes the named files again as they are now, unless told not to")
    k = sub.add_parser("look", help="what start would do with these files, and what it would refuse")
    n = sub.add_parser("list", help="the landings kept here: where each stands, and what stopped it")
    d = sub.add_parser("drop", help="forgets a landing that will not go on")
    f = sub.add_parser("forward", help="brings a checkout up to its main branch, keeping every line of its unfinished files")
    sub.add_parser("go", help="the part that has the PC; start and resume run it in their turn")
    for parser in (s, k):
        parser.add_argument("paths", nargs="*", metavar="PATH", help="after --: the files that are this session's, or folders of them")
        parser.add_argument("--rows", action="append", metavar="NUMBERS", help="of a numbered list, only these are this session's (3800-3805,3810; repeatable)")
        parser.add_argument("--own", action="append", metavar="PATH=FILE", help="land FILE in place of what the checkout has at PATH (repeatable)")
        parser.add_argument("--whole", action="append", metavar="PATH", help="all changes in this file go, though another session works on it too (repeatable)")
    for parser in (s, r):
        parser.add_argument("--by", required=True, help="the session, as other sessions address it")
        parser.add_argument("--after", action="append", metavar="X", help="what must come first, as claims run takes it (repeatable)")
        parser.add_argument("--let-pass", action="append", metavar="X",
                            help="let this one go first while it can, and wait no longer once it fails, leaves or is not running (repeatable)")
        parser.add_argument("--limit", type=float, metavar="MINUTES", help="end it after so long (exit code 124)")
    k.add_argument("--by", help="the session, as other sessions address it")
    s.add_argument("-F", "--message-file", required=True, metavar="FILE", help="a file with the commit's message")
    s.add_argument("--lands", action="append", metavar="VERSION", help='the version this brings ("phobos-modkit 1.369.0"; repeatable)')
    s.add_argument("--more", action="store_true", help="another landing of this session is coming, so one waiting for it waits on")
    s.add_argument("--tag", help="the tag to put on the commit once it is pushed (v1.369.0)")
    r.add_argument("id", nargs="?", metavar="ID", help="which landing, where this checkout has several")
    r.add_argument("--as-taken", action="store_true", help="with the files as start took them, not as they are now")
    r.add_argument("-F", "--message-file", metavar="FILE", help="another message")
    r.add_argument("--go-anyway", action="store_true", help="leave out what its failed check waited for, where the fault was put right another way")
    r.add_argument("--lands", action="append", metavar="VERSION", help="another version, where the first was taken")
    r.add_argument("--tag", help="another tag")
    d.add_argument("id", metavar="ID", help="which landing, as list names it")
    for parser in (s, r, k, f):
        parser.add_argument("--root", default=".", help="the checkout, or any folder in it (default: the current folder)")
    for parser in (k, n, d, f):
        parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def _versions(given, environ):
    known = claims.known_names(environ)
    return [claims_run.meaning(words, known, True) for words in given or ()]


def _in_the_line(landing, args, environ):
    data = landing.data
    words = ["run", PC, "--by", data["by"], *(w for x in args.after or () for w in ("--after", x)),
             *(w for x in args.let_pass or () for w in ("--let-pass", x)),
             *(w for x in data.get("landsAs") or () for w in ("--lands", x)), *(["--more"] if data.get("more") else []),
             *(["--go-anyway"] if getattr(args, "go_anyway", False) else []),
             *(["--limit", f"{args.limit:g}"] if args.limit else []), "--note", data["message"].splitlines()[0][:120],
             "--", sys.executable, "-m", "phobos_modkit", "land", "go"]
    inside = {**(os.environ if environ is None else environ), LANDING: data["id"]}
    inside["PYTHONPATH"] = os.pathsep.join(filter(None, [str(Path(__file__).resolve().parents[1]), inside.get("PYTHONPATH")]))
    return claims.main(words, environ=inside, cwd=data["root"])


def _message(file):
    try:
        text = Path(file).read_text(encoding="utf-8-sig").strip()
    except OSError as error:
        raise Refused(f"the message could not be read: {error}") from None
    if not text:
        raise Refused("the commit's message is empty")
    return text + "\n"


def start(args, environ):
    top = top_of(args.root)
    config, session = Config(top), agent_programs.current(environ)
    waiting = [x for x in Landing.all(environ) if x.unfinished and Path(x.data["root"]) == top and x.data["by"] == args.by]
    whose = Whose(top, claims.board_file(environ), args.by, session)
    sides, empty = take_sides(args, config, top, whose)
    clash = sorted({f["path"] for x in waiting for f in x.data["files"]} & set(sides))
    if clash:
        raise Refused(f"landing {waiting[0].data['id']} of yours holds {', '.join(clash[:5])} already: land resume goes on with it, land drop "
                      "forgets it")
    tidy(environ)
    identity = secrets.token_hex(4)
    landing = Landing(landings_folder(environ) / identity, {
        "format": 1, "id": identity, "pc": this_pc.record(environ), "root": str(top), "repository": whose.repository, "by": args.by, "session": session, "stage": "taken",
        "began": claims_run._stamp(), "message": _message(args.message_file), "lands": _versions(args.lands, environ), "landsAs": args.lands,
        "more": args.more, "tag": args.tag, "named": args.paths, "rows": args.rows, "own": args.own, "whole": args.whole, "steps": []})
    landing.keep_files(sides)
    landing.save(leftOut=empty)
    landing.did(f"Landing {identity}: took {len(sides)} file{'' if len(sides) == 1 else 's'}. This checkout is free for other work now")
    _foreseen(landing, top, environ)
    return _in_the_line(landing, args, environ) if _quickly(landing, config, top, args, environ) else EXIT_STOPPED


def _foreseen(landing, top, environ):
    """Says where this landing would clash with another session's unfinished work, before anybody has waited for it. It holds nothing up."""
    from . import clashes
    for said in clashes.told(top, claims.board_file(environ), environ, landed=landing.data["id"]):
        print(f"land: WOULD CLASH. {said}", flush=True)
    if landing.data["stage"] == "taken":
        whose = Whose(top, claims.board_file(environ), landing.data["by"], landing.data.get("session"))
        empty = landing.data.get("leftOut") or {}
        if empty:
            print(f"land: LEFT OUT. Nothing lands of {_reasons(empty)}, though a folder you named holds {'it' if len(empty) == 1 else 'them'}", flush=True)
        left = not_named(top, whose, {*(f["path"] for f in landing.data["files"]), *empty}, environ)
        landing.save(notNamed=left)
        if left:
            print(f"land: NOT NAMED. You changed {_and_more(left)} too, and did not name {'it' if len(left) == 1 else 'them'}. It goes on without. Where "
                  f"{'it belongs' if len(left) == 1 else 'they belong'} to this: land drop {landing.data['id']}, then land start with every file of yours", flush=True)
        for said in newer_pins(top, landing.sides(), environ):
            print(f"land: A NEWER VERSION IS COMING. {said}", flush=True)


def resume(args, environ):
    top = top_of(args.root)
    found = [x for x in Landing.all(environ) if x.unfinished and Path(x.data["root"]) == top and x.data["by"] == args.by
             and args.id in (None, x.data["id"])]
    if len(found) != 1:
        raise Refused("this checkout has no landing of yours to go on with" if not found else
                      f"name one of yours: {', '.join(x.data['id'] for x in found)}")
    landing, session = found[0], agent_programs.current(environ)
    data = landing.data
    if data["stage"] == "taken" and not args.as_taken:
        given = argparse.Namespace(paths=data["named"], rows=data["rows"], own=data["own"], whole=data["whole"])
        config = Config(top)
        (sides, empty), old = take_sides(given, config, top, Whose(top, claims.board_file(environ), args.by, session)), landing.sides()
        new = [p for p in sides if p not in old or not same(sides[p][0], old[p][0])]
        landing.keep_files(sides)
        landing.save(leftOut=empty)
        landing.did(f"Took the files again: {len(new)} changed since" if new else "The files are as they were taken")
    if args.message_file:
        landing.save(message=_message(args.message_file))
    if args.lands:
        landing.save(lands=_versions(args.lands, environ), landsAs=args.lands)
    if args.tag:
        landing.save(tag=args.tag)
    landing.save(session=session)
    _foreseen(landing, top, environ)
    return _in_the_line(landing, args, environ) if _quickly(landing, Config(top), top, args, environ) else EXIT_STOPPED


def _look(args, environ):
    top = top_of(args.root)
    config = Config(top)
    whose = Whose(top, claims.board_file(environ), args.by, agent_programs.current(environ))
    sides, empty = take_sides(args, config, top, whose)
    where, why = where_from(None, top, whose, sides)
    report = Report(f"{len(sides)} file{'' if len(sides) == 1 else 's'} would land, from {'this checkout' if where == HERE else 'a clean copy'}")
    report.lines.append(f"{why[0].upper()}{why[1:]}.")
    report.section("Files", Table(["File", "Change"], [[p, "deleted" if mine is None else "new" if base is None else "changed"]
                                                       for p, (mine, base) in sides.items()]))
    if empty:
        report.section("In a folder you named, and nothing of it would land", Bullets([f"{path}: {reason}" for path, reason in empty.items()]))
    from . import clashes
    clash = clashes.told(top, claims.board_file(environ), environ, begun=(sides, agent_programs.current(environ), args.by))
    if clash:
        report.section("Would clash", Bullets(clash))
    pins = newer_pins(top, sides, environ)
    if pins:
        report.section("A newer version is coming", Bullets(pins))
    left, forgot = [p for p in changed(top) if p not in sides], not_named(top, whose, {*sides, *empty}, environ)
    if forgot:
        report.section("Yours too, and not named", Bullets(forgot[:40]))
    if left:
        report.section("Left alone", Bullets([*left[:40], *([f"and {len(left) - 40} more"] if len(left) > 40 else [])]))
    return report, {"where": where, "why": why, "files": list(sides), "left": left, "leftOut": empty, "notNamed": forgot, "clashes": clash, "newerPins": pins}


def _list(environ):
    found = Landing.all(environ)
    rows = [[x.data["id"], x.data["repository"], x.data["by"], x.data["message"].splitlines()[0][:80], x.data["stage"],
             ((x.data.get("stopped") or {}).get("why") or "; ".join(x.data.get("notForward") or [])).split("\n")[0][:200]] for x in found]
    waiting = sum(x.unfinished for x in found)
    report = Report(f"Landings: {waiting} unfinished, {len(found) - waiting} done in the last week" if found else "Landings: none")
    if rows:
        report.section("Kept here", Table(["ID", "Repository", "By", "What", "Stands at", "What stopped it"], rows))
    return report, {"landings": [{k: v for k, v in x.data.items() if k != "files"} for x in found]}


def _drop(args, environ):
    landing = next((x for x in Landing.all(environ) if x.data["id"] == args.id), None)
    if landing is None:
        raise Refused(f"no landing {args.id} is kept here")
    shutil.rmtree(landing.folder)
    return Report(f"Forgotten: landing {args.id}. Its files in the checkout are as they were"), {"dropped": args.id}


def _forward(args):
    top = top_of(args.root)
    try:
        rules = Config(top).rules
    except Refused:
        rules = Rules()
    git(top, "fetch", "--quiet", "origin")
    was = line(top, "rev-parse", "--short", "HEAD")
    joined = forward(top, rules)
    now = line(top, "rev-parse", "--short", "HEAD")
    return (Report(f"{top} is at {now}" + ("" if was == now else f", from {was}") + (f"; {joined} unfinished files joined with main's" if joined else "")),
            {"was": was, "now": now, "joined": joined})


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    given = list(sys.argv[1:] if argv is None else argv)
    try:
        args = _parser().parse_args(given)
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    said = {**(os.environ if environ is None else environ)}
    redact = keep if getattr(args, "no_redact", True) else home_redactor()
    try:
        if args.report == "go":
            if not said.get(LANDING):
                raise Refused("land go is run by land start and land resume")
            return go(said[LANDING], environ)
        if args.report in ("start", "resume"):
            return (start if args.report == "start" else resume)(args, environ)
        report, data = {"look": lambda: _look(args, environ), "list": lambda: _list(environ), "drop": lambda: _drop(args, environ),
                        "forward": lambda: _forward(args)}[args.report]()
        code = EXIT_OK
    except (claims.ClaimError, Stopped, Clash) as refused:
        report, data, code = Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)}, EXIT_REFUSED
    out.write((envelope_text("land", report, redact, data) if getattr(args, "json", False) else render_markdown(report, redact)) + "\n")
    return code


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"start": {"effect": RUNS, "note": "runs the repository's own gate in its turn, then commits the named files and pushes them to main"},
                        "resume": {"effect": RUNS, "note": "as start, for a landing that stopped"},
                        "go": {"effect": RUNS, "note": "only inside start's or resume's turn"},
                        "look": {"question": "Would these files land from here, and is any of them another session's too?"},
                        "list": {"question": "Which landings are unfinished, and what stopped each?"},
                        "drop": {"effect": WRITES, "note": "deletes one landing's record, never a file of a checkout"},
                        "forward": {"effect": WRITES, "note": "fetches, joins unfinished files with main's changes and moves the checkout's branch on"}}}
