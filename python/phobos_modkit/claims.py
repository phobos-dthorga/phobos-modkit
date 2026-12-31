"""claims: who is working on what, so agent sessions sharing a machine never take the same version number or test row (1.44.0).

    claims list                                         every claim, oldest first, with its age
    claims take WHAT --by SESSION [--note TEXT]         holds WHAT for a session; refused while another session holds it
    claims release WHAT --by SESSION [--force]          lets it go (--force: one another session left behind)
    claims release --all --by SESSION                   lets go of everything a session holds
    claims mine [--by SESSION] [--session-start]        what this session still holds; silent at a session's start when it holds nothing
    claims files [--root REPO]                          whose each changed file of a checkout is, and its worktrees (checkout_state.py)
    claims run WHAT --by SESSION [--after X] -- COMMAND  waits in line for WHAT, runs COMMAND, lets go however it ends (claims_run.py)

WHAT is a few plain words naming the thing: "phobos-modkit 1.44.0", "phobos-rimworld row 237", "D'thorga Framework 0.174.0".
Two claims are the same thing when their words match, ignoring case and spacing. Since 1.232.0 (the owner's word of 11 Dec 2026,
after "PhobosFramework 0.608.0" and "phobos-rimworld Framework 0.608.0" were both taken) two claims also clash when they could mean
the same thing worded differently:
- a version: the same number, and words that name the same product by any name it has (its ID, a name it has or had, its folder,
  a package ID), from the products of every repository on the games list. A repository's name before them narrows it to that
  repository's products; words that could name several products clash with each of them.
- test rows: "row 2245", "rows 2246-2247" and "rows 12, 14 to 16" clash when a number is in both, unless they name different
  repositories.
- a file (1.281.0; the owner's answer of 18 Dec 2026, card claims-one-name, after "config/decisions.json" and "phobos-rimworld
  config/decisions.json" were both held at once): `take` and `release`, run inside a repository, turn a path into the repository's
  name and the path from its top, so both spellings are one claim. A submodule's checkout counts as inside the repository that holds
  it, and a worktree as its repository. A claim taken before, with a bare path, still clashes with the same path in any repository.
A session names itself as other sessions address it (phobos-rimworld-11). Since 1.364.0 a claim also keeps which agent session took it
(agent_programs.py: its program, its own ID, its process number and when it was last seen), so the board can say whether that session
runs now, and a name already in use by another running session is refused. Two claims are one session's when their IDs match, else
when their names do. A claim never expires by itself: one older than a day
is shown as old, so a session that ended without letting go is easy to see, and --force lets another session take it over.

The board is one file, claims.json in D'thorga Companion's folder (claimsPath, PHOBOS_CLAIMS), changed under a lock file and
written whole; the Companion's Home shows it (owner's go-ahead, 19 Nov 2026, the Companion's docs/later.md item 3).

A board that cannot be read is never taken for an empty one (1.333.0, after a power cut on 24 Dec 2026 left it full of random bytes
and `list` said "nothing held"). Each change goes to the disk before it replaces the board, and the board as it was before that
change stays beside it, as claims.json.last-good. When the board is damaged, or gone while that copy is there, `list` says so and shows
the copy's claims, changing nothing; the next `take` or `release` sets the damaged file aside, puts the copy back and says so. With no
copy to put back, both refuse.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import sys

from . import agent_programs, file_lock, this_pc
from .files import atomic_write
from .manifest import OWNER_PRESS, READS, RUNS, WRITES
from .paths import companion_data, resolve, store_name
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3
BOARD = ("claimsPath", "PHOBOS_CLAIMS")
BOARD_FORMAT = 1
OLD_HOURS = 24
LOCK_WAIT_S = 10.0
LOCK_STALE_S = 60.0
MAX_WORDS = 200
MAX_NOTE = 500
LAST_GOOD = ".last-good"        # the board as it was before its last change, beside it
SET_ASIDE = ".damaged-"         # a damaged board, set aside with the time


class ClaimError(ValueError):
    """A request this command refuses, with the reason in words."""


class BoardUnreadable(ClaimError):
    """The board is there but says nothing that can be read, or is gone while its last good copy is there. `why` says what is wrong;
    `damaged` is false when it could only not be opened, so it may be whole; `copy` holds the last good copy's claims, None without
    one, and `copied` when that copy was written."""

    def __init__(self, path, why, damaged, copy, copied):
        self.path, self.why, self.damaged, self.copy, self.copied = Path(path), why, damaged, copy, copied
        super().__init__(f"the claims board {why}, so what is held cannot be told ({path}); {self.way_back()}")

    def way_back(self):
        """How the board comes back, in words."""
        if not self.damaged:
            return "another program may hold it: try again in a moment"
        if self.copy is None:
            return ("there is no last good copy beside it: ask each session what it holds, or read an earlier `claims list` in a "
                    "session's transcript, then write the board again, or move the file away to start an empty one")
        return (f"the next `claims take` or `claims release` sets it aside and puts back the last good copy, {_held(self.copy)} as of "
                f"{self.copied}; a change made just before the damage may be missing")


def board_file(environ=None):
    """The claims board: claimsPath, else claims.json in D'thorga Companion's folder."""
    return resolve(*BOARD, companion_data(environ) / "claims.json", None, environ)


def same_thing(words):
    """What makes two claims the same: their words, ignoring case and spacing."""
    return " ".join(str(words).split()).casefold()


_VERSION = re.compile(r"(?<![\w.])v?(\d+\.\d+(?:\.\d+)*)(?![\w.])", re.IGNORECASE)
_ROWS = re.compile(r"\brows?\b(.*)", re.IGNORECASE)
_ROW_SPAN = re.compile(r"(\d+)\s*(?:-|\u2013|to)\s*(\d+)|(\d+)", re.IGNORECASE)
_NOISE = {"phobos", "dthorga", "test", "version"}
MAX_SPAN = 1000


def _plain(words):
    """Words as a tuple of plain parts: CamelCase and punctuation split, case and apostrophes ignored, the brand's prefixes left out
    ("PhobosRadioFramework", "D'thorga Radio Framework" and "radio-framework" are all (radio, framework))."""
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", re.sub(r"['\u2019]", "", str(words)))
    return tuple(part for part in (t.casefold() for t in re.split(r"[^0-9A-Za-z]+", text) if t) if part not in _NOISE)


@dataclass(frozen=True)
class Known:
    """What the board knows of names: each repository's name and its products' plain names, to tell when two wordings mean one thing."""
    repositories: tuple = ()      # (repository folder name, its plain parts)
    products: tuple = ()          # (product ID, its repository's folder name, frozenset of its names as plain parts run together)

    @staticmethod
    def of(repository_products):
        """From {repository folder name: [Product, ...]}."""
        repositories = tuple((name, _plain(name)) for name in repository_products)
        products = tuple((p.id, name, frozenset("".join(_plain(v)) for v in p.known_as()))
                         for name, found in repository_products.items() for p in found)
        return Known(repositories, products)


def _inside(part, whole):
    return bool(part) and any(whole[i:i + len(part)] == part for i in range(len(whole) - len(part) + 1))


_PATH = re.compile(r"^\S*(?:[/\\]\S*|\.[A-Za-z][A-Za-z0-9]*)$")


def _path_like(word):
    """Whether one word reads as a file's path: it has a folder in it, or ends in a file's extension ("config/x.json",
    "CHANGELOG.md"), never a version ("1.44.0")."""
    return bool(_PATH.match(word))


def _repository_of(start):
    """(the repository's name, its checkout's top folder) holding a folder, or None outside one (1.281.0). A submodule's checkout
    belongs to the repository that holds it, and a worktree to its repository, under the worktree's own top."""
    for folder in [start, *start.parents]:
        marker = folder / ".git"
        if marker.is_dir():
            return folder.name, folder
        if marker.is_file():
            try:
                pointer = marker.read_text(encoding="utf-8").strip()
            except OSError:
                return folder.name, folder
            gitdir = Path(pointer.removeprefix("gitdir:").strip().replace("\\", "/"))
            parts = gitdir.parts
            if "worktrees" in parts:
                main = Path(*parts[:parts.index("worktrees")])
                main = (folder / main).resolve() if not main.is_absolute() else main
                return store_name(main), folder
            if "modules" in parts:
                outer = _repository_of(folder.parent)
                if outer is not None:
                    return outer
            return folder.name, folder
    return None


