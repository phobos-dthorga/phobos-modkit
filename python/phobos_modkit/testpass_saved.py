"""What a game's saves have shown a test list, remembered once a save has been replaced (1.355.0).

Test-pass reads the newest few saves, and until now only what those saves held at that moment counted. When a newer save replaced an old
one, `apply` took sentences back though nothing had failed: on 29 Dec 2026 row 539 of phobos-rimworld's list, and row 30's acceptance.
The owner's choice by card that day, of three: "Remember them".

**What is remembered** is every note a save gave, good and bad alike, beside the owner's verdicts in D'thorga Companion's own folder and
not in the kit's cache: a cache may be emptied, and nothing can read these again. That folder is copied every few hours (`records`), so
there is one small SQLite file a month: a month that is over never changes, and is copied once. A note is known by what it says: an event by its thing, key, case and tick, so the same event in twenty saves is one note, from the oldest save read; a
save check's figure or finding by the save it was read from as well, since each save's is a reading of its own. Forgetting the bad notes
would have made a fault fade as saves are replaced while the good ones stayed, so a fault stands until a newer version answers it.

**A note counts only while what made it is written as it was**: the list's entry in the evidence map, or the check. A check that is
mended asks again of the saves that are there, and what it said before is left out, as a mended map leaves out notes that no longer fit.

**A sentence from before anything was remembered is not taken back for want of a note** (testpass.Evidence.keeps): what stood for it may
have been in a save nobody can read now. `began` says since when each list and check has been remembered.

**A list in a save is short**: the oldest events are trimmed from it. When a save's list holds nothing remembered of the same thing, events
may have been missed between the two, so its first is the start of a new `run`, which an order rule does not judge (testpass.check_order).

Game-free: a game's adapter reads the saves (games/rimworld/saved_notes.py) and gives `Answers`.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
import hashlib
import json
from pathlib import Path
import re
import sqlite3

from . import __version__, cache as derived
from .paths import companion_data, resolve
from .remembered import BUSY_TIMEOUT_S, digest

FOLDER = ("companionSavedNotesPath", "PHOBOS_SAVED_NOTES")
FORMAT = "1"
# What a check says to people, and which row it is about where its notes carry a key: changing these changes nothing it finds.
_WORDS = ("title", "why", "says")
_FIELD = re.compile(r"\{\w+\}")


class RememberedError(RuntimeError):
    """What earlier saves showed could not be read or kept; the message says why."""


@dataclass
class Answer:
    """What one save gave: the items of its lists (`found`), each naming its `list`, its save checks' notes (`figures`), each naming its
    `check`, and whether it held a version ledger."""
    save: str
    found: list
    figures: list
    ledger: bool = False


@dataclass
class Answers:
    """What the saves gave, oldest first, from one folder of saves, and what could not be read, in words."""
    folder: str = ""
    saves: list = field(default_factory=list)
    missing: list = field(default_factory=list)


@dataclass(frozen=True)
class Maker:
    """A saved list, or a save check, as the repository writes it now: the notes it makes count only while its `digest` is the same.
    `keys` are wildcards its notes' keys fit."""
    name: str
    digest: str
    keys: tuple = ()


@dataclass
class Together:
    """Every note the saves have given, oldest first; `read` is one row a save read now: (name, notes it gave first, whether it held a
    ledger), and `events` how many events they hold between them. `earlier` counts the notes no save read now holds, `since` is the oldest
    of them, and `began` says from when each key's notes are remembered: {wildcard: time}."""
    notes: list = field(default_factory=list)
    read: list = field(default_factory=list)
    events: int = 0
    earlier: int = 0
    since: str = ""
    began: dict = field(default_factory=dict)


def makers(saved, checks=()):
    """The Makers of an evidence map's `saved` section and of a check file's entries, as they are written now."""
    ledger = saved.get("ledger", "")
    found = []
    for source in saved.get("sources", ()):
        keys = [source["key"]] if source.get("key") else list((source.get("keys") or {}).values())
        found.append(Maker(f"list:{source['name']}", digest({k: v for k, v in source.items() if k != "name"}, ledger),
                           tuple(_FIELD.sub("*", key) for key in keys)))
    for check in checks:
        note = check.get("note") or {}
        words = _WORDS + (("row",) if note else ())
        found.append(Maker(f"check:{check['id']}", digest({k: v for k, v in check.items() if k not in words}, ledger),
                           (_FIELD.sub("*", note["key"]),) if note.get("key") else ()))
    return found


def _maker_of(note):
    return f"check:{note['check']}" if note.get("check") else f"list:{note.get('list', '')}"


def _identity(note, made):
    """What makes two notes the same one: an event is its thing and tick, in whichever save; a figure is of one save at one time."""
    which = [note["tick"]] if note.get("tick") is not None else [note.get("save", ""), note["time"], note.get("detail", "")]
    text = json.dumps([made, note["key"], note.get("variant", ""), note.get("on", ""), note.get("row", ""), *which], ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]


def _when(note):
    return note["time"], note["tick"] if note.get("tick") is not None else -1


