"""`claims run`: waits in line for a thing only one may use at a time, runs a command, and always lets go (1.365.0; phobos-companion's
docs/session-coordination.md, SC20 to SC38). Who goes next is claims_line.py's; the board itself is claims.py's.

The line is claims-line.json, beside the board and changed under the board's own lock: each waiting run (`line`), the last runs that
ended (`runs`), and the places somebody gave up (`left`). Whoever has the turn holds an ordinary claim on the board, with a `run` in it:
the runner's process, the command's, and the place it had. An older kit sees a claim like any other.

- **The turn is handed on directly.** Whoever lets go picks the next and writes its claim in the same change, so nobody steps in between.
  Any waiting run does the same when it finds the turn free, or left behind.
- **A turn is left behind only once the runner and its command have both gone.** On Windows the command and all it started end with the
  runner (a job object); Linux ends the command when its parent dies; elsewhere the turn waits for the command.
- **A place is kept** for an hour after a failed run (or as the owner's setting says) and for a day after its session closed.
- **A damaged line file is set aside**: every waiting run puts itself back with its own number, and nobody takes a turn meanwhile.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import timedelta
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time

from . import agent_programs, child_runs, claims, claims_line, file_lock, installs, paths, this_pc
from .files import atomic_write

FORMAT = 1
NEVER_RAN = 75                  # the command never ran (sysexits.h's EX_TEMPFAIL); any other code is the command's own
OUT_OF_TIME = 124               # --limit ended the command, as timeout(1) answers
POLL_S = 2.0
MANY = 50                       # past so many waiting, each looks less often
HEARTBEAT_S = 15.0              # how often a run looks at its own claim
WAKE_S = 600.0                  # a wait nobody is there to meet wakes the waiting run after this long
FETCH_S = 120.0
SETTLE_LOOKS_S = 6.0            # after a damaged line file, so every waiting run is back in it before anybody goes
FAILED_KEPT, CLOSED_KEPT = timedelta(hours=1), timedelta(days=1)
RUNS_KEPT, USUAL_OF, STUCK_TIMES = 50, 5, 3
RUNS_KEPT_FOR = timedelta(days=8)   # in the kept file beside the line, which `story` reads back (1.373.0)
SHOWN_COMMAND = 300
INSIDE = "PHOBOS_CLAIMS_RUN"    # in a command's environment: the runs around it, {thing: run}
NEEDS = "PHOBOS_CLAIMS_NEEDS"   # in a command's environment: the file where a check states whose work it needs, one JSON object a line
MAX_NEEDS, MAX_WHY = 20, 300

FAILED = ("claimsAfterFailure", "PHOBOS_CLAIMS_AFTER_FAILURE")
LET_GO, BACK = "let-go", "back"
AFTER_FAILURE = ((LET_GO, "Let go of the PC, and keep its place in the line for an hour"),
                 ("keep-2", "Keep the PC for 2 minutes"),
                 ("keep-5", "Keep the PC for 5 minutes"),
                 ("keep-10", "Keep the PC for 10 minutes"),
                 (BACK, "Let go, and join the line again at the back"))


class NeverRan(claims.ClaimError):
    """The command was not run, with the reason in words."""


class LineUnreadable(ValueError):
    """The line's file is there but says nothing that can be read."""


# ---------------------------------------------------------------- the file

def line_file(board):
    """The line's file: beside the board, and named after it."""
    board = Path(board)
    return board.with_name(board.stem + "-line.json")


def _fresh(restarted=None):
    # After damage the numbers go on from the clock, far above any given before, so a newcomer never comes before those who waited.
    return {"format": FORMAT, "next": int(time.time()) if restarted else 1, "line": [], "runs": [], "left": [],
            **({"restarted": restarted} if restarted else {})}


def read_line(board):
    """The line, and an empty one when there has never been any. LineUnreadable for a damaged file."""
    path = line_file(board)
    try:
        data = json.loads(file_lock.patiently(path.read_bytes).decode("utf-8-sig"))
    except FileNotFoundError:
        return _fresh()
    except OSError as error:
        raise claims.ClaimError(f"the line's file could not be opened ({error.strerror or error}); try again in a moment") from None
    except ValueError:
        raise LineUnreadable(f"the line's file does not read any more ({path})") from None
    if not isinstance(data, dict) or not all(isinstance(data.get(k), list) for k in ("line", "runs")):
        raise LineUnreadable(f"the line's file holds no line ({path})")
    data["line"] = [e for e in data["line"] if isinstance(e, dict) and e.get("id") and e.get("what") and e.get("by")]
    return {**_fresh(), **data}


def _write_line(board, line):
    line["runs"], line["left"] = line["runs"][-RUNS_KEPT:], line["left"][-RUNS_KEPT:]
    data = (json.dumps(line, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    file_lock.patiently(lambda: atomic_write(line_file(board), data))


def runs_file(board):
    """Every run that ended in the last days, one JSON object a line, beside the line: the line itself keeps only the newest (1.373.0)."""
    return Path(board).with_name(Path(board).stem + "-runs.jsonl")


def kept_runs(board, since=None):
    """The runs that ended after `since`, oldest first, from the kept file and the line together: an older kit writes only the line."""
    found = {}
    try:
        lines = file_lock.patiently(runs_file(board).read_bytes).decode("utf-8", "replace").splitlines()
    except OSError:
        lines = []
    for text in lines:
        try:
            run = json.loads(text)
        except ValueError:
            continue                                            # a line cut short by a crash
        if isinstance(run, dict) and run.get("id"):
            found[run["id"], run.get("began")] = run
    try:
        found.update({(r["id"], r.get("began")): r for r in read_line(board)["runs"] if isinstance(r, dict) and r.get("id")})
    except (LineUnreadable, claims.ClaimError):
        pass
    floor = since.timestamp() if since else 0
    return sorted((r for r in found.values() if (agent_programs.seconds(r.get("ended")) or 0) > floor),
                  key=lambda r: agent_programs.seconds(r["ended"]))


def _keep_runs(board, runs):
    """Adds runs to the kept file, under the board's lock. It is only a record: a disk that refuses it stops no run."""
    file = runs_file(board)
    try:
        old = kept_runs(board, claims._now() - RUNS_KEPT_FOR) if not file.exists() or _oldest(file) else None
        if old is None:
            with open(file, "ab") as out:
                out.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in runs).encode("utf-8"))
        else:                                                   # the first time, and once a day when its oldest have had their time
            atomic_write(file, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in old).encode("utf-8"))
    except OSError:
        pass