def in_repository(what, cwd=None):
    """A path named inside a repository, as "<repository> <path from its top>" (1.281.0); any other words as they are. A relative
    path is taken from the current folder when it is there, and from the repository's top otherwise; an absolute one names its own
    repository. A path with a space in it stays as it is: the words cannot tell it from a sentence."""
    words = " ".join(str(what or "").split())
    if not words or " " in words or not _path_like(words):
        return words
    here = Path(cwd or os.getcwd()).resolve()
    given = Path(words.replace("\\", "/"))
    found = _repository_of(given.resolve().parent if given.is_absolute() else here)
    if found is None:
        return words
    name, top = found
    if given.is_absolute():
        target = given
    else:
        target = here / given if (here / given).exists() else top / given
    try:
        relative = target.resolve().relative_to(top.resolve()).as_posix()
    except ValueError:
        return words
    return words if relative in ("", ".") else f"{name} {relative}"


def _file_of(text):
    """(the repository named or None, the path) when a claim's words name one file: a path, alone or after one word."""
    parts = str(text).split()
    if 1 <= len(parts) <= 2 and _path_like(parts[-1]):
        return (parts[0].casefold() if len(parts) == 2 else None), parts[-1].replace("\\", "/").removeprefix("./").casefold()
    return None, None


def file_of(what):
    """(the repository named, case folded, or None; the path, case folded) when a claim's words name one file, else (None, None)
    (1.289.0, for design-progress plan's held-now clash): the same reading `clash` uses."""
    return _file_of(what)


def age_words(hours):
    """A claim's age as the board shows it: "24 min", "3.5 h", "?" when its time cannot be read."""
    return _age(hours)


@dataclass(frozen=True)
class _Key:
    words: str
    version: str | None
    products: frozenset
    repositories: frozenset | None
    rows: frozenset
    file: str | None = None
    file_repository: str | None = None