class Memory:
    """The notes one game's saves have given: a SQLite file for each month of them, in D'thorga Companion's folder. A folder of saves has
    files of its own, so a look at copies of saves elsewhere never counts for the player's own."""

    def __init__(self, game, folder, environ=None, settings=None):
        self.folder = resolve(*FOLDER, companion_data(environ) / "test-saved-notes", None, environ, settings)
        self.stem = f"{game}-{hashlib.sha1(str(Path(folder)).lower().encode('utf-8')).hexdigest()[:10]}"

    def path(self, month):
        """The file of a month ("2026-12")."""
        return self.folder / derived.shared_name(f"{self.stem}.{month}", FORMAT)

    def load(self, made):
        """({id: note}, {maker's name: since when it is remembered}) for the makers as they are written now."""
        wanted, notes, began = {m.digest for m in made}, {}, {}
        for path in sorted(self.folder.glob(self.path("*").name)):
            found, names = self._month(path, wanted)
            notes = {**found, **notes}                              # oldest month first, so an event found in an older save wins
            for name, since in names:
                began[name] = min(since, began.get(name, since))
        return notes, began

    @staticmethod
    def _month(path, wanted):
        """({id: note} by the makers wanted, its makers) of one file. One that cannot be read may be another run's, half made: it is looked at again once that
        run is done, and one with nothing in it was begun by a run that ended."""
        def look():
            with closing(derived.open_read_only(path)) as conn:
                conn.execute("BEGIN")
                return ({id_: json.loads(text) for id_, by, text in conn.execute("SELECT id, made, note FROM notes") if by in wanted},
                        conn.execute("SELECT name, since FROM makers").fetchall())
        try:
            return look()
        except (sqlite3.Error, ValueError):
            pass
        try:
            with derived.one_builder(path):
                return look() if path.stat().st_size else ({}, [])
        except (sqlite3.Error, OSError, ValueError, derived.CacheError) as error:
            raise RememberedError(f"What earlier saves showed could not be read ({path}: {error}). Bring that file back from a copy of "
                                  "D'thorga Companion's records, or delete it to go without that month.") from None

    def keep(self, notes, began):
        """Adds these notes, {id: (maker's digest, note)}, and makers not remembered before, {name: since}. Nothing is ever taken out."""
        months = {}
        for id_, (by, note) in notes.items():
            text = json.dumps(note, ensure_ascii=False, separators=(",", ":"))
            months.setdefault(note["time"][:7], ([], []))[0].append((id_, by, text))
        for name, since in began.items():
            months.setdefault(since[:7], ([], []))[1].append((name, since))
        for month, (rows, names) in sorted(months.items()):
            path = self.path(month)
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                with derived.one_builder(path), closing(sqlite3.connect(path, timeout=BUSY_TIMEOUT_S)) as conn, conn:
                    conn.execute("CREATE TABLE IF NOT EXISTS notes (id TEXT PRIMARY KEY, made TEXT, note TEXT) WITHOUT ROWID")
                    conn.execute("CREATE TABLE IF NOT EXISTS makers (name TEXT PRIMARY KEY, since TEXT)")
                    conn.executemany("INSERT OR REPLACE INTO notes VALUES (?, ?, ?)", rows)
                    conn.executemany("INSERT OR IGNORE INTO makers VALUES (?, ?)", names)
                    derived.write_meta(conn, {"format": FORMAT, "kit_version": __version__})
            except (sqlite3.Error, OSError, derived.CacheError) as error:
                raise RememberedError(f"What these saves showed could not be kept for later ({path}: {error}).") from None


def together(answers, made, memory=None, now=""):
    """What the saves read now and those read before come to: a Together. The newly read is kept in `memory`."""
    by_name = {m.name: m for m in made}
    known, began = memory.load(made) if memory else ({}, {})
    fresh, current, read, events = {}, set(), [], 0
    for answer in answers.saves:
        first = 0
        for name, items in _by_list(answer.found).items():
            maker = by_name.get(name[0])
            if maker is None:
                continue
            ids = [_identity(note, maker.digest) for note in items]
            held = [known[i] for i in ids if i in known]
            run = max(held, key=lambda n: n["tick"])["run"] if held else f"{name[0]}@{min(n['tick'] for n in items)}"
            for id_, note in zip(ids, items):
                first += id_ not in current
                current.add(id_)
                before = known.get(id_)
                if before is None or note["time"] < before["time"]:      # an event's time is that of the oldest save holding it
                    known[id_] = {**note, "run": before["run"] if before else run}
                    fresh[id_] = maker.digest, known[id_]
        events += first
        for note in answer.figures:
            maker = by_name.get(_maker_of(note))
            if maker is None:
                continue
            id_ = _identity(note, maker.digest)
            first += id_ not in current
            current.add(id_)
            if id_ not in known:
                known[id_] = note
                fresh[id_] = maker.digest, note
        read.append((answer.save, first, answer.ledger))
    new = {m.name: now for m in made if m.name not in began}
    if memory and (fresh or new):
        memory.keep(fresh, new)
    began = {**new, **began}
    earlier = [note for id_, note in known.items() if id_ not in current]
    return Together([note for _, note in sorted(known.items(), key=lambda pair: (_when(pair[1]), pair[0]))], read, events, len(earlier),
                    min((n["time"] for n in earlier), default=""),
                    {key: began[m.name] for m in made for key in m.keys} if memory else {})


def _by_list(found):
    """{(maker's name, thing): its items} of one save, in the save's order."""
    lists = {}
    for note in found:
        lists.setdefault((_maker_of(note), note.get("on", "")), []).append(note)
    return lists


def began_for(keys, began):
    """From when everything the saves showed of these keys is remembered, or "" when none of them comes from saves."""
    return max((since for key in keys for pattern, since in began.items() if fnmatchcase(key, pattern)), default="")
