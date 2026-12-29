"""A repository's in-game test list, what the game has seen working, and the owner's verdicts, brought together.

Three inputs, each written by someone else:

- **The test list**: a Markdown file of tables whose first column is "#" and last column says what passes. The repository's
  `config/test-evidence.json` names it (`doc`), maps each row to the notes that stand as evidence for it (`rows`, with
  `prefixes` for keys built at run time), and may name the game whose adapter knows where the notes are (`game`).
- **Seen-in-play notes**: JSON lines a mod writes when a feature is first seen working in a session (`key`, `time`, `mod`,
  `version`, `detail`). A note says the code ran without an error, never that the result looked right.
- **Verdicts**: JSON lines the owner's clicks write (D'thorga Companion's Tests page): `row`, `verdict` (`passed`, `partial`,
  `failed` or `cleared`), `time`, an optional `note`, and an optional `via` (`companion`, the default, or `conversation`). Only a
  verdict passes or fails a row. A verdict the owner gives an agent in conversation comes in on the command line instead
  (`apply --verdict ROW:WORD:NOTE`), and is written the same way, saying so.

`apply` writes each new verdict into its row's last cell, and "seen working, awaiting the owner's word" for a row the notes flag
that has no verdict. It writes nothing else, and only inside the test list. Game-free: a game enters through the repository's file.

Since 1.19.0 (phobos-rimworld's seen-in-play checks, 18 Nov 2026) a note may also say what it was seen on (`on`), what kind of thing
that is (`kind`), which case of the feature (`variant`) and its figures (`values`), and the evidence map may narrow and judge a row's
evidence: parts (`{"parts": {name: [...]}}`), a case or a wildcard on the detail, expected figures (`expect`), rules on the order of
notes on one thing (`order`), keys shared by rows on purpose (`shared`), keys that need no row (`unrowed`) and how each mod is
written in the rows (`versionNames`, so a sighting older than its row is known). The owner's decisions on notes no row names come
from D'thorga Companion (`make-row` or `no-row`, per key). None of it passes a row: it only says a sighting is weaker than it looked.

Since 1.293.0 (phobos-rimworld's card rv-judging-pace, the owner's "Both", 20 Dec 2026) a row seen working is also judged for how
steadily it was seen: a row whose notes that count reach the map's `seenOften` bar (so many notes, on so many days, in so many saves
or on so many things) is **seen often**, a step between seen working and a verdict. It still passes nothing.

Since 1.315.0 (phobos-rimworld's docs/development/accepting-tests.md, slice ta-s2) a row can be **accepted** without the owner's word,
by proof or as seen often, and a later fault takes it back: testpass_accept.py. Accepted is never passed. For it the map gains
`must` (figures that hold every time), claims, and the keys of a mod's own errors and session starts (`watch`).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from fnmatch import fnmatchcase
import json
from pathlib import Path
import re

CONFIG = Path("config") / "test-evidence.json"
TAKEN_BACK = "taken-back"        # the owner's word that a row may not be accepted without them (1.315.0): never a verdict on the row
VERDICTS = ("passed", "partial", "failed", "cleared", TAKEN_BACK)
# The owner's word on a note no row names (D'thorga Companion, 1.19.0).
DECISIONS = ("make-row", "no-row", "cleared")
# Where a verdict was given, and how the test list says so.
VIA = {"companion": "through D'thorga Companion", "conversation": "in conversation"}
_WORDS = {"passed": "Passed", "partial": "Passed in part", "failed": "Failed", TAKEN_BACK: "Taken back"}
SEEN_TEXT = "Seen working by the game"
_SEEN_MARK = re.compile(r"\s*\*\*Seen working by the game[^*]*awaiting the owner's word\.\*\*")
_PARTS_MARK = re.compile(r"Seen working by the game[^*]*?: (\d+) of \d+ parts")
# A part of a row passed is written in lower case ("Diagnose passed: the owner, 11 Nov 2026"), a whole row with a capital.
_STATUS = [("partial", re.compile(r"Passed in part")), ("partial", re.compile(r"\bpassed[:,] the owner")),
           ("passed", re.compile(r"\bPassed\b")),
           ("failed", re.compile(r"\*\*Failed\b")), ("closed", re.compile(r"\*\*Closed[:,]")), ("seen", re.compile(re.escape(SEEN_TEXT)))]
# What makes a cell's bold text a verdict, or a sentence of this tool's (`without_status`).
_STATUS_WORDS = re.compile(r"the owner|" + re.escape(SEEN_TEXT) + r"|^Accepted(?: by proof|, seen often)|^Closed[:,]")
_HEADING = re.compile(r"^(#{2,6})\s+(.*\S)\s*$")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
# The mod and version a sentence of this tool's names, and the day it says the row was last seen.
_MADE = re.compile(r"\(([^()]*?) v?(\d+(?:\.\d+)*)\)")
_DAY = re.compile(r"\b(\d{1,2}) ([A-Z][a-z]{2}) (\d{4})\b")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_CHECK = re.compile(r"^\s*(>=|<=|>|<|=)\s*(-?\d+(?:\.\d+)?)\s*$")
_RANGE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*\.\.\s*(-?\d+(?:\.\d+)?)\s*$")
_ITEM_FIELDS = {"key", "variant", "detail", "expect", "must"}
# How a claim may be settled (1.315.0): by the machine, or by the owner alone.
PROOFS = ("figure", "result", "saved", "absence")
CLEAN = "clean"                     # nothing red from the row's own code: settled by the errors and session starts a mod notes
OWNERS = ("look", "sound", "words", "feel")
NAMED = ": "                        # what stands between the name of the thing a note was seen on and what was seen, in its detail
_ROW_FIELDS = {"parts", "claims", "read", "checked"}
# The bar for "seen often" (1.293.0): an agent default, for the owner to revise (card rv-seen-often-bar); a repository's map may set
# its own under "seenOften". `spread` is the saves the notes came from, or, for notes that name no save, the things they were seen on;
# it is not asked of a row whose notes name neither.
SEEN_OFTEN = {"notes": 10, "days": 3, "spread": 2}


class TestPassError(Exception):
    """A file the tool needs is missing or unreadable; the message says which and what to do."""


@dataclass
class Row:
    id: str
    section: str
    columns: list
    cells: list
    line: int                       # 0-based line in the test list

    @property
    def title(self):
        found = _BOLD.search(self.cells[1]) if len(self.cells) > 1 else None
        return found.group(1) if found else (self.cells[1] if len(self.cells) > 1 else "")

    @property
    def status(self):
        """open, partial, passed, failed, seen or closed: the last marker in the last cell decides. Closed (1.334.0) is a row nobody can
        run now, its feature gone or another row asking the same: off every list, and never counted as passed or accepted."""
        text = self.cells[-1] if self.cells else ""
        best, where = "open", -1
        for name, pattern in _STATUS:
            for match in pattern.finditer(text):
                if match.start() > where or (match.start() == where and name == "partial"):
                    best, where = name, match.start()
        return best


@dataclass
class Sighting:
    """A key's notes taken together: when first and last seen, how often, and the last one's mod, version and detail."""
    key: str
    first: str
    last: str
    count: int = 1
    mod: str = ""
    version: str = ""
    detail: str = ""


@dataclass
class Note:
    """One seen-in-play line. `on`, `kind`, `variant` and `values` are optional (1.19.0); older lines have none. A note read from a
    save's history (1.121.0) carries its game `tick`, which orders notes sharing one save's time, and `source` "save"."""
    key: str
    time: str
    mod: str = ""
    version: str = ""
    detail: str = ""
    on: str = ""
    kind: str = ""
    variant: str = ""
    values: dict = field(default_factory=dict)
    tick: int = None
    source: str = ""
    save: str = ""                  # the save a note from a save came from (1.293.0 reads it)
    failed: bool = False            # the note says the thing went wrong (1.315.0)
    through: tuple = ()             # an error's own methods, the one it came from first (1.315.0)
    run: str = ""                   # "list@tick": the unbroken stretch of a saved list the event stands in (1.355.0)


@dataclass(frozen=True)
class Steadiness:
    """How steadily a row was seen working (1.293.0): its counting notes, the days and saves they came on, the things they were seen
    on, and whether that reaches the bar for seen often. `short` says what it falls short in, in words."""
    notes: int
    days: int
    saves: int
    things: int
    often: bool
    short: tuple = ()

    @property
    def spread(self):
        return max(self.saves, self.things)


@dataclass
class Verdict:
    row: str
    verdict: str
    time: str
    note: str = ""
    via: str = "companion"
    versions: dict = field(default_factory=dict)    # {product ID: the version installed when it was given} (1.177.0)


@dataclass
class Decision:
    """The owner's word on a note no row names: make-row (a request for one) or no-row."""
    key: str
    decision: str
    time: str
    note: str = ""


