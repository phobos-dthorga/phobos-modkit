"""What the seen-in-play notes come to, kept so that only the notes written since the last look are read (1.313.0).

phobos-rimworld's slice sp-s3.1 (row SP14 of its docs/development/companion-speed.md). The owner's log had grown to 256 MB and a
million notes, and every report read and judged all of them. A game only ever adds lines to its log, so this keeps **how far the log
was read** and **what the notes read so far came to**, and reads on from there.

What is kept is a tally, not the notes. Each row of the evidence map has one, by part and by the version that wrote the notes, so a
row whose version changes is judged again without reading the log. Beside the rows are each key's sightings, and the few notes the
order rules name. Every tally depends on **its own words in the map**: a row whose words changed is read again from the log's start,
alone, and the others stand.

When the log is not the one read before (shorter, or with another beginning, or another end to the part read), everything is read
afresh. The digests cover the first and last DIGEST_BYTES of what was read, so **an edit by hand in the middle is not noticed**; `--fresh`
reads everything whatever is kept. Kept and fresh answers come from the same code and match word for word.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import uuid
import zlib

from . import __version__, cache as derived
from . import testpass
from .remembered import BUSY_TIMEOUT_S, SAFE_NAME, digest

# How the tallies are worked out: raised whenever that changes, never with the kit's version (remembered.py, 1.279.0). It is part of
# the kept file's name, as in filepieces.py: two pins of the kit in use at once each keep their own, and neither throws out the other's.
# 2 (1.315.0): a note that shows a fault is kept apart, and a mod's own errors and session starts have tallies.
# 3 (1.354.0): a case takes a wildcard, so the same words of the map can count notes they left out before.
# 4 (1.356.0): each detail a row asks for says whether a note ever fitted it, and which would but for the name before it.
WAY = 4
FORMAT = "1"
NAMESPACE = "test-pass"
DIGEST_BYTES = 64 * 1024
CHUNK_BYTES = 8 * 1024 * 1024
LAST_NOTES = 3                  # the newest notes a bucket keeps whole, for the report to show
# Lines are picked out by a key's own bytes before they are parsed when at most this many keys are wanted. Only for keys of these
# characters, which no JSON writer escapes; any other key has every line parsed.
FEW_KEYS = 40
PLAIN_KEY = re.compile(r"[A-Za-z0-9._-]+")


# ---- What notes come to ----

@dataclass
class Bucket:
    """Notes of one part and version taken together. `days`, `saves`, `things` and `kinds` are sets, so buckets can be added."""
    count: int = 0
    first: str = ""
    last: str = ""
    days: set = field(default_factory=set)
    saves: set = field(default_factory=set)
    things: set = field(default_factory=set)
    kinds: set = field(default_factory=set)
    figures: bool = False                            # one of the notes met figures the map expects
    newest: list = field(default_factory=list)       # the last few, in the log's order: (position, Note)

    def add(self, note, position, figures):
        if not self.count or note.time < self.first:
            self.first = note.time
        if note.time > self.last:
            self.last = note.time
        self.count += 1
        self.days.add(note.time[:10])
        if note.save:
            self.saves.add(note.save)
        if note.on:
            self.things.add(note.on)
        kind = note.kind or note.detail.split(":")[0].strip()
        if kind:
            self.kinds.add(kind)
        self.figures = self.figures or figures
        self.newest.append((position, note))
        del self.newest[:-LAST_NOTES]


@dataclass
class Seen:
    """One key's notes taken together, with the newest one's words. `rank` says which is newest."""
    first: str
    count: int
    rank: tuple
    mod: str
    version: str
    detail: str

    def add(self, note, rank):
        self.first = min(self.first, note.time)
        self.count += 1
        if rank >= self.rank:
            self.rank, self.mod, self.version, self.detail = rank, note.mod, note.version, note.detail


def _see(found, note, rank):
    seen = found.get(note.key)
    if seen is None:
        found[note.key] = Seen(note.time, 1, rank, note.mod, note.version, note.detail)
    else:
        seen.add(note, rank)


@dataclass
class Group:
    """What one version of one mod showed of a row, from one source (the game, a save, a check). `parts` holds each part's buckets by
    name: "good" (the notes that count), "off" (without the figures the row expects) and "fault" (1.315.0: a figure that must hold
    did not, or the note says it failed). `keys` counts a note once however many of
    the row's parts it stands for."""
    parts: dict = field(default_factory=dict)        # part number -> {bucket name: Bucket}
    keys: dict = field(default_factory=dict)         # key -> Seen