def _oldest(file):
    """Whether the kept file begins with a run whose time is over by a day."""
    with open(file, "rb") as told:
        try:
            ended = json.loads(told.readline()).get("ended")
        except (ValueError, AttributeError):
            return True
    return (_since(ended) or 0) > (RUNS_KEPT_FOR + timedelta(days=1)).total_seconds()


class Books:
    """The board and the line while both are held under the board's lock: what is changed here is written as the block ends."""

    def __init__(self, held, line):
        self.claims, self.line = held, line


@contextmanager
def change(board):
    """Holds the board's lock, reads the board and the line, and writes back whichever changed. A damaged line file is set aside."""
    with claims._locked(board):
        held = claims.read_board(board)
        try:
            line = read_line(board)
        except LineUnreadable:
            path = line_file(board)
            aside = Path(f"{path}{claims.SET_ASIDE}{claims._now().strftime('%Y%m%d-%H%M%S')}")
            file_lock.patiently(lambda: os.replace(path, aside))
            line = _fresh(_stamp())
            _write_line(board, line)
        books = Books(held, line)
        was = (json.dumps(held), json.dumps(line))
        ended = {(r.get("id"), r.get("began")) for r in line["runs"]}
        yield books
        new = [r for r in books.line["runs"] if (r.get("id"), r.get("began")) not in ended]
        # The line first: a claim whose place is still in the line would be given twice, one whose place is gone is only a turn.
        if json.dumps(books.line) != was[1]:
            _write_line(board, books.line)
        if json.dumps(books.claims) != was[0]:
            claims._write_board(board, books.claims)
        if new:
            _keep_runs(board, new)


def _stamp(now=None):
    return claims._now(now).isoformat(timespec="seconds")


def _since(when, now=None):
    """Seconds since a kept time, or None."""
    then = agent_programs.seconds(when)
    return None if then is None else claims._now(now).timestamp() - then


# ---------------------------------------------------------------- the turn

def turn(held, what):
    """The claim that has the turn, or None."""
    key = claims.same_thing(what)
    return next((c for c in held if claims.same_thing(c["what"]) == key), None)


def _alive(pid, seen, pc=None):
    """Whether a process is there. A number written by another PC says nothing on this one: its run counts as going for a day (1.384.0)."""
    if this_pc.elsewhere(pc):
        return isinstance(pid, int) and (_since(seen) or 0) < CLOSED_KEPT.total_seconds()
    return isinstance(pid, int) and file_lock.running(pid, agent_programs.seconds(seen))


def left_behind(claim, now=None):
    """Whether a claim is a run's that let nobody know it ended: the runner and its command have both gone, or the time a failed run
    kept the PC for is over. An ordinary claim never is."""
    run = claim.get("run")
    if not isinstance(run, dict):
        return False
    if run.get("keptUntil"):
        return (_since(run["keptUntil"], now) or 0) >= 0
    pc = (run.get("pc") or {}).get("id")
    return not _alive(run.get("pid"), run.get("seen"), pc) and not _alive(run.get("child"), run.get("childSeen"), pc)


def going(claim, now=None):
    """Whether a claim is a run that is going now, so it lets go by itself."""
    run = (claim or {}).get("run")
    return isinstance(run, dict) and not run.get("keptUntil") and not left_behind(claim, now)


def _in_line(line, what):
    key = claims.same_thing(what)
    return [e for e in line["line"] if claims.same_thing(e["what"]) == key]


def _waiting(entry):
    """Whether somebody is there to take the turn for a place."""
    runner = entry.get("runner") or {}
    return not entry.get("kept") and _alive(runner.get("pid"), runner.get("seen"), runner.get("pc"))


def views(entries):
    """The entries as claims_line reads them."""
    return [{"id": e["id"], "who": claims.same_thing(e["by"]), "joined": e["joined"], "lands": e.get("lands") or [],
             "after": [w for w in e.get("after") or [] if w not in (e.get("met") or [])], "more": bool(e.get("more")),
             "passedBy": e.get("passedBy") or 0, "marked": bool(e.get("marked")), "alive": _waiting(e),
             "lets": e.get("lets") or []} for e in entries]


def _tidy(line, now):
    """Drops the places whose time is over, and notes when a waiting run was first found gone."""
    kept = []
    for entry in line["line"]:
        if entry.get("kept"):
            if (_since(entry.get("keptUntil"), now) or 0) >= 0:
                continue
        elif _waiting(entry):
            entry.pop("goneSince", None)
        elif (_since(entry.setdefault("goneSince", _stamp(now)), now) or 0) >= CLOSED_KEPT.total_seconds():
            continue
        kept.append(entry)
    line["line"] = kept


def _record(line, claim, passed, code=None, now=None):
    run = claim["run"]
    line["runs"].append({"id": run["id"], "what": claim["what"], "by": claim["by"], "began": run["began"], "ended": _stamp(now),
                         "passed": passed, "code": code,
                         **({"session": claim["session"]} if claim.get("session") else {}),
                         **{k: run[k] for k in ("repository", "command", "key", "lands", "more", "note", "pc") if run.get(k)}})


def _back_in_line(line, claim, now, kept=None):
    """Gives a run its place back: `kept` for one that failed, else as one whose session closed."""
    place = {**claim["run"]["place"], "by": claim["by"], "what": claim["what"]}
    place.pop("goneSince", None)
    if claim.get("session"):
        place["session"] = claim["session"]
    if kept:
        place.update(kept=kept, keptUntil=_stamp(claims._now(now) + FAILED_KEPT))
    line["line"].append(place)