@dataclass(frozen=True)
class Check:
    """An expected figure: its name, the test as written ("> 0", "0.9..1"), and the bounds it sets."""
    name: str
    text: str
    low: float | None = None
    high: float | None = None
    low_open: bool = False
    high_open: bool = False

    def holds(self, values):
        value = values.get(self.name) if isinstance(values, dict) else None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        if self.low is not None and (value <= self.low if self.low_open else value < self.low):
            return False
        if self.high is not None and (value >= self.high if self.high_open else value > self.high):
            return False
        return True

    @property
    def shown(self):
        return f"{self.name} {self.text}"


@dataclass(frozen=True)
class Item:
    """One piece of a row's evidence: a key, narrowed by a case and the detail (each a wildcard), with the figures it should show."""
    key: str
    variant: str | None = None
    detail: str | None = None
    expect: tuple = ()
    must: tuple = ()                # figures that hold every time: a miss is a fault (1.315.0)

    @property
    def narrowed(self):
        return self.variant is not None or self.detail is not None

    def _of_case(self, note):
        """Whether a note is of the case asked for: that very case, or one its wildcard fits (1.354.0). Upper and lower case are kept
        apart, and a wildcard fits only a note that names a case: "*" is any case, never none."""
        return note.variant == self.variant or bool(note.variant) and fnmatchcase(note.variant, self.variant)

    def _fits(self, note, detail):
        return (note.key == self.key and (self.variant is None or self._of_case(note))
                and (self.detail is None or fnmatchcase(detail.lower(), self.detail.lower())))

    def matches(self, note):
        return self._fits(note, note.detail)

    def nearly(self, note):
        """Whether the words this piece asks for fit a note only past the name its detail opens with (1.356.0): "track*" and
        "M1A2: track lost". Asked of a note it does not match."""
        _, named, said = note.detail.partition(NAMED)
        return bool(named) and self._fits(note, said)

    def meets(self, note):
        return all(check.holds(note.values) for check in self.expect)

    def judge(self, note):
        """What a note says of this piece: None (not about it), "good", "off" (another case, or a figure is missing) or "fault"
        (1.315.0). `expect` picks the notes, then `must` judges them; a note saying it failed is a fault unless its figures say it is
        about another case."""
        if not self.matches(note):
            return None
        if note.failed:
            return "off" if any(c.name in note.values and not c.holds(note.values) for c in self.expect) else "fault"
        if not self.meets(note):
            return "off"
        if any(c.name in note.values and not c.holds(note.values) for c in self.must):
            return "fault"
        return "good" if all(c.name in note.values for c in self.must) else "off"


@dataclass(frozen=True)
class Part:
    name: str
    items: tuple
    proof: str = ""                 # how it is settled, where the row's claims are written (1.315.0)


@dataclass(frozen=True)
class Nameless:
    """A piece of a row's evidence no note has ever fitted, though `count` notes would but for the name their detail opens with
    (1.356.0): it leaves the thing's name out, so it can never count. `example` is the newest one's detail."""
    row: str
    part: str
    item: Item
    count: int
    example: str

    @property
    def mend(self):
        """The detail to ask for instead: the same words after any name."""
        return f"*{NAMED}{self.item.detail}"


@dataclass(frozen=True)
class Claims:
    """A row's claims as a session read them (1.315.0): the fingerprint of the words it read, who read them, who checked them and the
    fingerprint they agreed to. The claims with evidence are the row's parts; the others are `clean`, `owner` (name -> look, sound,
    words or feel) and `needs` (name -> what would show it, which nothing does yet)."""
    words: str
    read_by: str = ""
    checked_by: str = ""
    checked_as: str = ""
    clean: tuple = ()
    owner: dict = field(default_factory=dict)
    needs: dict = field(default_factory=dict)
    parts: dict = field(default_factory=dict)       # as written, for the fingerprint the second reader agrees to