@dataclass
class Asked:
    """Whether any note ever fitted the detail one piece of evidence asks for (1.356.0). Until one does, `near` counts the notes that
    would but for the name before their words, and `rank` and `example` are the newest one's."""
    fitted: bool = False
    near: int = 0
    rank: tuple = ()
    example: str = ""

    def take(self, item, note, word, position):
        """Whether this note, judged as `word`, changed what is kept here."""
        if self.fitted or not word and not item.nearly(note):
            return False
        if word:
            self.fitted, self.near, self.rank, self.example = True, 0, (), ""
            return True
        self.near += 1
        if (note.time, position) >= self.rank:
            self.rank, self.example = (note.time, position), note.detail
        return True


class RowTally:
    """One row's notes. `parts` are testpass.Part."""

    def __init__(self, parts):
        self.parts = parts
        self.groups = {}                             # (mod, version, source) -> Group, in the order first seen
        self.asked = {}                              # (part number, place in it) -> Asked, for evidence that asks for a detail
        self.by_key = {}                             # key -> {part number: [(Item, its Asked or None)]}
        for number, part in enumerate(parts):
            for place, item in enumerate(part.items):
                asked = None if item.detail is None else self.asked.setdefault((number, place), Asked())
                self.by_key.setdefault(item.key, {}).setdefault(number, []).append((item, asked))
        self.wanted = set(self.by_key)

    def nameless(self):
        """(Part, Item, Asked) of each piece no note can fit, since it leaves out the name every note opens with."""
        return [(self.parts[number], self.parts[number].items[place], asked) for (number, place), asked in self.asked.items() if asked.near]

    def add(self, note, position):
        group, counted, changed = None, None, False
        for number, items in self.by_key[note.key].items():
            said = []
            for item, asked in items:
                word = item.judge(note)
                if word:
                    said.append((item, word))
                if asked is not None and asked.take(item, note, word, position):
                    changed = True
            if not said:
                continue
            words = {word for _, word in said}
            name = "fault" if "fault" in words else "good" if "good" in words else "off"
            if group is None:
                group = self.groups.setdefault((note.mod, note.version, note.source), Group())
            buckets = group.parts.setdefault(number, {})
            buckets.setdefault(name, Bucket()).add(note, position, any(item.expect or item.must for item, word in said if word == "good"))
            if name == "good" and counted is None:
                counted = number
        if counted is not None:
            _see(group.keys, note, (note.time, counted, position))
        return changed or group is not None

    def pack(self, things):
        return [self._pack_groups(things), [[*at, a.fitted, a.near, list(a.rank), a.example] for at, a in self.asked.items()]]

    def _pack_groups(self, things):
        return [[*key, [[number, name, [b.count, b.first, b.last, sorted(b.days), sorted(b.saves), things.pack(b.things),
                                        sorted(b.kinds), b.figures, [[at, _pack_note(n)] for at, n in b.newest]]]
                        for number, buckets in group.parts.items() for name, b in buckets.items()],
                 [[k, _pack_seen(s)] for k, s in group.keys.items()]] for key, group in self.groups.items()]

    def unpack(self, value, things):
        groups, asked = value
        for number, place, fitted, near, rank, example in asked:
            self.asked[(number, place)].__dict__.update(fitted=fitted, near=near, rank=tuple(rank), example=example)
        for mod, version, source, buckets, keys in groups:
            group = self.groups[(mod, version, source)] = Group()
            for number, name, (count, first, last, days, saves, on, kinds, figures, newest) in buckets:
                group.parts.setdefault(number, {})[name] = Bucket(
                    count, first, last, set(days), set(saves), things.unpack(on), set(kinds), figures,
                    [(at, _unpack_note(n)) for at, n in newest])
            group.keys = {k: _unpack_seen(s) for k, s in keys}