def _key(what, known):
    """What a claim's words mean: its version and the products it could be of, and its rows."""
    text = str(what)
    found = _VERSION.search(text)
    version = found.group(1) if found else None
    rest = _VERSION.sub(" ", text)
    parts = _plain(rest)
    repositories = frozenset(name for name, plain in known.repositories if _inside(plain, parts))
    products = frozenset()
    if version:
        product_parts = parts
        for name, plain in known.repositories:
            if name in repositories:
                product_parts = tuple(p for i, p in enumerate(product_parts)
                                      if not any(product_parts[j:j + len(plain)] == plain and j <= i < j + len(plain)
                                                 for j in range(len(product_parts))))
        # Run together, so "ModKit" and "modkit" are one name; a claim naming only a repository names the product called so.
        wanted = "".join(product_parts) or "".join(parts)
        products = frozenset(identity for identity, repository, plains in known.products
                             if wanted in plains and (not repositories or repository in repositories))
    rows = set()
    tail = _ROWS.search(rest)
    if tail:
        for low, high, one in _ROW_SPAN.findall(tail.group(1)):
            if one:
                rows.add(int(one))
            elif int(high) >= int(low) and int(high) - int(low) <= MAX_SPAN:
                rows.update(range(int(low), int(high) + 1))
    file_repository, file = _file_of(text)
    return _Key(same_thing(text), version, products, repositories or None, frozenset(rows), file, file_repository)


def clash(a, b, known=None):
    """Whether two claims' words could mean the same thing: the same words; the same file, in the same repository or one not named
    (1.281.0); the same version of a product named either way; or a test row in both, in the same repository or one not named."""
    known = known or Known()
    first, second = _key(a, known), _key(b, known)
    if first.words == second.words:
        return True
    if first.file and first.file == second.file:
        return (first.file_repository is None or second.file_repository is None
                or first.file_repository == second.file_repository)
    if first.version and first.version == second.version and first.products & second.products:
        return True
    if first.rows & second.rows:
        return first.repositories is None or second.repositories is None or bool(first.repositories & second.repositories)
    return False


def known_names(environ=None):
    """Every repository on the games list and its products, for clash; nothing when the list cannot be read, so the board still
    matches by words."""
    from . import games_list, products
    try:
        folders = games_list.repositories(games_list.games_file(environ=environ))
    except (games_list.GamesListError, OSError, ValueError):
        return Known()
    return Known.of({Path(folder).name: products.load_or_none(folder) or [] for folder in folders})


def _now(now=None):
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc)


@contextmanager
def _locked(path):
    """Holds the board's lock file while the board is read and rewritten; a lock left by a crashed run is broken after a minute."""
    try:
        with file_lock.held(Path(str(path) + ".lock"), LOCK_WAIT_S, LOCK_STALE_S):
            yield
    except file_lock.LockBusy:
        raise ClaimError("the claims board is busy; try again in a moment") from None


def _held(claims):
    return f"{len(claims)} claim{'' if len(claims) == 1 else 's'}"


def last_good(path):
    """The board's last good copy, beside it."""
    return Path(str(path) + LAST_GOOD)


def _claims_in(data):
    """The claims in a board's bytes; ValueError, saying what is wrong, when they are not a board."""
    if not data:
        raise ValueError("is empty (0 bytes)")
    if not data.strip(b"\0"):
        raise ValueError(f"is all zero bytes ({len(data):,} bytes)")
    try:
        read = json.loads(data.decode("utf-8-sig"))
    except UnicodeDecodeError:
        raise ValueError(f"is not text any more ({len(data):,} bytes)") from None
    except ValueError:
        raise ValueError(f"does not read as JSON any more ({len(data):,} bytes)") from None
    found = read.get("claims") if isinstance(read, dict) else None
    if not isinstance(found, list):
        raise ValueError("holds no list of claims")
    return [c for c in found if isinstance(c, dict) and c.get("what") and c.get("by")]