@dataclass(frozen=True)
class OrderRule:
    """A note that must come before another on the same thing: before each `then`, a `first` since the last `then`. With `since`
    (1.154.0), notes from older builds than that version are left out: a rule a fix made true from that build on."""
    name: str
    row: str
    first: Item
    then: Item
    since: tuple = ()

    def counts(self, note):
        """Whether a note is from a build the rule holds for: any, without `since`; a note that names no version is kept."""
        if not self.since:
            return True
        version = version_tuple(note.version) if note.version else None
        return version is None or version >= self.since


@dataclass
class OrderProblem:
    rule: str
    row: str
    on: str
    kind: str
    time: str
    detail: str
    version: str = ""               # the build of the note that came without its first (1.313.0)
    mod: str = ""                   # and the mod that wrote it (1.315.0)


@dataclass
class PartCheck:
    """What the notes say of one part. state: none; seen; expected (seen, with the figures the row expects); fault (1.315.0: only
    ever seen going wrong); off (seen, but never with the figures); or stale (seen only on a version older than the row). The notes themselves are not kept (1.313.0): `good`,
    `off` and `stale` count them, `off_last` holds the last few that were off, `stale_last` the mod and version of the last stale
    one, and `off_newest` the time and version of the newest that was off, whatever the row's version."""
    name: str
    state: str
    good: int = 0
    off: int = 0
    stale: int = 0
    expected: list = field(default_factory=list)
    off_last: list = field(default_factory=list)
    stale_last: tuple = ("", "")
    stale_version: str = ""
    off_newest: tuple = ("", "")
    fault: int = 0
    days: set = field(default_factory=set)          # the days of the notes that count


@dataclass
class RowCheck:
    """A row's parts, and its notes that count: not older than the row, and with any figures it expects. A note standing for
    several of its parts counts once in `sightings`."""
    parts: list
    versions: dict
    sightings: list = field(default_factory=list)   # a Sighting a key, in key order
    kinds: list = field(default_factory=list)
    days: set = field(default_factory=set)
    saves: set = field(default_factory=set)
    things: set = field(default_factory=set)

    @property
    def seen_parts(self):
        return [p for p in self.parts if p.state in ("seen", "expected")]


@dataclass
class Evidence:
    rows: list
    seen: dict                      # key -> Sighting, over every note read
    verdicts: dict                  # row id -> latest Verdict (cleared ones removed)
    mapping: dict                   # row id -> [Part]
    prefixes: tuple
    unreadable: int = 0             # note, verdict or decision lines that could not be read
    unmapped: list = field(default_factory=list)   # keys seen that no row names, nor unrowed, nor decided no-row
    notes: int = 0                  # how many notes were read
    checks: dict = field(default_factory=dict)     # row id -> RowCheck
    order: list = field(default_factory=list)      # OrderProblem
    unchecked_order: int = 0        # notes an order rule names that say nothing of what they were seen on
    decisions: dict = field(default_factory=dict)  # key -> Decision
    unrowed: dict = field(default_factory=dict)    # key -> why it needs no row
    versions: dict = field(default_factory=dict)   # a row's line -> {mod: the newest version it names} (every row, 1.177.0)
    bar: dict = field(default_factory=lambda: dict(SEEN_OFTEN))  # the bar for seen often (1.293.0)
    claims: dict = field(default_factory=dict)     # row id -> Claims (1.315.0)
    standing: dict = field(default_factory=dict)   # a row's line -> testpass_accept.Standing, for a row with no verdict
    errors: list = field(default_factory=list)     # testpass_accept.OwnError no row's code explains
    taken_back: dict = field(default_factory=dict) # row id -> the owner's Verdict taking it back
    spot: object = None             # testpass_spot.Spot, the owner's spot check on accepted rows (1.334.0)
    unread: tuple = ()              # what the map names and this reading could not read, in words (1.354.1)
    began: dict = field(default_factory=dict)      # row id -> since when all that saves show of it is remembered (1.355.0)
    nameless: list = field(default_factory=list)   # Nameless: evidence no note can fit, in the map's order (1.356.0)

    def accepted(self, row):
        """How the row is accepted (testpass_accept.Standing), or None (1.315.0)."""
        found = self.standing.get(row.line)
        return found if found is not None and found.way else None

    def waits(self, row):
        """Whether the row still asks for the owner's word: no verdict, and not accepted with nothing left to see, hear or feel. An
        accepted row whose wording alone is left has left the list (1.338.0)."""
        if row.status not in ("open", "partial", "seen") or row.id in self.verdicts:
            return False
        accepted = self.accepted(row)
        return accepted is None or bool(accepted.looks)

    def steadiness(self, row_id):
        """How steadily the row was seen working, or None when no note counts for it (1.293.0). A row in parts is seen often only
        once every part is seen; a note out of the order a rule demands keeps the row from it."""
        check = self.checks.get(row_id)
        if check is None or not check.seen_parts:
            return None
        return steadiness(check, self.bar, any(o.row == row_id for o in self.order))

    def often(self, row_id):
        found = self.steadiness(row_id)
        return bool(found and found.often)

    def keys(self, row_id):
        return list(dict.fromkeys(item.key for part in self.mapping.get(row_id, []) for item in part.items))

    def sightings(self, row_id):
        """The row's notes that count, by key: not older than the row, and with any figures it expects."""
        check = self.checks.get(row_id)
        return check.sightings if check else []

    def pending(self, row):
        """The sentence apply would add to this row now, or None. With something unread (1.354.1) no row is newly accepted, since what
        was not read may hold its fault. An accepted sentence this reading may not speak against is left as it stands (`keeps`)."""
        verdict = self.verdicts.get(row.id)
        cell = row.cells[-1]
        if verdict is not None:
            text = verdict_text(verdict)
            return None if text in cell else text
        taken = self.taken_back.get(row.id)
        if taken is not None and row.status in ("open", "partial", "seen"):
            text = verdict_text(taken)
            return None if text in cell else text
        accepted = None if self.unread else self.accepted(row)
        if accepted is not None:
            return None if accepted.written_in(cell) else accepted.text()
        if ACCEPTED_MARK.search(cell) and self.keeps(row):
            return None
        check = self.checks.get(row.id)
        if check is None or not check.seen_parts or row.status not in ("open", "partial", "seen"):
            return None
        if SEEN_TEXT not in cell or (len(check.parts) > 1 and _parts_marked(cell) < len(check.seen_parts)):
            return seen_text(self.sightings(row.id), check)
        return None

    def keeps(self, row):
        """Whether finding no note is no reason to take back this row's sentence: something could not be read (1.354.1), or the sentence
        is from before what its saves showed was remembered, so what stood for it may have been in a save that has been replaced
        (1.355.0). A fault, or a newer version named by the row than by the sentence, is always reason enough for the latter."""
        if self.unread:
            return True
        began, cell = self.began.get(row.id), row.cells[-1] if row.cells else ""
        mark = ACCEPTED_MARK.search(cell) or _SEEN_MARK.search(cell)
        if not began or not mark:
            return False
        standing, made = self.standing.get(row.line), _MADE.search(mark.group(0))
        if standing is not None and standing.faults or made and is_stale(made.group(1), made.group(2), self.versions.get(row.line, {})):
            return False
        written = _iso_day(mark.group(0))
        return not written or written <= began[:10]

    def withdraws(self, row):
        """Whether apply takes back its own "seen working" sentence from this row (1.19.1): the row has no verdict, and no note read
        stands for it now (its notes are older than the row, miss its figures, or no longer fit its evidence). Never when no notes
        were read at all, so a missing or moved notes file takes nothing back, nor when what stood for the row may be where this reading
        could not look (`keeps`)."""
        cell = row.cells[-1] if row.cells else ""
        if self.keeps(row):
            return False
        if self.notes and row.id not in self.verdicts and ACCEPTED_MARK.search(cell) and self.accepted(row) is None:
            return True
        if not self.notes or row.id in self.verdicts or not _SEEN_MARK.search(cell):
            return False
        check = self.checks.get(row.id)
        return check is None or not check.seen_parts

    def held(self):
        """(rows that would lose their sentence, rows that would be accepted), going only by what was read: what apply leaves as it is
        because something could not be read (1.354.1), or because the sentence is older than what is remembered (1.355.0)."""
        if not self.unread and not self.began:
            return [], []
        read, back, fresh = replace(self, unread=(), began={}), [], []
        for row in self.rows:
            if row.id in self.verdicts or row.id in self.taken_back:
                continue                             # the owner's word is written either way
            sentence, accepted = read.pending(row), read.accepted(row)
            if sentence and accepted:
                fresh += [row] if self.unread else []
            elif self.keeps(row) and (read.withdraws(row) or sentence and ACCEPTED_MARK.search(row.cells[-1])):
                back.append(row)
        return back, fresh