class KeyTally:
    """Every key's notes taken together, whatever the map says of them."""
    wanted = None

    def __init__(self):
        self.keys = {}

    def add(self, note, position):
        _see(self.keys, note, (note.time, position))
        return True

    def pack(self, things):
        return [[k, _pack_seen(s)] for k, s in self.keys.items()]

    def unpack(self, value, things):
        self.keys = {k: _unpack_seen(s) for k, s in value}


class OrderTally:
    """The notes one order rule names, kept whole: their order on each thing is what the rule judges."""

    def __init__(self, rule):
        self.rule = rule
        self.notes = []
        self.wanted = {rule.first.key, rule.then.key}

    def add(self, note, position):
        if not (self.rule.first.matches(note) or self.rule.then.matches(note)):
            return False
        self.notes.append(note)
        return True

    def pack(self, things):
        return [_pack_note(n) for n in self.notes]

    def unpack(self, value, things):
        self.notes = [_unpack_note(n) for n in value]


class WatchTally:
    """A mod's own errors, or its sessions' starts (1.315.0): a Bucket for each mod, version and method (none for a start)."""

    def __init__(self, key):
        self.key = key
        self.groups = {}                             # (mod, version, method) -> Bucket
        self.wanted = {key}

    def add(self, note, position):
        self.groups.setdefault((note.mod, note.version, note.on), Bucket()).add(note, position, False)
        return True

    def pack(self, things):
        return [[*key, [b.count, b.first, b.last, sorted(b.days), [[at, _pack_note(n)] for at, n in b.newest]]]
                for key, b in self.groups.items()]

    def unpack(self, value, things):
        for mod, version, on, (count, first, last, days, newest) in value:
            self.groups[(mod, version, on)] = Bucket(count, first, last, set(days),
                                                     newest=[(at, _unpack_note(n)) for at, n in newest])


def _pack_seen(seen):
    return [seen.first, seen.count, list(seen.rank), seen.mod, seen.version, seen.detail]


def _unpack_seen(value):
    first, count, rank, mod, version, detail = value
    return Seen(first, count, tuple(rank), mod, version, detail)


def _pack_note(n):
    return [n.key, n.time, n.mod, n.version, n.detail, n.on, n.kind, n.variant, n.values, n.tick, n.source, n.save, n.failed,
            list(n.through)]


def _unpack_note(value):
    return testpass.Note(*value[:-1], tuple(value[-1]))


class Things:
    """The names of things, each written once and pointed at by number: the same few thousand stand in hundreds of tallies."""

    def __init__(self, names=()):
        self.names = list(names)
        self.numbers = {name: n for n, name in enumerate(self.names)}

    def pack(self, found):
        numbers = []
        for name in found:
            if name not in self.numbers:
                self.numbers[name] = len(self.names)
                self.names.append(name)
            numbers.append(self.numbers[name])
        numbers.sort()
        return [n - before for before, n in zip([0] + numbers, numbers)]

    def unpack(self, steps):
        found, at = set(), 0
        for step in steps:
            at += step
            found.add(self.names[at])
        return found


# ---- Reading the log ----