def _copy_of(path):
    """(the last good copy's claims, when it was written), or (None, None) without one that reads."""
    copy = last_good(path)
    try:
        found = _claims_in(file_lock.patiently(copy.read_bytes))
        return found, datetime.fromtimestamp(copy.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
    except (OSError, ValueError):
        return None, None


def read_board(path):
    """The claims on the board; [] when there has never been one. BoardUnreadable when it is damaged, cannot be opened, or is gone
    while its last good copy is there (1.333.0): never [] for a board that held something."""
    path = Path(path)
    try:
        return _claims_in(file_lock.patiently(path.read_bytes))
    except FileNotFoundError:
        if not last_good(path).exists():
            return []
        why, damaged = "is gone", True
    except OSError as error:
        why, damaged = f"cannot be opened ({error.strerror or error})", False
    except ValueError as error:
        why, damaged = str(error), True
    raise BoardUnreadable(path, why, damaged, *_copy_of(path))


def board_or_copy(path):
    """(claims, trouble): the board's claims and None, or its last good copy's (none without one) and the BoardUnreadable that says
    what is wrong. For a report that only reads."""
    try:
        return read_board(path), None
    except BoardUnreadable as trouble:
        return trouble.copy or [], trouble


def _keep_as(path, kept):
    """Gives a file a second name, replacing what had it, while the first stays. A link writes none of its bytes again, so what a cut
    interrupts is never the copy; a disk without links gets a copy."""
    fresh = file_lock.own_name(kept)
    fresh.unlink(missing_ok=True)
    try:
        try:
            os.link(path, fresh)
        except OSError:
            shutil.copy2(path, fresh)
        file_lock.patiently(lambda: os.replace(fresh, kept))
    finally:
        fresh.unlink(missing_ok=True)


def _write_board(path, claims):
    """Writes the board whole, on the disk before it takes the old one's place, which stays as the last good copy. Only for a caller
    that holds the lock and has just read the board, so what it keeps is known to be good."""
    path = Path(path)
    data = (json.dumps({"format": BOARD_FORMAT, "claims": claims}, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if path.exists():
        _keep_as(path, last_good(path))
    file_lock.patiently(lambda: atomic_write(path, data))


def mend(path, now=None):
    """Puts the last good copy back over a board that is damaged or gone, the damaged file set aside first (1.333.0). Returns what was
    done, {why, setAside, claims, asOf}, or None when the board reads; BoardUnreadable when there is no copy to put back, or the board
    could only not be opened."""
    path = Path(path)
    try:
        read_board(path)
        return None
    except BoardUnreadable:
        pass
    with _locked(path):
        try:
            read_board(path)            # another session may have mended it while this one waited
            return None
        except BoardUnreadable as trouble:
            if not trouble.damaged or trouble.copy is None:
                raise
            aside = None
            if path.exists():
                stamp = f"{path}{SET_ASIDE}{_now(now).strftime('%Y%m%d-%H%M%S')}"
                aside = next(p for p in (Path(stamp + (f"-{n}" if n else "")) for n in range(MAX_SPAN)) if not p.exists())
                _keep_as(path, aside)
            data = last_good(path).read_bytes()
            file_lock.patiently(lambda: atomic_write(path, data))
            return {"why": trouble.why, "setAside": str(aside) if aside else None, "claims": len(trouble.copy),
                    "asOf": trouble.copied}


def _hours(taken, now):
    try:
        then = datetime.fromisoformat(taken)
    except (TypeError, ValueError):
        return None
    return round((now - then).total_seconds() / 3600, 1)


def listed(path, now=None):
    """Every claim, oldest first, each with its age in hours and whether it is old."""
    return _aged(read_board(path), now)


def _aged(claims, now=None):
    now = _now(now)
    found = []
    for claim in sorted(claims, key=lambda c: c.get("taken", "")):
        hours = _hours(claim.get("taken"), now)
        found.append({**claim, "hours": hours, "old": hours is not None and hours >= OLD_HOURS})
    return found


def meanings(path, known=None, now=None):
    """Every claim on the board, oldest first, with what its words mean (1.278.0, for `installs committed`): the version it names and
    the IDs of the products it could be of. A claim naming no version, or no product the games list knows, has none."""
    known = known or Known()
    found = []
    for claim in listed(path, now):
        key = _key(claim["what"], known)
        found.append({**claim, "version": key.version, "products": sorted(key.products)})
    return found


def sessions_on(claims):
    """Every agent session a board's claims were taken by, as each was last seen."""
    return [c["session"] for c in claims if isinstance(c.get("session"), dict)]


def state_of(claim, claims=()):
    """Whether the session holding a claim runs now: agent_programs' running, notRunning or unknown."""
    return agent_programs.state(claim.get("session"), sessions_on(claims))


def state_words(state, session=None, now=None):
    """A session's state as the board says it. A session that is not running may be resumed, so it is never said to have ended."""
    if state == agent_programs.RUNNING:
        return "running"
    if state != agent_programs.NOT_RUNNING:
        return "cannot tell"
    hours = _hours((session or {}).get("seen"), _now(now))
    return ("not running" + (f", last seen {_age(hours)} ago" if hours is not None else "") + "; it may be resumed")


def _of_session(claim, by, session):
    """Whether a claim is this session's: by the agent sessions' own IDs where both have one that matches, else by the name. A name
    in use by another running session is refused before this is asked (_name_is_free)."""
    return agent_programs.same(claim.get("session"), session) is True or claim["by"] == by


def _name_is_free(claims, by, session):
    """Refuses a name another agent session uses while it runs: two sessions under one name could take and let go of each other's
    claims."""
    if session is None:
        return
    for claim in claims:
        if (claim["by"] == by and agent_programs.same(claim.get("session"), session) is False
                and state_of(claim, [*claims, {"session": session}]) == agent_programs.RUNNING):
            start = file_lock.began(claim["session"]["pid"])
            since = _now(datetime.fromtimestamp(start, timezone.utc)).isoformat(timespec="seconds") if start else "?"
            raise ClaimError(f"the name {by} is in use by another session, running since {since}, which holds {claim['what']}; "
                             "give this session a name of its own")


def _seen(claims, session):
    """Writes down on every claim of a session that it was seen now, in this process: a resumed one has a new process number."""
    if session is None:
        return claims
    return [{**c, "session": session} if agent_programs.same(c.get("session"), session) else c for c in claims]


def _check_words(what, by):
    what, by = " ".join(str(what or "").split()), " ".join(str(by or "").split())
    if not what or len(what) > MAX_WORDS:
        raise ClaimError(f"name the thing in a few words (up to {MAX_WORDS} characters)")
    if not by or len(by) > MAX_WORDS:
        raise ClaimError("name the session with --by, as other sessions address it")
    return what, by


def take(path, what, by, note=None, now=None, force=False, known=None, session=None, environ=None):
    """Holds a thing for a session; the same session taking it again refreshes it. Refused while another session holds the same thing
    or one that clashes with it (clash, with what known says of names). `session` is the agent session asking, as
    agent_programs.current gives it. Returns the claim."""
    what, by = _check_words(what, by)
    note = " ".join(str(note or "").split())[:MAX_NOTE] or None
    with _locked(path):
        claims = read_board(path)
        _name_is_free(claims, by, session)
        key = same_thing(what)
        held = next((c for c in claims if same_thing(c["what"]) == key), None)
        if not force:
            _leave_runs_alone(path, held, what, by, session)
        if (held is None or _of_session(held, by, session)) and not force:
            held = next((c for c in claims if not _of_session(c, by, session) and clash(c["what"], what, known)), held)
        if held and not _of_session(held, by, session) and not force:
            same = "" if same_thing(held["what"]) == key else f", which is {what} worded another way"
            raise ClaimError(f"{held['what']} is held by {held['by']} since {held.get('taken', '?')}{same}{_whether_running(held, claims, now)}; "
                             "ask them, or use --force if that session is not running and will not come back to it")
        claims = _seen([c for c in claims if same_thing(c["what"]) != key], session)
        claim = {"what": what, "by": by, "taken": _now(now).isoformat(timespec="seconds"), "pc": this_pc.record(environ)}
        if note:
            claim["note"] = note
        if session:
            claim["session"] = session
        claims.append(claim)
        _write_board(path, claims)
    return claim


def _leave_runs_alone(path, held, what, by, session):
    """Refuses to take by hand what a run of this session has now, or what others wait in line for (1.365.0)."""
    from . import claims_run
    if held and not _of_session(held, by, session):
        return                                                  # refused below, naming who holds it
    if claims_run.going(held):
        raise ClaimError(f"a run of {held['by']} has {held['what']} now, and lets go by itself when it ends")
    if held is None:
        claims_run.refuse_take(path, what, by)


def _whether_running(claim, claims, now=None):
    """", whose session is ..." for a refusal, or nothing when that cannot be told."""
    state = state_of(claim, claims)
    return "" if state == agent_programs.UNKNOWN else f", whose session is {state_words(state, claim.get('session'), now)}"


def held_by(claims, by=None, session=None):
    """The claims a session holds: those under its name, and those its own ID took under any name. A name that only another session
    has used brings that session's claims alone."""
    named = [c for c in claims if c["by"] == by] if by else []
    if named and session and not any(agent_programs.same(c.get("session"), session) is True for c in named):
        return named
    return [c for c in claims if c in named or agent_programs.same(c.get("session"), session) is True]


def release(path, what, by, force=False, everything=False, session=None):
    """Lets a thing go, or everything a session holds; returns the claims let go. What others wait in line for goes to the next of them
    in the same step, near enough: claims_run. A run that is going keeps its claim, since it lets go by itself (1.365.0)."""
    from . import claims_run
    by = " ".join(str(by or "").split())
    if not by:
        raise ClaimError("name the session with --by")
    with _locked(path):
        claims = read_board(path)
        if not force:
            _name_is_free(claims, by, session)
        if everything:
            gone = [c for c in held_by(claims, by, session) if force or not claims_run.going(c)]
        else:
            what, by = _check_words(what, by)
            gone = [c for c in claims if same_thing(c["what"]) == same_thing(what)]
            if not gone:
                raise ClaimError(f"nobody holds {what}")
            if not _of_session(gone[0], by, session) and not force:
                raise ClaimError(f"{gone[0]['what']} is held by {gone[0]['by']}, not {by}{_whether_running(gone[0], claims)}; use --force "
                                 "if that session is not running and will not come back to it")
            if claims_run.going(gone[0]) and not force:
                raise ClaimError(f"a run of {gone[0]['by']} has {gone[0]['what']} now, and lets go by itself when it ends")
        _write_board(path, _seen([c for c in claims if c not in gone], session))
    for claim in gone:
        claims_run.hand_on(path, claim["what"])
    return gone


def mine(path, by=None, session=None, refresh=False):
    """What a session holds, oldest first (1.364.0). With `refresh`, a session that holds something is written down as seen now, so a
    resumed one is not shown as not running until its next claim."""
    found = held_by(read_board(path), by, session)
    if refresh and session and any(agent_programs.same(c.get("session"), session) for c in found):
        with _locked(path):
            _write_board(path, _seen(read_board(path), session))
    return found


def _parser():
    p = argparse.ArgumentParser(prog="claims", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("list", help="every claim, oldest first, with its age")
    t = sub.add_parser("take", help="holds a thing for a session")
    t.add_argument("what", help='the thing, in a few words ("phobos-modkit 1.44.0")')
    t.add_argument("--by", required=True, help="the session, as other sessions address it")
    t.add_argument("--note", help="what it is for, in a few words")
    t.add_argument("--force", action="store_true", help="take over a claim a session left behind")
    r = sub.add_parser("release", help="lets a thing go")
    r.add_argument("what", nargs="?", help="the thing, as it was taken")
    r.add_argument("--by", required=True, help="the session letting go")
    r.add_argument("--all", action="store_true", help="everything the session holds")
    r.add_argument("--force", action="store_true", help="let go of a claim another session left behind")
    m = sub.add_parser("mine", help="what this session still holds, and where its unfinished work here would clash with another's")
    m.add_argument("--by", help="the session's name, where its agent program gives no ID of its own")
    m.add_argument("--session-start", action="store_true",
                   help="for a hook at a session's start: says nothing when it holds nothing, and writes down that the session runs again")
    m.add_argument("--how", action="store_true",
                   help="says how sessions work together too, for one whose own instructions do not (the plugin's start asks for it)")
    f = sub.add_parser("files", help="whose each changed file of a shared checkout is, and which of its worktrees are behind")
    f.add_argument("--root", default=".", help="the checkout, or any folder in it (default: the current folder)")
    w = sub.add_parser("run", help="waits in line for a thing, runs a command in its turn, and lets go however it ends")
    w.add_argument("what", help='the thing only one may use at a time ("PC heavy run")')
    w.add_argument("command", nargs="*", help="after --: the command and its arguments; its exit code is this one's too")
    w.add_argument("--by", required=True, help="the session, as other sessions address it")
    w.add_argument("--after", action="append", metavar="X",
                   help='what must come first: a version once main holds it ("phobos-modkit 1.365.0"), or a session once its run passed (repeatable)')
    w.add_argument("--let-pass", action="append", metavar="X",
                   help="let this one go first while it can, and wait no longer once it fails, leaves or is not running (repeatable)")
    w.add_argument("--lands", action="append", metavar="VERSION",
                   help='the version this run brings ("D\'thorga Framework 0.1018.0"), so a lower number goes first (repeatable)')
    w.add_argument("--more", action="store_true", help="another run of this session is coming, so one waiting for it waits on")
    w.add_argument("--note", help="what it is for, in a few words")
    w.add_argument("--limit", type=float, metavar="MINUTES", help="end the command after so long (exit code 124); without it nothing does")
    w.add_argument("--go-anyway", action="store_true",
                   help="leave out the waits its last run's failed check stated, where the fault was put right another way")
    d = sub.add_parser("needs", help="for a check inside a run: states whose work its fault needs, so the run waits for that by itself")
    d.add_argument("what", help='in the words of a claim: a version ("phobos-modkit 1.372.0") or a claimed file')
    d.add_argument("--why", default="", help="why the check needs it, in a few words")
    n = sub.add_parser("next", help="the person's own press: puts one waiting session next, or takes its mark off again")
    n.add_argument("who", help="the waiting session's name, or its place's ID as --json lists it")
    n.add_argument("--what", default="PC heavy run", help='the line it waits in (default: "PC heavy run")')
    for parser in (s, t, r, m, f, d, n):
        parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def _age(hours):
    if hours is None:
        return "?"
    return f"{round(hours * 60)} min" if hours < 1 else f"{hours:g} h"


def _mended_line(mended):
    aside = f"The damaged file is set aside: {mended['setAside']}. " if mended["setAside"] else ""
    return (f"**The claims board {mended['why']}, so its last good copy was put back**: {mended['claims']} held as of {mended['asOf']}. "
            f"{aside}A change made just before the damage may be missing: check that what you hold is still listed.")


LINE_COLUMNS = ("Place", "By", "Why", "Waited", "Brings", "Note")


def _standing(path, held, environ):
    """(every line as it stands, the runs that ended, what is wrong with the line's file or None), without fetching anything."""
    from . import claims_run
    try:
        waits = [w for e in claims_run.read_line(path)["line"] for w in e.get("after") or []]
        landed = claims_run.Main.of(environ).landed(waits, fetch=False) if waits else {}
        return (*claims_run.lines(path, held, landed), None)
    except (claims_run.LineUnreadable, ClaimError) as error:
        return [], [], str(error)


def _line_sections(report, lines, damaged):
    for line in lines:
        holder, waiting = line["holder"], line["waiting"]
        now = f"{holder['by']} has it: {holder['words']}." if holder else "Nobody has it."
        table = [Table(LINE_COLUMNS, [[w["place"], w["by"], w["why"], _age(round(w["minutes"] / 60, 2)), ", ".join(w["lands"]), w["note"] or ""]
                                      for w in waiting])] if waiting else []
        report.section(f"The line for {line['what']}", now, *table)
    if damaged:
        report.lines.append(f"**The line cannot be told: {damaged}.** The next `claims run` sets the file aside, and each waiting run puts "
                            "itself back.")


def _mine(args, path, session, environ, answer, cwd=None):
    """`claims mine`: what this session holds, its places in the lines, and where its unfinished work here would clash with another's."""
    from . import claims_run, clashes
    if session is None and not args.by:
        if args.session_start:
            return EXIT_OK
        raise ClaimError("this agent program gives no session ID here, so name the session with --by")
    found = _aged(mine(path, args.by, session, refresh=args.session_start))
    try:
        own = {e["id"] for e in claims_run.read_line(path)["line"] if _of_session(e, args.by, session)}
    except claims_run.LineUnreadable:
        own = set()
    places = [{**w, "what": line["what"]} for line in _standing(path, read_board(path), environ)[0] for w in line["waiting"]
              if w["id"] in own] if own else []
    # A hook may run from any folder, the kit's own say: what the program names as the session's folder comes first.
    here = cwd or (args.session_start and (os.environ if environ is None else environ).get("CLAUDE_PROJECT_DIR")) or os.getcwd()
    clash = clashes.told(here, path, environ, session, args.by)
    if not found and not places and not clash and args.session_start and not args.how:
        return EXIT_OK
    report = Report(f"This session holds {_held(found)}" if found else "This session holds nothing")
    if places:
        report.section("Its places in line", Table(["For", "Place", "Why", "Command"],
                                                   [[w["what"], w["place"], w["why"], w["command"] or ""] for w in places]),
                       "Run the same command again to take a kept place up; claims release WHAT gives it up.")
    if found:
        report.section("Held", Table(["What", "By", "For", "Note"],
                                     [[c["what"], c["by"], _age(c["hours"]), c.get("note", "")] for c in found]))
        report.section("How", Bullets(["Let go of what is committed or no longer needed: claims release WHAT --by SESSION.",
                                       "Keep using the same name with --by, so other sessions know whom to ask."]))
    if clash:
        report.section("Would clash", Bullets(clash), "Settle it now, with a message to the session named, where one is: whoever lands second is stopped there.")
    if args.how:
        from . import agent_setup
        report.section("How sessions work together here", agent_setup.told("the person").split("\n", 2)[2].rstrip())
    answer(report, {"claims": found, "places": places, "clashes": clash})
    return EXIT_OK


WHOSE = {"one": "one session's", "nobody": "nobody's", "two": "two sessions'"}
FILES_SHOWN = 100


def _file_words(found, now):
    """Who holds a file and who last edited it, in words."""
    words = [f"{c['by']}" + ("" if c["state"] == agent_programs.RUNNING else f" (its session: {c['words']})") for c in found["claims"]]
    last = found["lastEdit"]
    if last and (not found["claims"] or found["whose"] == "two"):
        words.append(f"last edit by {last['by']}, {_ago(last['at'], now)}")
    if last and found["changedLater"]:
        words.append("changed again since by something that leaves no note")
    return "; ".join(words)


def _ago(when, now=None):
    hours = _hours(when, _now(now))
    return "?" if hours is None else f"{_age(hours)} ago"


def _files(args, path, answer):
    """`claims files`: the state of a shared checkout. It says whose a change is, never that one may be thrown away."""
    from . import checkout_state
    found = checkout_state.look(args.root, path)
    files, trees = found["files"], found["worktrees"]
    counts = {kind: sum(f["whose"] == kind for f in files) for kind in ("two", "nobody", "one")}
    told = ", ".join(f"{n} {WHOSE[kind]}" for kind, n in counts.items() if n)
    report = Report(f"{found['repository']}: {len(files)} changed file{'' if len(files) == 1 else 's'} ({told})" if files
                    else f"{found['repository']}: nothing changed")
    if found["boardTrouble"]:
        report.lines.append(f"**{found['boardTrouble']}**")
    order = ("two", "nobody", "one")
    rows = [[f["path"], f["change"], WHOSE[f["whose"]], _file_words(f, None)]
            for f in sorted(files, key=lambda f: (order.index(f["whose"]), f["path"]))]
    if rows:
        more = [f"And {len(rows) - FILES_SHOWN} more: --json lists every one."] if len(rows) > FILES_SHOWN else []
        report.section("Changed files", Table(["File", "Change", "Whose", "Who"], rows[:FILES_SHOWN]), *more)
    main_name, here = found["main"] or "its main branch", trees[0]
    if here["behind"] or here["ahead"]:
        report.lines.append(f"This checkout is {_far(here)} {main_name}, as last fetched.")
    others = [t for t in trees[1:] if t["behind"] or t["ahead"] or t["unfinished"]]
    if others:
        report.section("Its worktrees", Table(["Worktree", f"Against {main_name}", "Unfinished files", "Last edit"],
                                              [[t["folder"], _far(t), "cannot tell" if t["unfinished"] is None else t["unfinished"],
                                                f"{t['lastEdit']['by']}, {_ago(t['lastEdit']['at'])}" if t["lastEdit"] else ""] for t in others]))
    if found["leftBehind"]:
        report.section("Turns left behind", Bullets([f"{t['what']}, by {t['by']}: its run was left behind, and the next in line takes it"
                                                     for t in found["leftBehind"]]))
    report.section("What this cannot see", Bullets([
        "An edit made by a script or a shell command leaves no note, so \"nobody's\" is a question to ask, not an answer.",
        "It says whose a change is. Whether it may go is for its session, or the owner, to say."]))
    answer(report, found)
    return EXIT_OK


def _far(tree):
    parts = [f"{tree[side]} {side}" for side in ("behind", "ahead") if tree[side]]
    return " and ".join(parts) or ("level" if tree["behind"] is not None else "cannot tell")


def main(argv=None, out=None, environ=None, cwd=None):
    out = out or sys.stdout
    given = list(sys.argv[1:] if argv is None else argv)
    command = None
    if given[:1] == ["run"] and "--" in given:                  # argparse would read the command's own options as ours
        given, command = given[:given.index("--")], given[given.index("--") + 1:]
    try:
        args = _parser().parse_args(given)
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    from . import claims_run
    if args.report == "run":
        args.command = args.command if command is None else [*args.command, *command]
        return claims_run.main(args, board_file(environ), agent_programs.current(environ), environ, cwd)
    redact = keep if args.no_redact else home_redactor()
    path = board_file(environ)
    session = agent_programs.current(environ)
    mended = None

    def answer(report, data):
        if mended:
            report.lines.insert(0, _mended_line(mended))
            data["mended"] = mended
        said = envelope_text("claims", report, redact, data) if args.json else render_markdown(report, redact)
        if getattr(args, "session_start", False) and not args.json:
            from . import agent_setup
            said = agent_setup.with_begins(said)
        out.write(said + "\n")

    try:
        if args.report in ("take", "release"):
            mended = mend(path)
            if args.what and claims_run.inside(args.what, read_board(path), environ):
                answer(Report(f"{args.what} is this command's already: the claims run around it has it, and lets it go"), {"ok": True, "inRun": True})
                return EXIT_OK
        if args.report == "take":
            claim = take(path, in_repository(args.what, cwd), args.by, args.note, force=args.force, known=known_names(environ),
                         session=session, environ=environ)
            answer(Report(f"Claimed: {claim['what']}, by {claim['by']}"), {"ok": True, "claim": claim})
            return EXIT_OK
        if args.report == "release":
            if not args.all and not args.what:
                raise ClaimError("name the thing to let go, or --all")
            named = in_repository(args.what, cwd) if args.what else args.what
            places = claims_run.leave(path, args.by, session, None if args.all else named)
            try:
                gone = release(path, named, args.by, args.force, args.all, session)
            except ClaimError:
                # A claim taken before 1.281.0 with a bare path is let go by its own words.
                if places:
                    gone = []
                elif args.all or same_thing(named) == same_thing(args.what) or any(
                        same_thing(c["what"]) == same_thing(named) for c in read_board(path)):
                    raise
                else:
                    gone = release(path, args.what, args.by, args.force, args.all, session)
            report = Report(f"Released: {len(gone)}")
            if gone:
                report.section("Let go", Bullets([c["what"] for c in gone]))
            if places:
                report.section("Places in line given up", Bullets([e["what"] for e in places]))
            still = [c for c in held_by(read_board(path), args.by, session) if claims_run.going(c)] if args.all else []
            if still:
                report.section("Kept, as a run has it now and lets go by itself", Bullets([c["what"] for c in still]))
            answer(report, {"ok": True, "released": gone, "places": [e["what"] for e in places]})
            return EXIT_OK
        if args.report == "next":
            entry, marked = claims_run.put_next(path, args.who, args.what, claims_run.Main.of(environ))
            answer(Report(f"{entry['by']} goes next" if marked else f"{entry['by']} waits its usual turn again"),
                   {"ok": True, "id": entry["id"], "by": entry["by"], "marked": marked})
            return EXIT_OK
        if args.report == "needs":
            heard = claims_run.needs(args.what, args.why, environ)
            answer(Report(f"The run around this knows it needs {args.what}" if heard else "No claims run is around this, so nothing was noted"),
                   {"ok": True, "heard": heard})
            return EXIT_OK
        if args.report == "files":
            return _files(args, path, answer)
        if args.report == "mine":
            return _mine(args, path, session, environ, answer, cwd)
    except ClaimError as refused:
        answer(Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    held, trouble = board_or_copy(path)
    now = _now()
    found = [{**c, "state": state_of(c, held)} for c in _aged(held, now)]
    data = {"board": str(path), "oldHours": OLD_HOURS, "claims": found}
    if trouble:
        data["unreadable"] = {"why": trouble.why, "damaged": trouble.damaged, "asOf": trouble.copied}
        if trouble.copy is None:
            answer(Report(f"Claims: unknown, {trouble}"), {**data, "ok": False, "refusal": str(trouble)})
            return EXIT_REFUSED
        report = Report(f"Claims: the board {trouble.why}; {len(found)} held in its last good copy")
        report.lines.append(f"**These are from the copy, as of {trouble.copied}**, not the board ({path}): {trouble.way_back()}.")
    else:
        report = Report(f"Claims: {len(found)} held" if found else "Claims: nothing held")
    if found:
        report.section("Held", Table(["What", "By", "For", "Its session", "Note"],
                                     [[c["what"], c["by"], _age(c["hours"]) + (" (old)" if c["old"] else ""),
                                       state_words(c["state"], c.get("session"), now)
                                       + (f", on {this_pc.other_name(c.get('pc'))}" if this_pc.elsewhere(c.get("pc")) else ""), c.get("note", "")]
                                      for c in found]))
    lines, runs, damaged = _standing(path, held, environ)
    data.update(lines=lines, runs=runs, **({"lineUnreadable": damaged} if damaged else {}))
    _line_sections(report, lines, damaged)
    report.section("How", Bullets(["Before using a shared version number, test row or file: claims take WHAT --by SESSION.",
                                   "When it is committed: claims release WHAT --by SESSION.",
                                   "For a heavy run (a gate, a build, a test): claims run \"PC heavy run\" --by SESSION -- COMMAND."]))
    answer(report, data)
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"list": {"question": "Which agent session is working on what?"},
                        "next": {"effect": OWNER_PRESS, "note": "marks one waiting session to go next, or takes its mark off again"},
                        "mine": {"effect": WRITES, "when": "--session-start",
                                 "note": "writes down on this session's claims that it runs again, in this process"},
                        "take": {"effect": WRITES, "note": "adds or refreshes one claim on the board, putting a damaged board's last good copy back first"},
                        "needs": {"effect": WRITES, "note": "one line in the file the run around it reads when it fails; nothing without one"},
                        "run": {"effect": RUNS, "note": "runs the command given, in its turn; puts one claim on the board and takes it off again"},
                        "release": {"effect": WRITES, "note": "removes a session's claims from the board, putting a damaged board's last good copy back first"}}}