# ---- Reading ----

def load_config(root):
    path = Path(root) / CONFIG
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise TestPassError(f"{path} is missing: it names the test list and maps each row to its evidence") from None
    except ValueError as problem:
        raise TestPassError(f"{path} is not valid JSON: {problem}") from None
    if not config.get("doc"):
        raise TestPassError(f"{path} names no test list: add \"doc\", the Markdown file's path in the repository")
    return config


def parse_check(name, text, where=""):
    """An expected figure as written: ">= 300", "> 0", "<= 5", "< 5", "= 1" or "0.9..1"."""
    text = str(text).strip()
    found = _RANGE.match(text)
    if found:
        return Check(name, text, float(found.group(1)), float(found.group(2)))
    found = _CHECK.match(text)
    if not found:
        raise TestPassError(f"{CONFIG}{where}: expect {name!r} is {text!r}; give >= N, > N, <= N, < N, = N or A..B")
    op, value = found.group(1), float(found.group(2))
    return {">=": Check(name, text, low=value), ">": Check(name, text, low=value, low_open=True),
            "<=": Check(name, text, high=value), "<": Check(name, text, high=value, high_open=True),
            "=": Check(name, text, value, value)}[op]


def parse_item(value, where=""):
    """A key, or {"key", "variant", "detail", "expect", "must"}."""
    if isinstance(value, str) and value:
        return Item(value)
    if not isinstance(value, dict) or not isinstance(value.get("key"), str) or not value["key"]:
        raise TestPassError(f"{CONFIG}{where}: evidence is a key or an object with a \"key\"; found {value!r}")
    unknown = sorted(set(value) - _ITEM_FIELDS)
    if unknown:
        raise TestPassError(f"{CONFIG}{where}: evidence for {value['key']} has fields it does not know: {', '.join(unknown)}")
    expect, must = value.get("expect") or {}, value.get("must") or {}
    for name, given in (("expect", expect), ("must", must)):
        if not isinstance(given, dict):
            raise TestPassError(f"{CONFIG}{where}: {name} is an object of figures, such as {{\"W\": \">= 300\"}}")
    variant, detail = value.get("variant"), value.get("detail")
    return Item(value["key"], None if variant is None else str(variant), None if detail is None else str(detail),
                tuple(parse_check(str(n), t, where) for n, t in sorted(expect.items())),
                tuple(parse_check(str(n), t, where) for n, t in sorted(must.items())))


def _claim(where, name, value):
    """One claim of a row with no evidence of its own, or None: ("clean", ""), ("owner", kind) or ("needs", words) (1.315.0)."""
    if not isinstance(value, dict) or "evidence" in value:
        return None
    if value == {"proof": CLEAN}:
        return CLEAN, ""
    if set(value) == {"owner"} and value["owner"] in OWNERS:
        return "owner", value["owner"]
    if set(value) == {"needs"} and isinstance(value["needs"], str) and value["needs"].strip():
        return "needs", value["needs"].strip()
    raise TestPassError(f"{CONFIG}{where}: claim {name!r} is {{\"proof\": one of {', '.join(PROOFS)}, \"evidence\": [...]}}, "
                        f"{{\"proof\": \"{CLEAN}\"}}, {{\"owner\": one of {', '.join(OWNERS)}}} or {{\"needs\": \"what would show it\"}}")


def parse_claims(row, value):
    """A row's Claims, or None for a row whose claims nobody has written (1.315.0)."""
    if not isinstance(value, dict) or "claims" not in value:
        return None
    where = f" row {row}"
    if not isinstance(value["claims"], str) or not value["claims"]:
        raise TestPassError(f"{CONFIG}{where}: \"claims\" is the fingerprint test-pass claims prints for the row's words")
    read, checked = value.get("read") or "", value.get("checked") or {}
    if not isinstance(read, str) or not isinstance(checked, dict) or set(checked) - {"by", "as"}:
        raise TestPassError(f"{CONFIG}{where}: \"read\" names who wrote the claims, and \"checked\" is "
                            "{\"by\": who read them again, \"as\": the fingerprint they agreed to}")
    sorted_out = {"clean": [], "owner": {}, "needs": {}}
    for name, part in value["parts"].items():
        found = _claim(where, name, part)
        if found is None:
            if not isinstance(part, dict):
                raise TestPassError(f"{CONFIG}{where}: part {name!r} says no \"proof\", which a row with claims needs in every part")
        elif found[0] == CLEAN:
            sorted_out["clean"].append(str(name))
        else:
            sorted_out[found[0]][str(name)] = found[1]
    return Claims(value["claims"], read.strip(), str(checked.get("by") or "").strip(), str(checked.get("as") or ""),
                  tuple(sorted_out["clean"]), sorted_out["owner"], sorted_out["needs"], value["parts"])