def _whole_lines(fh, start, end):
    """(position, bytes) of the log from start to end, in pieces that each end with a whole line. end must follow a line's end."""
    fh.seek(start)
    at, rest = start, b""
    while at + len(rest) < end:
        piece = fh.read(min(CHUNK_BYTES, end - at - len(rest)))
        if not piece:
            break
        block = rest + piece
        cut = block.rfind(b"\n") + 1
        if cut:
            yield at, block[:cut]
        at, rest = at + cut, block[cut:]
    if rest:
        yield at, rest


def _lines_of(block, at, keys):
    """(position, line) of a block's lines; with `keys`, only of lines where one of them stands as a whole string."""
    if keys is None:
        for line in block.split(b"\n"):
            yield at, line
            at += len(line) + 1
        return
    starts = set()
    for key in keys:
        text = b'"' + key.encode("ascii") + b'"'
        found = block.find(text)
        while found >= 0:
            starts.add(block.rfind(b"\n", 0, found) + 1)
            found = block.find(text, found + len(text))
    for start in sorted(starts):
        end = block.find(b"\n", start)
        yield at + start, block[start:] if end < 0 else block[start:end]


def _filter(tallies):
    """The keys worth looking for, or None to parse every line."""
    if any(t.wanted is None for t in tallies):
        return None
    keys = {key for t in tallies for key in t.wanted}
    return keys if len(keys) <= FEW_KEYS and all(PLAIN_KEY.fullmatch(k) for k in keys) else None


def _parse(line):
    """(note, whether the line could be read); (None, True) for an empty line."""
    if not line.strip():
        return None, True
    try:
        value = json.loads(line.decode("utf-8"))
    except ValueError:                               # UnicodeDecodeError is one: a line half written
        return None, False
    note = testpass.note_from(value) if isinstance(value, dict) else None
    return note, note is not None


class _Router:
    """Hands each note to the tallies that want its key, and says which changed."""

    def __init__(self, tallies):                     # {name: tally}
        self.every = [(name, t) for name, t in tallies.items() if t.wanted is None]
        self.by_key = {}
        for name, tally in tallies.items():
            for key in tally.wanted or ():
                self.by_key.setdefault(key, []).append((name, tally))
        self.touched = set()

    def give(self, note, position):
        for name, tally in self.every:
            if tally.add(note, position):
                self.touched.add(name)
        for name, tally in self.by_key.get(note.key, ()):
            if tally.add(note, position):
                self.touched.add(name)


def _read(fh, start, end, router, keys=None):
    """Gives the router every note from start to end; how many lines could not be read."""
    bad = 0
    for at, block in _whole_lines(fh, start, end):
        for position, line in _lines_of(block, at, keys):
            if position == 0 and line.startswith(b"\xef\xbb\xbf"):
                line = line[3:]
            note, read = _parse(line)
            if note is not None:
                router.give(note, position)
            elif not read:
                bad += 1
    return bad


def _last_line_end(fh, size):
    """Just past the log's last line end: what follows is a line still being written."""
    end = size
    while end > 0:
        start = max(0, end - DIGEST_BYTES)
        fh.seek(start)
        found = fh.read(end - start).rfind(b"\n")
        if found >= 0:
            return start + found + 1
        end = start
    return 0


def _ends(fh, upto):
    """A digest of the first and last part of what was read of the log, up to a position."""
    fh.seek(0)
    head = fh.read(min(DIGEST_BYTES, upto))
    fh.seek(max(0, upto - DIGEST_BYTES))
    return hashlib.sha256(head + b"\0" + fh.read(min(DIGEST_BYTES, upto))).hexdigest()


# ---- Keeping ----