def settle(books, what, landed, now=None):
    """Gives the turn to the next in line when it is free or was left behind. Returns the claim it wrote, or None."""
    held, line = turn(books.claims, what), books.line
    if held and not left_behind(held, now):
        return None
    if line.get("restarted"):
        if abs(_since(line["restarted"], now) or 0) < SETTLE_LOOKS_S:       # either side: the clock may have been set back
            return None
        line.pop("restarted")
    if held:
        books.claims = [c for c in books.claims if c is not held]
        if held["run"].get("keptUntil"):
            _back_in_line(line, held, now, "failed")             # it failed, was written down then, and its time with the PC is over
        else:
            _record(line, held, None, now=now)
            _back_in_line(line, held, now)
    _tidy(line, now)
    entries = _in_line(line, what)
    seen, world = views(entries), {"passed": [], "landed": landed}
    chosen = claims_line.pick(seen, world)
    if chosen is None:
        return None
    by_id = {e["id"]: e for e in entries}
    for passed in claims_line.passed_over(chosen[0], seen, world):
        by_id[passed["id"]]["passedBy"] = passed["passedBy"] + 1
    entry = by_id[chosen[0]["id"]]
    line["line"] = [e for e in line["line"] if e is not entry]
    claim = _claim_of(entry, now)
    books.claims = [*books.claims, claim]
    return claim


def _claim_of(entry, now=None):
    runner = entry["runner"]
    place = {k: v for k, v in entry.items() if k not in ("by", "session", "goneSince", "kept", "keptUntil")}
    claim = {"what": entry["what"], "by": entry["by"], "taken": _stamp(now),
             "run": {"id": entry["id"], "pid": runner["pid"], "seen": runner["seen"], "began": _stamp(now), "place": place,
                     **{k: entry[k] for k in ("repository", "command", "key", "lands", "more", "note", "pc") if entry.get(k)}}}
    if entry.get("note"):
        claim["note"] = entry["note"]
    if entry.get("session"):
        claim["session"] = entry["session"]
    return claim


def hand_on(board, what, landed=None):
    """After a claim was let go by hand: gives the thing to the next in its line, if it has one."""
    try:
        if not _in_line(read_line(board), what):
            return
    except LineUnreadable:
        return                                                  # the waiting runs mend it themselves
    with change(board) as books:
        settle(books, what, landed or {})


def refuse_take(board, what, by, session=None):
    """Refuses `claims take` for a thing others wait in line for (their turn would be stepped into), or one a run has now."""
    try:
        ahead = [e for e in _in_line(read_line(board), what) if _waiting(e)]
    except LineUnreadable:
        return
    if ahead:
        raise claims.ClaimError(f"{len(ahead)} wait{'s' if len(ahead) == 1 else ''} in line for {what}; join it: "
                                f"claims run \"{what}\" --by \"{by}\" -- COMMAND")


def leave(board, by, session=None, what=None):
    """Gives up a session's places in the lines: one thing's, or, for everything it holds, those where no run of its own waits now.
    Returns them."""
    try:
        if not any(claims._of_session(e, by, session) for e in read_line(board)["line"]):
            return []
    except LineUnreadable:
        return []
    with change(board) as books:
        gone = [e for e in books.line["line"] if claims._of_session(e, by, session)
                and (not _waiting(e) if what is None else claims.same_thing(e["what"]) == claims.same_thing(what))]
        books.line["line"] = [e for e in books.line["line"] if e not in gone]
        books.line["left"] += [e["id"] for e in gone]
    return gone


# ---------------------------------------------------------------- what main holds