def parse_parts(row, value):
    """A row's evidence: a list (one part, the whole row) or {"parts": {name: [evidence, ...]}}. Since 1.315.0 a part may be a claim,
    {"proof": how, "evidence": [...]}; a claim with no evidence of its own is parse_claims' and gives no part here."""
    where = f" row {row}"
    if isinstance(value, list):
        return [Part("", tuple(parse_item(v, where) for v in value))]
    if isinstance(value, dict) and "parts" in value and not set(value) - _ROW_FIELDS and isinstance(value["parts"], dict) and value["parts"]:
        parts = []
        for name, items in value["parts"].items():
            if _claim(where, name, items) is not None:
                if "claims" not in value:
                    raise TestPassError(f"{CONFIG}{where}: part {name!r} is a claim, so the row needs \"claims\", its words' fingerprint")
                continue
            proof = ""
            if isinstance(items, dict):
                proof, given = items.get("proof"), items["evidence"]
                if set(items) != {"proof", "evidence"} or proof not in PROOFS:
                    raise TestPassError(f"{CONFIG}{where}: part {name!r} is {{\"proof\": one of {', '.join(PROOFS)}, \"evidence\": [...]}}")
                items = given
            if not isinstance(items, list) or not items:
                raise TestPassError(f"{CONFIG}{where}: part {name!r} names no evidence")
            part = Part(str(name), tuple(parse_item(v, f"{where}, part {name!r}") for v in items), proof)
            if proof == "figure" and not all(item.must for item in part.items):
                raise TestPassError(f"{CONFIG}{where}: part {name!r} is proven by a figure, so its evidence needs \"must\": the bound "
                                    "that figure has to meet every time")
            parts.append(part)
        return parts
    raise TestPassError(f"{CONFIG}{where}: give a list of evidence, or {{\"parts\": {{\"name\": [evidence]}}}}")


def parse_mapping(config):
    return {str(r): parse_parts(r, v) for r, v in (config.get("rows") or {}).items()}


def has_owners_word(row):
    """Whether the row's last cell holds a verdict of the owner's, even with a sentence of this tool's after it (1.315.0)."""
    return any(name != "seen" and pattern.search(row.cells[-1] if row.cells else "") for name, pattern in _STATUS)


def parse_all_claims(config):
    """{row id: Claims} for every row whose claims are written (1.315.0)."""
    found = {str(r): parse_claims(r, v) for r, v in (config.get("rows") or {}).items()}
    return {row: claims for row, claims in found.items() if claims is not None}


def parse_order(config):
    rules = []
    for number, rule in enumerate(config.get("order") or []):
        where = f" order rule {number + 1}"
        if not isinstance(rule, dict) or "first" not in rule or "then" not in rule:
            raise TestPassError(f"{CONFIG}{where}: an order rule names \"first\" and \"then\"")
        since = ()
        if rule.get("since") is not None:
            since = version_tuple(rule["since"]) or ()
            if not since:
                raise TestPassError(f"{CONFIG}{where}: \"since\" is a version, such as \"0.197.0\"")
        rules.append(OrderRule(str(rule.get("name") or f"rule {number + 1}"), str(rule.get("row") or ""),
                               parse_item(rule["first"], where), parse_item(rule["then"], where), since))
    return rules


def mapped_keys(config):
    """Every key the evidence map names, in rows and order rules: for a repository's own checks."""
    keys = {item.key for parts in parse_mapping(config).values() for part in parts for item in part.items}
    return keys | {item.key for rule in parse_order(config) for item in (rule.first, rule.then)}


def map_problems(config):
    """What is wrong with the evidence map beyond its form: a key with nothing narrowing it that stands for more than one row,
    unless `shared` says why."""
    shared = config.get("shared") or {}
    rows_of = {}
    for row, parts in parse_mapping(config).items():
        for part in parts:
            for item in part.items:
                if not item.narrowed:
                    rows_of.setdefault(item.key, set()).add(row)
    return [f"{key} stands for rows {', '.join(sorted(rows))} with nothing narrowing it: narrow it with a case or a detail, "
            f"or list it under \"shared\" with why" for key, rows in sorted(rows_of.items()) if len(rows) > 1 and key not in shared]


def split_cells(line):
    """A Markdown table row's cells, splitting on bars that are not escaped."""
    inner = line.strip()
    inner = inner[1:] if inner.startswith("|") else inner
    inner = inner[:-1] if inner.endswith("|") and not inner.endswith("\\|") else inner
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", inner)]


def parse_rows(text):
    """Every row of every table whose first column is "#", with the heading it sits under."""
    rows, section, columns = [], "", None
    lines = text.splitlines()
    for number, line in enumerate(lines):
        heading = _HEADING.match(line)
        if heading:
            section, columns = heading.group(2), None
            continue
        if not line.startswith("|"):
            columns = None
            continue
        cells = split_cells(line)
        if columns is None:
            columns = cells if cells and cells[0] == "#" else None
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        if cells and cells[0]:
            rows.append(Row(cells[0], section, columns, cells, number))
    return rows


def _lines(path):
    """The JSON objects of a JSON-lines file, and how many lines could not be read. A missing file holds none."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return [], 0
    found, bad = [], 0
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except ValueError:
            bad += 1
            continue
        if isinstance(value, dict):
            found.append(value)
        else:
            bad += 1
    return found, bad


def _figures(values):
    if not isinstance(values, dict):
        return {}
    return {str(k): v for k, v in values.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}


def _names(value):
    return tuple(str(v) for v in value if isinstance(v, str)) if isinstance(value, list) else ()


def note_from(line):
    """A Note from one line's object, or None when it has no key or time."""
    key, time = str(line.get("key") or ""), str(line.get("time") or "")
    if not key or not time:
        return None
    tick = line.get("tick")
    return Note(key, time, str(line.get("mod") or ""), str(line.get("version") or ""), str(line.get("detail") or ""),
                str(line.get("on") or ""), str(line.get("kind") or ""), str(line.get("variant") or ""), _figures(line.get("values")),
                tick if isinstance(tick, int) and not isinstance(tick, bool) else None, str(line.get("source") or ""),
                str(line.get("save") or ""), line.get("failed") is True, _names(line.get("through")), str(line.get("run") or ""))