class Kept:
    """The tallies kept for one repository's map and one log, in one SQLite file in the kit's cache. It never raises for the
    cache's own sake: a cache that cannot be read or written is only slower."""

    def __init__(self, root, log, environ=None, settings=None):
        root = Path(root).resolve()
        tag = hashlib.sha1(f"{root}\n{Path(log).resolve()}".lower().encode("utf-8")).hexdigest()[:10]
        self.path = derived.folder(NAMESPACE, None, environ, settings) / f"tally-{SAFE_NAME.sub('-', root.name)}-{tag}.v{WAY}.sqlite"
        self.expected = {"format": FORMAT, "way": str(WAY)}
        self.stamp = ""                              # the writing this run's reading stands on; None: what is there is broken

    def load(self):
        """(state, {name: (words, value)}); ({}, {}) when nothing usable is kept."""
        self.stamp = ""
        try:
            if not derived.is_current(self.path, self.expected):
                return {}, {}
            with closing(derived.open_read_only(self.path)) as conn:
                conn.execute("BEGIN")                # one moment's view, whatever another run writes meanwhile
                state = json.loads(conn.execute("SELECT value FROM meta WHERE key = 'state'").fetchone()[0])
                rows = {name: (words, json.loads(zlib.decompress(value)))
                        for name, words, value in conn.execute("SELECT name, words, value FROM tallies")}
            self.stamp = state["stamp"]
            return state, rows
        except (sqlite3.Error, OSError, ValueError, KeyError, TypeError, zlib.error):
            self.stamp = None
            return {}, {}

    def save(self, state, changed, names):
        """Writes the changed tallies and drops those not among names. Left alone when another run has written since the load:
        its tallies belong to another reading of the log, and the two must not be mixed."""
        try:
            with derived.one_builder(self.path):
                if self.stamp is None or not derived.is_current(self.path, self.expected):
                    if self.stamp:
                        return
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    derived.remove(self.path)
                    self.stamp = ""
                with closing(sqlite3.connect(self.path, timeout=BUSY_TIMEOUT_S)) as conn, conn:
                    conn.execute("CREATE TABLE IF NOT EXISTS tallies (name TEXT PRIMARY KEY, words TEXT, value BLOB)")
                    conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
                    conn.execute("BEGIN IMMEDIATE")
                    found = conn.execute("SELECT value FROM meta WHERE key = 'state'").fetchone()
                    if (json.loads(found[0])["stamp"] if found else "") != self.stamp:
                        return
                    conn.executemany("INSERT OR REPLACE INTO tallies VALUES (?, ?, ?)",
                                     [(name, words, zlib.compress(json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                                                                  .encode("utf-8"))) for name, words, value in changed])
                    gone = [(name,) for (name,) in conn.execute("SELECT name FROM tallies") if name not in names]
                    conn.executemany("DELETE FROM tallies WHERE name = ?", gone)
                    self.stamp = uuid.uuid4().hex
                    derived.write_meta(conn, {**self.expected, "kit_version": __version__,
                                              "state": json.dumps({**state, "stamp": self.stamp})})
        except (sqlite3.Error, OSError, ValueError, KeyError, TypeError, derived.CacheError):
            pass


# ---- The whole of it ----

@dataclass
class Tallied:
    """What every note read comes to: `rows` (row id -> RowTally), `keys` (key -> Seen), `orders` (one OrderTally a rule, in the
    rules' order), how many notes were read and how many lines could not be; `watch` (name -> WatchTally) a mod's own errors and
    session starts, for the names the map gives a key."""
    rows: dict
    keys: dict
    orders: list
    notes: int
    unreadable: int
    watch: dict = field(default_factory=dict)


KEYS = "keys"
THINGS = "things"


def _item_words(item):
    return [item.key, item.variant, item.detail, [[c.name, c.text] for c in item.expect], [[c.name, c.text] for c in item.must]]