class Main:
    """The newest version of each product on its repository's own main branch, as `origin` has it: read again when that moved, and
    fetched at most every two minutes."""

    def __init__(self, places, git=None, clock=time.monotonic):
        self.places, self.git, self.clock = places, git or self._git, clock      # {product ID: (repository folder, its changelog)}
        self.fetched, self.read = {}, {}

    @staticmethod
    def of(environ=None):
        from . import games_list, products
        try:
            folders = games_list.repositories(games_list.games_file(environ=environ))
        except (games_list.GamesListError, OSError, ValueError):
            return Main({})
        return Main({p.id: (Path(folder), p.changelog) for folder in folders for p in products.load_or_none(folder) or []})

    @staticmethod
    def _git(folder, *words):
        done = subprocess.run(["git", "-C", str(folder), *words], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=60, stdin=subprocess.DEVNULL, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        return done.stdout if done.returncode == 0 else None

    def _newest(self, folder, changelog):
        for ref in ("origin/HEAD", "origin/main"):
            commit = self.git(folder, "rev-parse", "--verify", "--quiet", ref)
            if commit:
                break
        else:
            return None
        key = (folder, changelog, commit.strip())
        if key not in self.read:
            log = self.git(folder, "show", f"{commit.strip()}:{changelog}")
            versions = [v for v in installs.parse_changelog(log or "").headings if claims_line.number(v)]
            self.read[key] = max(versions, key=claims_line.number) if versions else None
        return self.read[key]

    def landed(self, waits, fetch=True):
        """{product: its newest version on main} for the products these waits name."""
        found = {}
        for product in sorted({claims_line.split(w)[0] for w in waits if claims_line.split(w)[1]}):
            if product not in self.places:
                continue
            folder, changelog = self.places[product]
            try:
                if fetch and self.clock() - self.fetched.get(folder, -FETCH_S) >= FETCH_S:
                    self.fetched[folder] = self.clock()
                    self.git(folder, "fetch", "--quiet", "origin")
                newest = self._newest(folder, changelog)
            except (OSError, subprocess.SubprocessError, ValueError):
                continue
            if newest:
                found[product] = newest
        return found


def meaning(words, known, must_be_version=False):
    """What `--after` or `--lands` names, as the line keeps it: "<product ID> <version>", or a session's name."""
    words = " ".join(str(words).split())
    key = claims._key(words, known)
    if key.version and len(key.products) > 1:
        raise NeverRan(f"\"{words}\" could be a version of {', '.join(sorted(key.products))}: name the product in full")
    if key.version and key.products:
        return f"{next(iter(key.products))} {key.version}"
    if key.version and not known.products:                      # no products known here: by its words
        return f"{' '.join(claims._plain(claims._VERSION.sub(' ', words))) or 'version'} {key.version}"
    if must_be_version:
        raise NeverRan(f"--lands \"{words}\" names no product the games list knows and its version, such as \"phobos-modkit 1.365.0\"")
    return claims.same_thing(words)


def needs(what, why, environ=None):
    """For a check whose fault only another's work can put right (SC60): states that work, in the words of a claim, to the run around it.
    Says whether there was one to hear it. Never raises: a check's own answer comes first."""
    file = (os.environ if environ is None else environ).get(NEEDS)
    if not file or not str(what).strip():
        return False
    try:
        with open(file, "a", encoding="utf-8") as told:
            told.write(json.dumps({"what": " ".join(str(what).split())[:claims.MAX_WORDS], "why": " ".join(str(why).split())[:MAX_WHY]}) + "\n")
        return True
    except OSError:
        return False


# ---------------------------------------------------------------- one run

class Run:
    """One `claims run`: joins the line, waits, runs its command, lets go."""

    def __init__(self, board, what, by, command, *, after=(), lands=(), more=False, note=None, limit=None, session=None, known=None,
                 main=None, after_failure=LET_GO, go_anyway=False, cwd=None, say=None, environ=None, let_pass=()):
        self.board, self.command = Path(board), list(command)
        self.what, self.by = claims._check_words(what, by)
        self.session, self.known, self.main = session, known or claims.Known(), main or Main({})
        self.after = list(dict.fromkeys(meaning(w, self.known) for w in after))
        self.lands = list(dict.fromkeys(meaning(w, self.known, True) for w in lands))
        self.lets = [w for w in dict.fromkeys(meaning(w, self.known) for w in let_pass) if w not in self.after]
        self.more, self.note, self.limit = more, " ".join(str(note or "").split())[:claims.MAX_NOTE] or None, limit
        self.after_failure, self.say, self.environ = after_failure, say or (lambda _: None), dict(os.environ if environ is None else environ)
        self.cwd = Path(cwd or os.getcwd())
        self.entry, self.told, self.alone_since, self.go_anyway = None, None, {}, go_anyway
        self.needs_file = None

    # -------- joining

    def _new_entry(self, line):
        home = claims._repository_of(self.cwd.resolve())
        shown = " ".join(self.command)[:SHOWN_COMMAND]
        entry = {"id": secrets.token_hex(6), "what": self.what, "by": self.by, "joined": line["next"], "joinedAt": _stamp(),
                 "repository": home[0] if home else None, "command": shown, "pc": this_pc.record(self.environ),
                 "key": " ".join([home[0] if home else "", *(w.replace("\\", "/").rsplit("/", 1)[-1] for w in self.command)])[:SHOWN_COMMAND]}
        return entry

    def _place_to_take_up(self, line):
        """A place this session left: the same command's, else its oldest."""
        mine = [e for e in _in_line(line, self.what) if claims._of_session(e, self.by, self.session) and not _waiting(e)]
        shown = " ".join(self.command)[:SHOWN_COMMAND]
        return min(mine, key=lambda e: (e.get("command") != shown, e["joined"]), default=None)

    def _filled(self, entry):
        entry = {k: v for k, v in entry.items() if k not in ("kept", "keptUntil", "goneSince", "session", "note", "met", "needs")}
        entry.update(by=self.by, runner={"pid": os.getpid(), "seen": _stamp(), "pc": this_pc.identity(self.environ)}, after=self.after,
                     lands=self.lands, more=self.more)
        entry.pop("lets", None)
        if self.lets:
            entry["lets"] = self.lets
        if self.session:
            entry["session"] = self.session
        if self.note:
            entry["note"] = self.note
        return entry

    def _met_already(self, line, held):
        """Names waited for whose last run passed, when they are neither in the line nor running: nothing more will come."""
        met = []
        for wait in self.after:
            here = [e for e in _in_line(line, self.what) if claims.same_thing(e["by"]) == wait]
            if claims_line.split(wait)[1] or here or (held and claims.same_thing(held["by"]) == wait):
                continue
            last = next((r for r in reversed(line["runs"]) if claims.same_thing(r["by"]) == wait), None)
            if last and last.get("passed") and not last.get("more"):
                met.append(wait)
                self.say(f"{last['by']}'s run passed already, at {last['ended']}: that wait is met.")
        return met

    def _learned(self, old, others, held, books, landed):
        """The waits its last run's failed check stated (SC63), which this one takes up by itself: those still coming. The rest are said."""
        found = []
        for need in (old or {}).get("needs") or []:
            wait = need["wait"]
            if self.go_anyway or wait in self.after:
                continue
            version = claims_line.split(wait)[1]
            passed = version is None and next((r for r in reversed(books.line["runs"]) if claims.same_thing(r["by"]) == wait and r.get("passed")
                                               and not r.get("more") and (_since(need["at"]) or 0) > (_since(r["ended"]) or 0)), None)
            if passed or claims_line.is_met(wait, {"passed": [], "landed": landed}):
                self.say(f"What the last check needed has come: {need['what']}.")
                continue
            if not (claims_line.bringer(wait, views(others)) or self._has_the_turn(wait, held) or self._claims_for(wait, books.claims)):
                self.say(f"The last check needed {need['what']}, which nobody brings or claims any more, so this goes without waiting for it.")
                continue
            found.append(need)
        return found

    def join(self):
        """Joins the line, or takes up the place this session left. Refused, with nothing changed, when it would close a circle or
        waits for something nobody brings or claims."""
        landed = self.main.landed(self._all_waits())
        with change(self.board) as books:
            claims._name_is_free([*books.claims, *books.line["line"]], self.by, self.session)
            held = turn(books.claims, self.what)
            if held and (held.get("run") or {}).get("keptUntil") and claims._of_session(held, self.by, self.session):
                # Its run failed and it kept the PC: the same turn goes on.
                entry = self._filled({**self._new_entry(books.line), **{k: v for k, v in held["run"]["place"].items()
                                                                       if k in ("joined", "joinedAt", "passedBy", "marked")}})
                books.claims = [c for c in books.claims if c is not held] + [_claim_of(entry)]
                self.entry = entry
                return
            old = self._place_to_take_up(books.line)
            entry = self._filled({**self._new_entry(books.line), **({k: old[k] for k in ("id", "joined", "joinedAt", "passedBy", "marked")
                                                                    if k in old} if old else {})})
            entry["met"] = self._met_already(books.line, held)
            others = [e for e in _in_line(books.line, self.what) if e is not old]
            learned = self._learned(old, others, held, books, landed)
            if learned:
                self.after = [*self.after, *(n["wait"] for n in learned)]
                entry.update(after=self.after, needs=learned)
                self.say("The last check failed for want of " + "; ".join(f"{n['what']}, which {n['by']} brings" for n in learned)
                         + ". This waits for it. To go without: --go-anyway.")
            self._refuse_circle(entry, others, held, landed)
            self._refuse_nobody(entry, others, held, books, landed)
            for wait in self.lets:
                if not claims_line.bringer(wait, views(others)):
                    self.say(f"{wait} does not stand in the line now, so there is nobody to let past yet.")
            if not old:
                books.line["next"] += 1
            books.line["line"] = [e for e in books.line["line"] if e is not old] + [entry]
            books.claims = claims._seen(books.claims, self.session)
            self.entry = entry
            settle(books, self.what, landed)
        if old:
            self.say(f"Took up its place again, number {entry['joined']}.")

    def _all_waits(self):
        try:
            return [*self.after, *(w for e in _in_line(read_line(self.board), self.what) for w in e.get("after") or [])]
        except LineUnreadable:
            return self.after

    def _refuse_circle(self, entry, others, held, landed):
        world = {"passed": [], "landed": landed}
        seen = views([*others, *([{**held["run"]["place"], "by": held["by"]}] if held and held.get("run") else [])])
        mine = views([entry])[0]
        circle = claims_line.ring(mine, seen, world)
        if circle:
            raise NeverRan(f"this would close a circle, where everybody waits for ever: {', which waits for '.join(circle)}. "
                           "Take one of the waits away, or ask that session")

    def _refuse_nobody(self, entry, others, held, books, landed):
        world = {"passed": [], "landed": landed}
        ahead = views(others)
        for wait in claims_line.unmet(views([entry])[0], world):
            if claims_line.bringer(wait, ahead) or self._has_the_turn(wait, held):
                continue
            claimed = self._claims_for(wait, books.claims)
            if not claimed:
                raise NeverRan(f"it waits for {wait}, which nobody in the line brings and nobody claims, so its turn would never come. "
                               "Check the words, or leave that --after out")
            whose = claims.state_words(claims.state_of(claimed[0], books.claims), claimed[0].get("session"))
            self.say(f"Nobody in the line brings {wait} yet. {claimed[0]['by']} claims {claimed[0]['what']} (its session: {whose}).")

    def _has_the_turn(self, wait, held):
        if not held or not held.get("run"):
            return False
        return claims_line.bringer(wait, views([{**held["run"]["place"], "by": held["by"]}])) is not None

    def _claims_for(self, wait, held):
        """The claims that say somebody works on what is waited for."""
        product, version = claims_line.split(wait)
        if version is None:
            return [c for c in held if claims.same_thing(c["by"]) == wait and claims.same_thing(c["what"]) != claims.same_thing(self.what)]
        found = []
        for claim in held:
            key = claims._key(claim["what"], self.known)
            if key.version == version and (product in key.products or not self.known.products):
                found.append(claim)
        return found

    # -------- waiting

    def wait(self, sleep=time.sleep, clock=time.monotonic):
        """Waits for the turn; NeverRan when there is no use in waiting on, its place kept."""
        while True:
            waiting = self._look(clock)
            if waiting is None:
                return
            sleep(POLL_S * max(1.0, waiting / MANY))

    def _look(self, clock):
        """One look: None once the turn has come, else how many wait."""
        landed = self.main.landed(self._all_waits())
        try:
            held, line = claims.read_board(self.board), read_line(self.board)
        except LineUnreadable:
            held, line = None, None
        except claims.BoardUnreadable:
            claims.mend(self.board)
            return 1
        if held is not None and self._mine(turn(held, self.what)):
            return None
        there = line and next((e for e in line["line"] if e["id"] == self.entry["id"]), None)
        has = held is not None and turn(held, self.what)
        if there is None or not has or left_behind(has):
            with change(self.board) as books:
                if self._mine(turn(books.claims, self.what)):
                    return None
                if self.entry["id"] in books.line["left"]:
                    raise NeverRan("its place in the line was given up (claims release)")
                if not any(e["id"] == self.entry["id"] for e in books.line["line"]):
                    books.line["line"].append(self.entry)       # the file was damaged, or an older hand lost it: back with its own number
                    books.line["next"] = max(books.line["next"], self.entry["joined"] + 1)
                if self._mine(settle(books, self.what, landed)):
                    return None
                held, line = books.claims, books.line
        self._tell(held, line, landed)
        self._wake(held, line, landed, clock)
        return len(_in_line(line, self.what))

    def _mine(self, claim):
        return bool(claim) and (claim.get("run") or {}).get("id") == self.entry["id"]

    def _tell(self, held, line, landed):
        """Says where it stands, when that changed."""
        found = standing(held, line, self.what, landed)
        mine = next((w for w in found["waiting"] if w["id"] == self.entry["id"]), None)
        if mine is None:
            return
        holder = found["holder"]
        now = (mine["place"], mine["why"], holder and holder["by"])
        if now != self.told:
            self.told = now
            self.say(f"Number {mine['place']} of {len(found['waiting'])} in line for {self.what}: {mine['why']}. "
                     + (f"{holder['by']} has it, {holder['words']}." if holder else "Nobody has it."))

    def _wake(self, held, line, landed, clock):
        """Ends the waiting, its place kept, once there has been no use in it for ten minutes, or it stands in a circle that arose later."""
        entries = _in_line(line, self.what)
        entry = next((e for e in entries if e["id"] == self.entry["id"]), None)
        if entry is None:
            return
        world, others = {"passed": [], "landed": landed}, [e for e in entries if e is not entry]
        seen = views(others)
        has = turn(held, self.what)
        running = views([{**has["run"]["place"], "by": has["by"]}]) if has and has.get("run") else []
        circle = claims_line.ring(views([entry])[0], [*seen, *running], world)
        if circle and entry["joined"] == max(e["joined"] for e in entries if claims.same_thing(e["by"]) in circle):
            raise NeverRan(f"it stands in a circle: {', which waits for '.join(circle)}. Its place is kept: run it again without that "
                           "--after, or ask that session")
        reasons = {w: self._nobody_there(w, held, entries, others, seen) for w in claims_line.unmet(views([entry])[0], world)}
        if (has and not has.get("run") and claims.state_of(has, held) == agent_programs.NOT_RUNNING
                and (claims_line.pick(views(entries), world) or [{}])[0].get("id") == entry["id"]):
            reasons[self.what] = (f"{has['by']} claimed it by hand, and its session is "
                                  f"{claims.state_words(agent_programs.NOT_RUNNING, has.get('session'))}. If it will not come back to it: "
                                  f"claims release \"{self.what}\" --by \"{self.by}\" --force")
        self.alone_since = {w: self.alone_since.get(w, clock()) for w, reason in reasons.items() if reason}
        for wait, since in self.alone_since.items():
            if clock() - since >= WAKE_S:
                raise NeverRan(f"it has waited {WAKE_S / 60:.0f} minutes for {wait}, and {reasons[wait]}. Its place is kept: run the same "
                               f"command again to wait on, or {'with --go-anyway' if self._is_learned(wait) else 'without that --after'} to go")

    def _is_learned(self, wait):
        return any(n["wait"] == wait for n in self.entry.get("needs") or [])

    def _nobody_there(self, wait, held, entries, others, seen):
        """Why nobody is there to meet a wait now, or None while somebody may."""
        coming = claims_line.bringer(wait, seen)
        if coming:
            entry = next(e for e in others if e["id"] == coming["id"])
            state = agent_programs.state(entry.get("session"), claims.sessions_on([*held, *entries]))
            if _waiting(entry) or state == agent_programs.RUNNING:
                return None
            return f"{entry['by']}'s place is kept, but its session is {claims.state_words(state, entry.get('session'))}"
        if self._has_the_turn(wait, turn(held, self.what)):
            return None
        claimed = self._claims_for(wait, held)
        if not claimed:
            return "nobody in the line brings it or claims it any more"
        if any(claims.state_of(c, held) != agent_programs.NOT_RUNNING for c in claimed):
            return None
        return f"{claimed[0]['by']}'s session is {claims.state_words(agent_programs.NOT_RUNNING, claimed[0].get('session'))}"

    # -------- running

    def run(self):
        """Runs the command in its turn and lets go, however it ends. Returns the command's own exit code."""
        code, process = NEVER_RAN, None
        job = _tie()
        try:
            process = self._start()
            self._note_child(process)
            code = self._watch(process)
        except KeyboardInterrupt:
            code = 130
        finally:
            if process is not None and process.poll() is None:
                child_runs.end_tree(process)
            _untie(job)
            self.finish(code, ran=process is not None)
        return code

    def _start(self):
        program = shutil.which(self.command[0], path=self.environ.get("PATH")) or self.command[0]
        try:
            around = json.loads(self.environ.get(INSIDE) or "{}")
        except ValueError:
            around = {}
        self.needs_file = Path(tempfile.gettempdir()) / f"claims-needs-{self.entry['id']}.jsonl"
        self.needs_file.unlink(missing_ok=True)
        env = {**self.environ, INSIDE: json.dumps({**around, claims.same_thing(self.what): self.entry["id"]}), NEEDS: str(self.needs_file)}
        ends_with_us = {"preexec_fn": _end_with_parent} if sys.platform.startswith("linux") else {}
        try:
            return subprocess.Popen([program, *self.command[1:]], cwd=self.cwd, env=env, **ends_with_us)
        except OSError as error:
            raise NeverRan(f"the command could not be started: {error}") from None

    def _note_child(self, process):
        with change(self.board) as books:
            claim = turn(books.claims, self.what)
            if self._mine(claim):
                books.claims = [({**c, "run": {**c["run"], "child": process.pid, "childSeen": _stamp()}} if c is claim else c)
                                for c in books.claims]
                self.claim = turn(books.claims, self.what)

    def _watch(self, process):
        began = time.monotonic()
        while True:
            left = None if self.limit is None else self.limit * 60 - (time.monotonic() - began)
            if left is not None and left <= 0:
                self.say(f"Past its limit of {self.limit:g} minutes: ended.")
                child_runs.end_tree(process)
                return OUT_OF_TIME
            try:
                return process.wait(HEARTBEAT_S if left is None else min(HEARTBEAT_S, left))
            except subprocess.TimeoutExpired:
                try:
                    self._still_mine()
                except claims.ClaimError as busy:
                    self.say(f"Could not look at its claim: {busy}")

    def _still_mine(self):
        """Puts its claim back when something lost it; leaves alone what another took over by force."""
        held = turn(claims.read_board(self.board), self.what)
        if self._mine(held) or not getattr(self, "claim", None) or (held and not self._lost(held)):
            return
        with change(self.board) as books:
            held = turn(books.claims, self.what)
            if held is None or self._lost(held):
                books.claims = [c for c in books.claims if c is not held] + [self.claim]

    def _lost(self, held):
        """Whether the claim is this session's own, with the run missing: an older kit wrote it again."""
        return not held.get("run") and claims._of_session(held, self.by, self.session)

    def _stated(self):
        """What the command's checks said they need, each once."""
        if self.needs_file is None:
            return []
        try:
            lines = self.needs_file.read_text(encoding="utf-8").splitlines()
            self.needs_file.unlink(missing_ok=True)
        except (OSError, UnicodeDecodeError):
            return []
        found = {}
        for line in lines:
            try:
                said = json.loads(line)
                what, why = " ".join(str(said["what"]).split())[:claims.MAX_WORDS], " ".join(str(said.get("why") or "").split())[:MAX_WHY]
            except (ValueError, KeyError, TypeError):
                continue
            if what:
                found.setdefault(claims.same_thing(what), {"what": what, "why": why})
        return list(found.values())[:MAX_NEEDS]

    def _whose(self, need, others, books, landed):
        """(what to say of something a check needed, the wait it becomes or None): whoever brings or claims it, never a guess."""
        what = need["what"]
        said = what + (f" ({need['why']})" if need["why"] else "")
        try:
            wait = meaning(what, self.known)
        except NeverRan:
            wait = claims.same_thing(what)
        if claims_line.is_met(wait, {"passed": [], "landed": landed}):
            return f"needs {said}. main holds it by now: bring it in, then run the same command again.", None
        version = claims_line.split(wait)[1]
        claimed = self._claims_for(wait, books.claims) if version else [c for c in books.claims if claims.same_thing(c["what"]) == wait]
        if any(claims._of_session(c, self.by, self.session) for c in claimed):
            return f"needs {said}. This session claims it, so it is yours to put right.", None
        brings = claims_line.bringer(wait, views(others)) if version else None
        entry = next((e for e in others if brings and e["id"] == brings["id"]), None)
        if entry is None and not claimed:
            return f"needs {said}. Nobody claims it, so nobody is known to bring it: put it right here, or ask the other sessions.", None
        by = entry["by"] if entry else claimed[0]["by"]
        state = agent_programs.state((entry or claimed[0]).get("session"), claims.sessions_on([*books.claims, *others]))
        who = f"needs {said}. {by} {'brings' if entry else 'claims'} it"
        if state == agent_programs.NOT_RUNNING:
            return f"{who}, but its session is {claims.state_words(state, (entry or claimed[0]).get('session'))}: ask the owner.", None
        wait = wait if version else claims.same_thing(by)
        mine = {**views([self.entry])[0], "after": [*(self.entry.get("after") or []), wait]}
        circle = claims_line.ring(mine, views(others), {"passed": [], "landed": landed})
        if circle:
            return (f"{who}, but that is a circle: {', which waits for '.join(circle)}. No wait was set. One of you lands in two parts, the one "
                    "the other needs first: agree which by a message."), None
        return f"{who}.", {"wait": wait, "what": what, "by": by, "at": _stamp()}

    def finish(self, code, ran=True):
        """Lets go: writes the run down, meets the waits for it, does what the setting says after a failure, and hands the turn on."""
        passed = code == 0
        stated = self._stated() if ran and not passed else []
        landed = self.main.landed([*self._all_waits(), *self._versions(stated)], fetch=False)
        learned = []
        with change(self.board) as books:
            claim = turn(books.claims, self.what)
            if claim is not None and not self._mine(claim):
                if not self._lost(claim):
                    self.say(f"{claim['by']} took {self.what} over meanwhile, so there is nothing to let go.")
                    return
                claim = {**self.claim}
            if claim is None:
                claim = getattr(self, "claim", None) or _claim_of(self.entry)
            books.claims = [c for c in books.claims if c is not turn(books.claims, self.what)]
            line = books.line
            if ran:
                _record(line, claim, passed, code)
            if passed and not self.more:
                me = claims.same_thing(self.by)
                for entry in _in_line(line, self.what):
                    if me in (entry.get("after") or []) and me not in (entry.get("met") or []):
                        entry["met"] = [*(entry.get("met") or []), me]
            place = "it lets go"
            for need in stated:
                words, wait = self._whose(need, _in_line(line, self.what), books, landed)
                self.say(f"The check {words}")
                learned += [wait] if wait else []
            if learned and claim.get("run", {}).get("place"):       # it waits for others, so it never keeps them out (SC65)
                _back_in_line(line, claim, None, "failed")
                kept = line["line"][-1]
                kept.update(after=list(dict.fromkeys([*(kept.get("after") or []), *(n["wait"] for n in learned)])), needs=learned)
                place = ("it lets go, and its place is kept for an hour. Run the same command again: it then goes once "
                         + " and ".join(n["what"] for n in learned) + " came")
            elif not passed and self.after_failure == LET_GO:
                _back_in_line(line, claim, None, "failed")
                place = "it lets go, and its place is kept for an hour: mend it, then run the same command again"
            elif not passed and self.after_failure.startswith("keep-"):
                minutes = int(self.after_failure.removeprefix("keep-"))
                until = _stamp(claims._now() + timedelta(minutes=minutes))
                books.claims = [*books.claims, {**claim, "run": {**claim["run"], "keptUntil": until}}]
                place = f"it keeps {self.what} for {minutes} minutes: mend it, then run the same command again"
            following = settle(books, self.what, landed)
        took = (_since(claim["run"]["began"]) or 0) / 60
        self.say(f"{'Passed' if passed else f'Failed (exit code {code})' if ran else 'Never ran'} after {took:.1f} min; {place}."
                 + (f" Next: {following['by']}." if following else ""))


    def _versions(self, stated):
        found = []
        for need in stated:
            try:
                found.append(meaning(need["what"], self.known))
            except NeverRan:
                continue
        return found


# ---------------------------------------------------------------- the command and all it started end with the runner

def _end_with_parent():
    """In a Linux child, before its command: the system ends it when its parent dies."""
    import ctypes
    ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL)