def read_verdicts(paths):
    """Each row's latest verdict; a later "cleared" removes it. A row taken back has none (`read_taken_back`)."""
    latest, bad = _latest_words(paths)
    return {r: v for r, v in latest.items() if v.verdict != TAKEN_BACK}, bad


def read_taken_back(paths):
    """The rows whose latest word is that they may not be accepted without the owner (1.315.0)."""
    return {r: v for r, v in _latest_words(paths)[0].items() if v.verdict == TAKEN_BACK}


def _latest_words(paths):
    latest, bad = {}, 0
    for path in paths:
        entries, unread = _lines(path)
        bad += unread
        for entry in entries:
            row, verdict, time = str(entry.get("row") or ""), str(entry.get("verdict") or ""), str(entry.get("time") or "")
            if not row or verdict not in VERDICTS or not time:
                bad += 1
                continue
            if row in latest and latest[row].time > time:
                continue
            via = str(entry.get("via") or "companion")
            versions = entry.get("versions") if isinstance(entry.get("versions"), dict) else {}
            latest[row] = Verdict(row, verdict, time, " ".join(str(entry.get("note") or "").split()), via if via in VIA else "companion",
                                  {str(k): str(v) for k, v in versions.items()})
    return {r: v for r, v in latest.items() if v.verdict != "cleared"}, bad


def read_decisions(paths):
    """Each key's latest decision; a later "cleared" removes it."""
    latest, bad = {}, 0
    for path in paths:
        entries, unread = _lines(path)
        bad += unread
        for entry in entries:
            key, decision, time = str(entry.get("key") or ""), str(entry.get("decision") or ""), str(entry.get("time") or "")
            if not key or decision not in DECISIONS or not time:
                bad += 1
                continue
            if key in latest and latest[key].time > time:
                continue
            latest[key] = Decision(key, decision, time, " ".join(str(entry.get("note") or "").split()))
    return {k: d for k, d in latest.items() if d.decision != "cleared"}, bad


def parse_verdict(text, time):
    """A verdict given on the command line, "ROW:WORD" or "ROW:WORD:NOTE" (WORD passed, partial, failed or taken-back), stamped with
    <time> and marked as given in conversation. Raises TestPassError, saying what is wrong, for anything else."""
    parts = text.split(":", 2)
    if len(parts) < 2 or not parts[0].strip() or parts[1].strip() not in _WORDS:
        raise TestPassError(f"--verdict {text!r}: give ROW:WORD or ROW:WORD:NOTE, WORD one of " + ", ".join(_WORDS))
    note = " ".join(parts[2].split()) if len(parts) == 3 else ""
    return Verdict(parts[0].strip(), parts[1].strip(), time, note, "conversation")


# ---- Judging ----

def version_tuple(text):
    found = re.fullmatch(r"v?(\d+(?:\.\d+)*)", str(text).strip())
    return tuple(int(x) for x in found.group(1).split(".")) if found else None


def version_names(root, config):
    """How each mod is written in rows: the repository's products (config/products.json, 1.177.0), with the map's own `versionNames`
    over them for a repository that has no products yet."""
    from . import products
    return {**products.row_names(products.load_or_none(root)), **(config.get("versionNames") or {})}


def row_problems(rows):
    """Row numbers more than one row has: a verdict or a note on one would stand for both."""
    lines = {}
    for row in rows:
        lines.setdefault(row.id, []).append(row.line + 1)
    return [f"row {number} is {len(found)} different rows, on lines {', '.join(str(n) for n in found)}: give each its own number"
            for number, found in lines.items() if len(found) > 1]


def repeated_evidence(root):
    """Rows the evidence map names more than once: JSON keeps only the last, so the evidence written first is lost."""
    repeats = []

    def pairs(found):
        keys = [key for key, _ in found]
        repeats.extend(key for key in dict.fromkeys(keys) if keys.count(key) > 1)
        return dict(found)

    try:
        json.loads((Path(root) / CONFIG).read_text(encoding="utf-8"), object_pairs_hook=pairs)
    except (OSError, ValueError):
        return []
    return [f"{key} is written more than once in {CONFIG}, and only the last is read" for key in repeats]


def without_status(cell):
    """One cell without its verdicts and this tool's sentences: neither says which version the row is for, nor what it claims. The
    bold marks are paired from the cell's start, and one cell at a time: until 1.353.1 a title's closing marks were taken for opening
    ones, and "(Framework 0.785.0; the owner's card ...)" after it was cut out, version and all."""
    return _BOLD.sub(lambda bold: "" if _STATUS_WORDS.search(bold.group(1)) else bold.group(0), cell)


def row_versions(row, names):
    """The newest version of each mod the row names, {mod: version tuple}. <names> says how each mod is written in rows
    ({"D'thorga Framework": "Framework"}, or a list of ways). Verdict and seen sentences are left out, and a name straight after
    another capitalised word ("Vehicle Framework 1.7.2537") is someone else's, whatever bracket or mark that word starts with
    ("(Radio Framework 0.97.0)", read as the Framework's until 1.177.0). A name in bold with its number after the marks counts."""
    text = " ".join(without_status(cell) for cell in row.cells[1:]).replace("**", "")
    found = {}
    for mod, aliases in names.items():
        for alias in [aliases] if isinstance(aliases, str) else list(aliases):
            if alias + " " not in text:              # most rows name one mod of a dozen, and the pattern is slow to say no
                continue
            pattern = re.compile(r"(\S+ )?(?<![\w'])" + re.escape(alias) + r" v?(\d+(?:\.\d+){1,3})\b")
            for match in pattern.finditer(text):
                before = (match.group(1) or "").strip().lstrip("([{*_`\"'")
                if before and before[0].isupper() and before[-1].isalpha() and before != "D'thorga":
                    continue
                version = version_tuple(match.group(2))
                if version and version > found.get(mod, ()):
                    found[mod] = version
    return found


def is_stale(mod, version, versions):
    """Whether a note came from an older version of its mod than the newest its row names."""
    newest, version = versions.get(mod), version_tuple(version)
    return bool(newest and version and version < newest)