def tally(paths, mapping, rules, extra=(), kept=None, watch=None):
    """The notes of every path, then the extra notes' objects, taken together. `mapping` is row id -> [testpass.Part], `rules` the
    order rules. `kept`, a Kept for the first path, lets that log be read from where the last run stopped. `watch` names the keys of
    a mod's own errors and session starts."""
    tallies, words = {KEYS: KeyTally()}, {KEYS: ""}
    for row, parts in mapping.items():
        tallies[f"row:{row}"] = RowTally(parts)
        words[f"row:{row}"] = digest([[p.name, [_item_words(i) for i in p.items]] for p in parts])
    for name, key in (watch or {}).items():
        tallies[f"watch:{name}"], words[f"watch:{name}"] = WatchTally(key), key
    order_names = []
    for rule in rules:
        # Not its name, row or "since", which are judged afresh: rules on the same notes share one tally.
        name = "order:" + digest(_item_words(rule.first), _item_words(rule.then))
        order_names.append(name)
        if name not in tallies:
            tallies[name], words[name] = OrderTally(rule), ""
    unreadable, position = 0, 0
    everything = _Router(tallies)
    for number, path in enumerate(paths):
        # Later files' notes come after this one's, wherever they stand in their own file.
        bad, size = _read_log(path, tallies, words, kept if number == 0 else None, position, everything)
        unreadable += bad
        position += size + 1
    for line in extra:
        note = testpass.note_from(line)
        if note is None:
            unreadable += 1
        else:
            everything.give(note, position)
        position += 1
    rows = {row: tallies[f"row:{row}"] for row in mapping}
    keys = tallies[KEYS].keys
    return Tallied(rows, keys, [tallies[n] for n in order_names], sum(s.count for s in keys.values()), unreadable,
                   {name: tallies[f"watch:{name}"] for name in watch or {}})


class _Shifted:
    """A router whose positions start after the files read before."""

    def __init__(self, router, by):
        self.router, self.by = router, by

    def give(self, note, position):
        self.router.give(note, position + self.by)


def _read_log(path, tallies, words, kept, base, everything):
    """Reads one log into the tallies, from what is kept of it when it can. (lines that could not be read, the log's size)."""
    try:
        fh = open(path, "rb")
    except FileNotFoundError:
        return 0, 0
    with fh:
        size = fh.seek(0, 2)
        whole = _last_line_end(fh, size)
        if kept is None:
            return _read(fh, 0, size, _Shifted(everything, base)), size
        state, stored = kept.load()
        try:
            stands = bool(state) and 0 < state["read"] <= whole and _ends(fh, state["read"]) == state["ends"]
            if stands:
                things = Things(stored.pop(THINGS)[1])
                current = {n for n, t in tallies.items() if n in stored and stored[n][0] == words[n]}
                stands = KEYS in current             # the count of notes and lines not read goes with it
                for name in current if stands else ():
                    tallies[name].unpack(stored[name][1], things)
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            stands = False
        if not stands:
            for name, fresh in ((n, _empty(t)) for n, t in tallies.items()):
                tallies[name].__dict__.update(fresh.__dict__)
            things, current, state = Things(), set(), {"read": 0, "unreadable": 0}
        changed = set(tallies) - current
        bad = state["unreadable"]
        if state["read"] and changed:
            behind = {n: tallies[n] for n in changed}
            _read(fh, 0, state["read"], _Router(behind), _filter(behind.values()))
        if whole > state["read"]:
            everything.touched.clear()
            bad += _read(fh, state["read"], whole, everything)
            changed |= everything.touched
        if whole and (changed or whole > state["read"] or set(stored) - set(tallies)):
            known = len(things.names)
            packed = [(name, words[name], tallies[name].pack(things)) for name in sorted(changed)]
            if len(things.names) > known or not stands:
                packed.append((THINGS, "", things.names))
            kept.save({"read": whole, "ends": _ends(fh, whole), "unreadable": bad}, packed, {*tallies, THINGS})
        # A line still being written counts in this answer and is never kept.
        return bad + _read(fh, whole, size, everything), size


def _empty(tally):
    if isinstance(tally, RowTally):
        return RowTally(tally.parts)
    if isinstance(tally, WatchTally):
        return WatchTally(tally.key)
    return OrderTally(tally.rule) if isinstance(tally, OrderTally) else KeyTally()