def _limits(kernel, job, flags):
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD), ("c", ctypes.c_size_t),
                    ("d", ctypes.c_size_t), ("e", wintypes.DWORD), ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("Basic", Basic), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]

    extended_limit_information, wanted = 9, Extended()
    wanted.Basic.LimitFlags = flags
    kernel.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    return kernel.SetInformationJobObject(job, extended_limit_information, ctypes.byref(wanted), ctypes.sizeof(wanted))


def _tie():
    """On Windows, puts this program in a job of its own that ends everything in it when the program goes, so all it starts from here
    on is in it. None elsewhere, or where Windows refuses: a turn then waits for the command itself to end."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        job = kernel.CreateJobObjectW(None, None)
        kill_on_close = 0x2000
        if job and _limits(kernel, job, kill_on_close) and kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess()):
            return kernel, job
    except (OSError, AttributeError):
        pass
    return None


def _untie(job):
    """After a normal end: what the command left running on purpose (a compiler's server, git's file watcher) stays."""
    if job:
        _limits(*job, 0)


# ---------------------------------------------------------------- how a line stands

def usual_minutes(runs, key):
    """How long this command usually takes in its repository: the middle one of its last five that passed, or None."""
    took = [((agent_programs.seconds(r["ended"]) or 0) - (agent_programs.seconds(r["began"]) or 0)) / 60
            for r in runs if key and r.get("key") == key and r.get("passed")]
    return round(statistics.median(took[-USUAL_OF:]), 1) if took else None


def standing(held, line, what, landed, now=None):
    """How one thing's line stands: who has it, and who waits in the order they will go. Plain data."""
    entries, has = _in_line(line, what), turn(held, what)
    holder, current = None, None
    if has:
        run = has.get("run") or {}
        minutes, usual = round((_since(run.get("began") or has.get("taken"), now) or 0) / 60, 1), usual_minutes(line["runs"], run.get("key"))
        stuck = bool(run and usual and minutes > usual * STUCK_TIMES and not run.get("keptUntil"))
        if run.get("keptUntil"):
            words = f"its run failed, and it keeps it until {run['keptUntil']}"
        elif not run:
            words = f"claimed by hand, {minutes:g} min"
        else:
            words = (f"running {minutes:g} min of about {usual:g}" if usual else f"running {minutes:g} min, usual not known yet")
            words += "; looks stuck" if stuck else ""
        holder = {"by": has["by"], "minutes": minutes, "usual": usual, "stuck": stuck, "words": words, "byHand": not run,
                  "keptUntil": run.get("keptUntil"), "began": run.get("began"), "command": run.get("command"),
                  "repository": run.get("repository"), "note": run.get("note")}
        current = views([{**run["place"], "by": has["by"]}])[0] if run.get("place") else None
    by_id, waiting = {e["id"]: e for e in entries}, []
    others = [*claims.sessions_on(held), *(e["session"] for e in entries if e.get("session"))]
    seen, names = views(entries), {e["id"]: e["by"] for e in entries}
    for place, (view, why, stuck) in enumerate(claims_line.forecast(views(entries), {"passed": [], "landed": landed}, current), 1):
        entry = by_id[view["id"]]
        state = agent_programs.state(entry.get("session"), others)
        words = claims_line.words(why)
        if entry.get("kept"):
            wants = " and ".join(f"{n.get('what')} from {n.get('by')}" for n in entry.get("needs") or [])
            words = f"its run failed{f': it needs {wants}' if wants else ''}; its place is kept until {entry.get('keptUntil')}"
        elif stuck and why[0] == claims_line.AWAY:
            words = f"nobody waits there now (its session: {claims.state_words(state, entry.get('session'), now)}); its place is kept for a day"
        polite = [names[other["id"]] for other in claims_line.let_past(next(v for v in seen if v["id"] == entry["id"]), seen,
                                                                        {"passed": [], "landed": landed})]
        if polite:
            words += f"; it lets {' and '.join(polite)} go first while it can"
        waiting.append({"id": entry["id"], "place": place, "by": entry["by"], "why": words, "stuck": stuck, "state": state,
                        "kept": entry.get("kept"), "joinedAt": entry.get("joinedAt"),
                        "minutes": round((_since(entry.get("joinedAt"), now) or 0) / 60, 1), "after": entry.get("after") or [],
                        "lets": entry.get("lets") or [],
                        "lands": entry.get("lands") or [], "note": entry.get("note"), "command": entry.get("command"),
                        "marked": bool(entry.get("marked")), "repository": entry.get("repository"),
                        "usual": usual_minutes(line["runs"], entry.get("key"))})
    return {"what": what, "holder": holder, "waiting": waiting}