def check_row(tally, versions, keep=None):
    """How a row stands, from its tally (testpass_tally.RowTally) and the versions its text names. <keep>(key, group), where given,
    leaves out more of what is fresh: what a fault made worthless (1.315.0)."""
    fresh = {key: group for key, group in tally.groups.items()
             if not is_stale(key[0], key[1], versions) and (keep is None or keep(key, group))}
    parts = []
    for number, part in enumerate(tally.parts):
        good, off, wrong = ([group.parts[number][name] for group in fresh.values() if name in group.parts.get(number, {})]
                            for name in ("good", "off", "fault"))
        old = [(key, bucket) for key, group in tally.groups.items() if key not in fresh
               for bucket in group.parts.get(number, {}).values()]
        if good:
            state = "expected" if any(b.figures for b in good) else "seen"
        else:
            state = "fault" if wrong else "off" if off else "stale" if old else "none"
        found = PartCheck(part.name, state, sum(b.count for b in good), sum(b.count for b in off), sum(b.count for _, b in old),
                          [c.shown for item in part.items for c in item.expect + item.must])
        found.fault, found.days = sum(b.count for b in wrong), set().union(*(b.days for b in good))
        found.off_last = [n for _, n in sorted((pair for b in off for pair in b.newest), key=lambda pair: pair[0])]
        if old:
            found.stale_last = max(old, key=lambda pair: pair[1].newest[-1][0])[0][:2]
            found.stale_version = max((key[1] for key, _ in old), key=lambda v: version_tuple(v) or ())
        found.off_newest = max(((group.parts[number]["off"].last, key[1]) for key, group in tally.groups.items()
                                if "off" in group.parts.get(number, {})), default=("", ""))
        parts.append(found)
    counting = [group.parts[number]["good"] for group in fresh.values() for number in group.parts if "good" in group.parts[number]]
    return RowCheck(parts, versions, sightings_of(group.keys for group in fresh.values()),
                    sorted(set().union(*(b.kinds for b in counting))), set().union(*(b.days for b in counting)),
                    set().union(*(b.saves for b in counting)), set().union(*(b.things for b in counting)))


def sightings_of(tallies):
    """Tallies by key ({key: testpass_tally.Seen}) added together: a Sighting a key, in key order."""
    by_key = {}
    for keys in tallies:
        for key, seen in keys.items():
            by_key.setdefault(key, []).append(seen)
    found = []
    for key in sorted(by_key):
        newest = max(by_key[key], key=lambda s: s.rank)
        found.append(Sighting(key, min(s.first for s in by_key[key]), newest.rank[0], sum(s.count for s in by_key[key]),
                              newest.mod, newest.version, newest.detail))
    return found


def parse_bar(config):
    """The bar for seen often: the kit's default, with the map's `seenOften` over it (whole numbers of at least 1)."""
    bar = dict(SEEN_OFTEN)
    given = config.get("seenOften")
    if given is None:
        return bar
    if not isinstance(given, dict) or set(given) - set(SEEN_OFTEN):
        raise TestPassError(f"{CONFIG}: \"seenOften\" is an object of " + ", ".join(SEEN_OFTEN) + "; found " + repr(given))
    for name, value in given.items():
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise TestPassError(f"{CONFIG}: seenOften {name!r} is {value!r}; give a whole number of at least 1")
        bar[name] = value
    return bar


def steadiness(check, bar, out_of_order=False):
    """How steadily a row's counting notes show it: how many, on how many days, from how many saves and on how many things."""
    notes, days, saves, things = sum(s.count for s in check.sightings), len(check.days), len(check.saves), len(check.things)
    short = []
    if notes < bar["notes"]:
        short.append(f"{notes} of {bar['notes']} notes")
    if days < bar["days"]:
        short.append(f"{days} of {bar['days']} days")
    # A feature seen on nothing in particular (a log revived) names no thing and no save: its spread cannot be judged, so it is not
    # asked of it.
    if (saves or things) and max(saves, things) < bar["spread"]:
        short.append(f"{max(saves, things)} of {bar['spread']} saves or things")
    if len(check.seen_parts) < len(check.parts):
        short.append(f"{len(check.seen_parts)} of {len(check.parts)} parts")
    if out_of_order:
        short.append("a note out of order")
    return Steadiness(notes, days, saves, things, not short, tuple(short))


def check_order(rules, notes):
    """Every `then` note on a thing with no `first` note on it since its last `then`, and how many notes the rules name could not
    be checked because they say nothing of what they were seen on."""
    problems, unchecked = [], 0
    for rule in rules:
        by_thing = {}
        for note in notes:
            if (rule.first.matches(note) or rule.then.matches(note)) and rule.counts(note):
                if not note.on:
                    unchecked += 1
                    continue
                by_thing.setdefault(note.on, []).append(note)
        for on in sorted(by_thing):
            warned, runs = False, {}
            # Within one time, a saved history's tick says which came first (1.121.0): its notes share their save's time.
            for note in sorted(by_thing[on], key=lambda n: (n.time, n.tick if n.tick is not None else -1)):
                # A saved history is trimmed from its oldest end (1.218.1): a `then` that is the first of the rule's notes the
                # saves kept on a thing may have lost its `first` to the trimming, so it is not judged. Nor is the first after a gap
                # between two saves that were read (1.355.0): each unbroken stretch of a list is a run of its own.
                name = note.run.rpartition("@")[0]
                head = note.source == "save" and runs.get(name) != note.run
                if note.source == "save":
                    runs[name] = note.run
                if rule.first.matches(note):
                    warned = True
                if rule.then.matches(note):
                    if not warned and not head:
                        problems.append(OrderProblem(rule.name, rule.row, on, note.kind, note.time, note.detail,
                                                             note.version, note.mod))
                    warned = False
    return problems, unchecked