def lines(board, held, landed=None, now=None):
    """How every line stands, one for each thing that has one or is held by a run, and the runs that ended; LineUnreadable passes."""
    line = read_line(board)
    things = {}
    for item in [*(c for c in held if c.get("run")), *line["line"]]:
        things.setdefault(claims.same_thing(item["what"]), item["what"])
    return [standing(held, line, what, landed or {}, now) for what in things.values()], line["runs"]


def put_next(board, who, what, main=None):
    """The person's own press (SC29): marks one waiting session, by its place's ID or its name, to go next, and takes the mark off any other.
    On the one that has it, takes it off. Never past a stated wait: one that cannot go yet is refused, with its reason. Returns
    (the entry, whether it is marked now)."""
    waits = [w for e in read_line(board)["line"] for w in e.get("after") or []]
    landed = (main or Main({})).landed(waits, fetch=False) if waits else {}
    with change(board) as books:
        entries, name = _in_line(books.line, what), claims.same_thing(who)
        entry = next((e for e in entries if e["id"] == who), None) or min(
            (e for e in entries if claims.same_thing(e["by"]) == name), key=lambda e: e["joined"], default=None)
        if entry is None:
            raise claims.ClaimError(f"{who} waits in no line for {what} now")
        if entry.get("marked"):
            entry.pop("marked")
            return dict(entry), False
        place = next(w for w in standing(books.claims, books.line, what, landed)["waiting"] if w["id"] == entry["id"])
        if place["stuck"]:
            raise claims.ClaimError(f"{entry['by']} cannot go yet: {place['why']}")
        for other in entries:
            other.pop("marked", None)
        entry["marked"] = True
        return dict(entry), True


# ---------------------------------------------------------------- the command

def after_failure(environ=None):
    """The owner's setting for a run that failed; the first when nothing is set, or something this kit does not know."""
    found = paths.where(*FAILED, None, environ)
    return found[1] if found and found[1] in dict(AFTER_FAILURE) else LET_GO


def inside(what, held, environ=None):
    """Whether this command already runs inside a run that has this thing now."""
    environ = os.environ if environ is None else environ
    try:
        around = json.loads(environ.get(INSIDE) or "{}")
    except ValueError:
        return False
    mine = around.get(claims.same_thing(what)) if isinstance(around, dict) else None
    return bool(mine) and ((turn(held, what) or {}).get("run") or {}).get("id") == mine


def main(args, board, session, environ=None, cwd=None, err=None):
    """`claims run`: the exit code is the command's own, or NEVER_RAN."""
    err = err or sys.stderr
    environ = dict(os.environ if environ is None else environ)

    def say(words):
        err.write(f"claims run: {words}\n")
        err.flush()

    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    try:
        if not command:
            raise NeverRan("name the command after --, such as: claims run \"PC heavy run\" --by SESSION -- python scripts/check-all.py")
        claims.mend(board)
        if inside(args.what, claims.read_board(board), environ):
            return subprocess.call([shutil.which(command[0], path=environ.get("PATH")) or command[0], *command[1:]], cwd=cwd, env=environ)
        run = Run(board, args.what, args.by, command, after=args.after or (), lands=args.lands or (), more=args.more, note=args.note,
                  limit=args.limit, session=session, known=claims.known_names(environ), main=Main.of(environ),
                  after_failure=after_failure(environ), go_anyway=args.go_anyway, cwd=cwd, say=say, environ=environ,
                  let_pass=args.let_pass or ())
        if sys.platform != "win32" and threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
        run.join()
        run.wait()
        say(f"{run.what} is yours: running {' '.join(command)[:120]}")
        return run.run()
    except claims.ClaimError as refused:
        say(f"the command was not run: {refused}.")
        return NEVER_RAN
    except KeyboardInterrupt:
        say("stopped while waiting; its place is kept for a day. To give it up: claims release.")
        return 130