def gather(root, seen_paths, verdict_paths, config=None, given=(), decision_paths=(), extra_notes=(), kept=None, methods=None, unread=(), began=None):
    """Everything the reports need. <given> are verdicts from the command line; each replaces the file's for its row.
    <extra_notes> are note objects from elsewhere than a file: a game's saved histories (1.121.0); one naming a `row` is a save check's
    fault against that row (1.315.0). <kept>, a testpass_tally.Kept for
    the first of <seen_paths>, lets only what was written there since the last look be read (1.313.0); the answer is the same.
    <methods>, a function giving {method: rows it notes}, is asked only when a mod has noted an error of its own (1.315.0). <unread> says
    what the map names and could not be read, in words: with any, nothing is taken back (1.354.1). <began> says since when what saves
    showed of each key is remembered, {wildcard: time} (1.355.0)."""
    from . import testpass_accept, testpass_saved, testpass_spot, testpass_tally
    config = config or load_config(root)
    doc = Path(root) / config["doc"]
    try:
        rows = parse_rows(doc.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise TestPassError(f"the test list {doc} named in {CONFIG} is missing") from None
    mapping = parse_mapping(config)
    rules = parse_order(config)
    prefixes = tuple(config.get("prefixes", {}))
    claims, watch, shown = parse_all_claims(config), testpass_accept.parse_watch(config), testpass_accept.parse_shown(config)
    found = testpass_tally.tally(seen_paths, mapping, rules, [n for n in extra_notes if not n.get("row")], kept, watch)
    verdicts, bad_verdicts = read_verdicts(verdict_paths)
    taken_back = read_taken_back(verdict_paths)
    decisions, bad_decisions = read_decisions(decision_paths)
    for verdict in given:
        verdicts.pop(verdict.row, None)
        taken_back.pop(verdict.row, None)
        (taken_back if verdict.verdict == TAKEN_BACK else verdicts)[verdict.row] = verdict
    names = version_names(root, config)
    checks = {}
    versions_of = {}
    for row in rows:
        versions = versions_of[row.line] = row_versions(row, names)
        if mapping.get(row.id):
            checks[row.id] = check_row(found.rows[row.id], versions)
    order, unchecked = [], 0
    for rule, named in zip(rules, found.orders):
        problems, unsaid = check_order([rule], named.notes)
        order.extend(problems)
        unchecked += unsaid
    unrowed = {str(k): str(v) for k, v in (config.get("unrowed") or {}).items()}
    mapped = {item.key for parts in mapping.values() for part in parts for item in part.items}
    seen = {s.key: s for s in sightings_of([found.keys])}
    unmapped = sorted(k for k in seen if k not in mapped and k not in unrowed and k not in watch.values()
                      and not (k in decisions and decisions[k].decision == "no-row"))
    evidence = Evidence(rows, seen, verdicts, mapping, prefixes, found.unreadable + bad_verdicts + bad_decisions, unmapped, found.notes,
                        checks, order, unchecked, decisions, unrowed, versions_of, parse_bar(config), claims, taken_back=taken_back,
                        spot=testpass_spot.Spot(testpass_spot.parse_spot(config), testpass_spot.read_answers(verdict_paths)),
                        unread=tuple(unread), began={row: since for row, parts in mapping.items() if (since := testpass_saved.began_for(
                            {item.key for part in parts for item in part.items}, began or {}))},
                        nameless=[Nameless(row, part.name, item, asked.near, asked.example)
                                  for row in mapping for part, item, asked in found.rows[row].nameless()])
    testpass_accept.stand(evidence, found, shown, methods, [n for n in extra_notes if n.get("row")])
    return evidence


# ---- Writing ----

def day(time):
    """"17 Nov 2026" from an ISO time; the text itself when it is not one."""
    try:
        moment = datetime.fromisoformat(time.replace("Z", "+00:00"))
    except ValueError:
        return time
    return f"{moment.day} {_MONTHS[moment.month - 1]} {moment.year}"


def _iso_day(text):
    """"2026-11-17" from the day a sentence names ("17 Nov 2026"), or "" when it names none."""
    found = _DAY.search(text)
    if not found or found.group(2) not in _MONTHS:
        return ""
    return f"{found.group(3)}-{_MONTHS.index(found.group(2)) + 1:02d}-{int(found.group(1)):02d}"


def _clean(text):
    return " ".join(text.split()).replace("|", "\\|").replace("**", "")


def verdict_text(verdict):
    word = _WORDS.get(verdict.verdict, "Failed")
    note = f": {_clean(verdict.note)}" if verdict.note else ""
    return f"**{word}: the owner, {day(verdict.time)}, {VIA.get(verdict.via, VIA['companion'])}{note}.**"


def seen_text(sightings, check=None):
    last = max(sightings, key=lambda s: s.last)
    made = f" ({_clean(last.mod)} {_clean(last.version)})".rstrip() if last.mod or last.version else ""
    made = "" if made == " ()" else made
    parts = ""
    if check is not None and len(check.parts) > 1:
        names = [_clean(p.name).replace("*", "") for p in check.seen_parts]
        parts = f": {len(names)} of {len(check.parts)} parts ({', '.join(names)})"
    return f"**{SEEN_TEXT}, {day(last.last)}{made}{parts}; awaiting the owner's word.**"


ACCEPTED_MARK = re.compile(r"\s*\*\*Accepted(?: by proof|, seen often)[^*]*\*\*")


def _parts_marked(cell):
    """How many parts the row's seen sentence already names; 0 when it names none."""
    found = _PARTS_MARK.search(cell)
    return int(found.group(1)) if found else 0


WITHDRAWN = "takes back its seen-working sentence: no note stands for the row now"
NO_LONGER = "takes back its accepted sentence: the row is not accepted now"


def apply_to_text(text, evidence):
    """The test list with every pending sentence added, and the rows changed. A verdict, or a seen sentence naming more parts,
    replaces an awaiting note; a seen sentence no note stands for any more is taken back (1.19.1)."""
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(newline)
    changed = []
    for row in evidence.rows:
        sentence = evidence.pending(row)
        if sentence is None:
            if evidence.withdraws(row):
                cells = list(row.cells)
                was_accepted = ACCEPTED_MARK.search(cells[-1]) is not None
                cells[-1] = ACCEPTED_MARK.sub("", _SEEN_MARK.sub("", cells[-1])).rstrip()
                lines[row.line] = "| " + " | ".join(cells) + " |"
                changed.append((row, NO_LONGER if was_accepted else WITHDRAWN))
            continue
        cells = list(row.cells)
        last = cells[-1]
        if row.id in evidence.verdicts or not sentence.startswith("**Taken back"):
            last = _SEEN_MARK.sub("", last)
        last = ACCEPTED_MARK.sub("", last)           # a verdict, a take-back, another way of being accepted, or none any more
        cells[-1] = (last.rstrip() + " " + sentence).strip()
        lines[row.line] = "| " + " | ".join(cells) + " |"
        changed.append((row, sentence))
    return newline.join(lines), changed
