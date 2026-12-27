"""How a test row is accepted without the owner's word, and what takes it back (1.315.0).

phobos-rimworld's slice ta-s2 (rows TA1 to TA4 and TA7 of its docs/development/accepting-tests.md), under the shared rule the owner
gave its words on 23 Dec 2026: only their word makes a thing tested or passed, and a test list may also **accept** a row, always
saying on what:

- **by proof**: a session wrote down every claim the row makes and how each is settled, a second reader agreed, and every claim a
  machine can settle was shown by notes the game wrote. A claim about a look, a sound, words or feel is only ever the owner's, and is
  left for them.
- **seen often**: weaker. The row ran many times, on several days, with no fault noted, and asks for no look, sound or feel. A claim
  about its wording alone does not hold it back: it is kept as what is left for the owner (1.338.0; their card ta-often-words, 27 Dec
  2026: "Accept them but for their words").

**It is worked out at every reading and never set by anybody**, so it cannot outlive its evidence. A fault (a figure that must hold and
did not, a note saying the thing failed, an order rule broken, a save check's finding, an error of the mod's own from the row's code)
makes every note from the version it happened on, and older ones, worthless: only a newer version can prove the row again.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import re

from . import testpass

PROOF, OFTEN = "proof", "often"
WAY_WORDS = {PROOF: "Accepted by proof", OFTEN: "Accepted, seen often"}
# How often each claim must be shown: an agent default, for the owner to revise; a map may set its own under "claimShown".
SHOWN = {"notes": 3, "days": 2}
WATCHED = ("errors", "sessions")
# The one kind of the owner's own claims that never keeps a row from being accepted, nor on their list once it is (1.338.0).
WORDS = "words"
# Words that ask for the owner's eyes, ears or judgement, looked for in "what passes" while nobody has read a row's claims. Any of them
# still holds such a row, wording or not: until its claims are read, nothing can say what would be left for the owner. A word
# search, not a reading: the one the design was counted with, and the words on its last line, added when it let "flame, smoke and a
# flash" and "you see the missiles on it" through.
LOOK = re.compile(r"\b(looks?|picture|colou?rs?|drawn|draws|cut off|readable|hard to read|icon|glow|smooth|shows? as|animation|say if|"
                  r"say which|sensible|make sense|sound|sounds|hear|heard|quiet|loud|voice|"
                  r"you (?:can )?see|visibl[ey]|flash(?:es|ing)?|flicker\w*|blink\w*|flames?|smokes?|glitter|trails?|sparks?)\b", re.IGNORECASE)
_LEFT = re.compile(r"; (its [^;*]+) left for the owner")
_WRITTEN = re.compile(r"\*\*(Accepted by proof|Accepted, seen often)\b[^*(]*(?:\(([^)*]*?)\s*v?(\d+(?:\.\d+)*)\))?")


# ---- The map ----

def parse_watch(config):
    """The keys of a mod's own errors and of its sessions' starts, by name; none in a map that names none."""
    given = config.get("watch") or {}
    if not isinstance(given, dict) or set(given) - set(WATCHED) or not all(isinstance(v, str) and v for v in given.values()):
        raise testpass.TestPassError(f"{testpass.CONFIG}: \"watch\" names the key of each of: " + ", ".join(WATCHED))
    return dict(given)


def parse_shown(config):
    """How often a claim must be shown: the kit's default with the map's `claimShown` over it."""
    given = config.get("claimShown")
    if given is None:
        return dict(SHOWN)
    if not isinstance(given, dict) or set(given) - set(SHOWN) or not all(
            isinstance(v, int) and not isinstance(v, bool) and v >= 1 for v in given.values()):
        raise testpass.TestPassError(f"{testpass.CONFIG}: \"claimShown\" is an object of " + ", ".join(SHOWN)
                                     + ", whole numbers of at least 1; found " + repr(given))
    return {**SHOWN, **given}


# ---- A row's words ----

def _column(row, word, fallback):
    named = [n for n, heading in enumerate(row.columns or []) if word in heading.lower() and n < len(row.cells)]
    return row.cells[named[-1]] if named else fallback


def passes(row):
    """What the row says passes, without the sentences a verdict or this tool wrote in it."""
    return testpass._STATUS_SENTENCE.sub("", _column(row, "pass", row.cells[-1] if len(row.cells) > 1 else "")).strip()


def words_of(row):
    """What a row claims, as its fingerprint reads it: every cell but its number, its status sentences and its spacing. Its title is
    in, since it names the version the row is for."""
    return "\n".join(" ".join(testpass._STATUS_SENTENCE.sub("", cell).split()) for cell in row.cells[1:]).strip()


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]


def fingerprint(row):
    """The fingerprint `claims` holds: which words a session read. Another version, or another word, and the claims are read again."""
    return _digest(words_of(row))


def agreed(row, parts):
    """The fingerprint a second reader's `checked` holds: the row's words and every claim with its evidence, as written."""
    return _digest(words_of(row) + "\n" + json.dumps(parts, sort_keys=True, ensure_ascii=False))


NONE, CHANGED, UNCHECKED, CHECKED = "none", "changed", "unchecked", "checked"
CLAIM_WORDS = {NONE: "nobody has written its claims", CHANGED: "its words changed since its claims were read",
               UNCHECKED: "its claims wait for a second reader", CHECKED: "its claims are read and checked"}


def claims_state(row, claims):
    """none, changed (the row's words are not those that were read), unchecked (no second reader has agreed to these claims as they are
    now) or checked."""
    if claims is None:
        return NONE
    if claims.words != fingerprint(row):
        return CHANGED
    if claims.checked_by and claims.checked_by != claims.read_by and claims.checked_as == agreed(row, claims.parts):
        return CHECKED
    return UNCHECKED


def new_row_problems(config, rows):
    """What is wrong with the rows new enough to need their claims from the start: numbered from the map's `claimsFrom`. For a
    repository's own checks; empty when the map names no such number."""
    start = config.get("claimsFrom")
    if start is None:
        return []
    if isinstance(start, bool) or not isinstance(start, int):
        raise testpass.TestPassError(f"{testpass.CONFIG}: \"claimsFrom\" is the first row number that needs its claims from the start")
    claims, found = testpass.parse_all_claims(config), []
    for row in rows:
        if not row.id.isdigit() or int(row.id) < start:
            continue
        said = claims.get(row.id)
        state = claims_state(row, said)
        if state == NONE:
            found.append(f"row {row.id} has no claims: write each thing it says passes as a part in {testpass.CONFIG}, with its evidence "
                         "or \"owner\", and \"claims\" from test-pass claims")
        elif state == CHANGED:
            found.append(f"row {row.id}: its words are not those its claims were read from; read them again, then \"claims\" is {fingerprint(row)}")
        elif said.needs:
            found.append(f"row {row.id}: nothing shows {', '.join(said.needs)}; give each its evidence, or word the row for what can be shown")
        elif not said.read_by:
            found.append(f"row {row.id}: \"read\" says who wrote its claims")
    return found


# ---- Standing ----

@dataclass(frozen=True)
class Fault:
    """Something that went wrong in a row's own evidence. kind: figure, failed, order, error, check (a save check's finding), or spot
    (the owner's no in the spot check, on another row accepted on the same note; 1.334.0)."""
    kind: str
    mod: str
    version: str
    time: str
    text: str

    @property
    def made(self):
        return " ".join(x for x in (self.mod, self.version) if x)


@dataclass
class OwnError:
    """An error of a mod's own, from one of its methods: how often its sessions noted it, the newest one's words and time."""
    mod: str
    version: str
    method: str
    count: int
    last: str
    text: str
    through: tuple = ()
    rows: list = field(default_factory=list)


@dataclass
class Standing:
    """How a row with no verdict stands. way: "proof", "often" or "" (not accepted); `short` says in words what each way lacks;
    `but_for` the owner's own claims left to look at; `faults` what stands against it; `taken_back` whether it was, or but for the
    faults would be, accepted; `by_owner` whether the owner took it back."""
    way: str = ""
    but_for: dict = field(default_factory=dict)
    owner: dict = field(default_factory=dict)    # every claim only the owner can settle, however the row stands (1.334.0)
    claims: int = 0                 # claims a machine settles
    state: str = NONE               # its claims' state
    short: dict = field(default_factory=dict)
    faults: list = field(default_factory=list)
    taken_back: bool = False
    by_owner: bool = False
    steady: object = None
    mod: str = ""
    version: str = ""
    last: str = ""

    def text(self):
        """The sentence the test list carries."""
        made = f" ({self.mod} {self.version})" if self.mod and self.version else ""
        s = self.steady
        count = f"{s.notes:,} notes, {s.days} day{'' if s.days == 1 else 's'}"
        said = f"{self.claims} of {self.claims} claims; {count}" if self.way == PROOF else f"{count}, no fault noted"
        left = f"; {self.left_words()} left for the owner" if self.but_for else ""
        return f"**{WAY_WORDS[self.way]}, {testpass.day(self.last)}{made}: {said}{left}.**"

    @property
    def looks(self):
        """What is left that keeps an accepted row on the owner's list: a look, a sound or a feel, never wording alone (1.338.0)."""
        return {claim: kind for claim, kind in self.but_for.items() if kind != WORDS}

    def left_words(self):
        """"its look and sound": what only the owner can settle."""
        return "its " + " and ".join(sorted(set(self.but_for.values())))

    def written_in(self, cell):
        """Whether the cell says this already: accepted the same way, with the same left for the owner, on a version no fault has
        touched since."""
        found = _WRITTEN.search(cell)
        if not found or found.group(1) != WAY_WORDS[self.way]:
            return False
        left = _LEFT.search(testpass.ACCEPTED_MARK.search(cell).group(0))
        if (left.group(1) if left else "") != (self.left_words() if self.but_for else ""):
            return False
        version = testpass.version_tuple(found.group(3) or "")
        return not any(f.mod == found.group(2) and version and version <= (testpass.version_tuple(f.version) or ()) for f in self.faults)


def _newest_fault_of(group):
    notes = [pair for buckets in group.parts.values() if "fault" in buckets for pair in buckets["fault"].newest]
    return max(notes, key=lambda pair: pair[0])[1] if notes else None


def _said(note):
    figures = ", ".join(f"{k} {v:g}" for k, v in sorted(note.values.items()))
    return " ".join(x for x in (note.key, f"[{note.variant}]" if note.variant else "", note.detail, f"({figures})" if figures else "") if x)


def _faults(row, tally, versions, orders, errors, findings):
    """Everything that stands against the row from a version its words still count, oldest first."""
    found = []
    for (mod, version, _), group in tally.groups.items():
        note = _newest_fault_of(group)
        if note is not None:
            found.append(Fault("failed" if note.failed else "figure", mod, version, note.time, _said(note)))
    found += [Fault("order", o.mod, o.version, o.time, f"{o.rule}: {o.detail}") for o in orders if o.row == row.id]
    found += [Fault("check", "", "", n["time"], f"{n['key']}: {n['detail']}") for n in findings if n["row"] == row.id]
    found += [Fault("error", e.mod, e.version, e.last, f"{e.method}: {e.text}") for e in errors if row.id in e.rows]
    return sorted((f for f in found if not testpass.is_stale(f.mod, f.version, versions)), key=lambda f: (f.time, f.kind, f.text))


def _began(group):
    return min((b.first for buckets in group.parts.values() for name, b in buckets.items() if name == "good"), default="")


def _ended(group):
    return max((b.last for buckets in group.parts.values() for name, b in buckets.items() if name == "good"), default="")


def _after(faults, tally):
    """A test for check_row: whether a group of notes still counts. After a fault, only notes from a newer version of the same mod do.
    A fault that names no version, or a mod that notes nothing for this row, is answered by time: what began after it."""
    writers = {mod for mod, _, _ in tally.groups}

    def keep(key, group):
        mod, version = key[0], testpass.version_tuple(key[1])
        for fault in faults:
            if fault.mod in writers and fault.mod != mod:
                if _ended(group) <= fault.time:      # another mod's, or this one's under a former name: only what went on after it
                    return False
                continue
            since = testpass.version_tuple(fault.version)
            newer = version > since if fault.mod == mod and since and version else _began(group) > fault.time
            if not newer:
                return False
        return True
    return keep


def _answered(faults, tally, keep):
    """Whether each mod a fault came from has itself been seen working since: another mod's notes never answer for it."""
    writers = {mod for mod, _, _ in tally.groups}
    proven = {key[0] for key, group in tally.groups.items() if _began(group) and keep(key, group)}
    return all(fault.mod in proven for fault in faults if fault.mod in writers)


def _clean_short(sessions, mods, versions, faults, shown):
    """What the claim "nothing red" lacks: enough sessions noted since the row's version, and since any fault, of every mod it is about."""
    short = []
    for mod in sorted(mods):
        since = max([versions.get(mod, ())] + [testpass.version_tuple(f.version) or () for f in faults if f.mod == mod])
        fresh = [b for (m, v, _), b in sessions.items() if m == mod and (testpass.version_tuple(v) or ()) >= versions.get(mod, ())
                 and (not any(f.mod == mod for f in faults) or (testpass.version_tuple(v) or ()) > since)]
        count, days = sum(b.count for b in fresh), len(set().union(*(b.days for b in fresh)))
        if count < shown["notes"] or days < shown["days"]:
            short.append(f"{count} of {shown['notes']} sessions of {mod} watched for errors, on {days} of {shown['days']} days")
    return short if mods else ["no mod's sessions to watch"]


def _judge(row, tally, versions, claims, faults, bar, shown, sessions, stopped=""):
    """(way, what each way lacks, the RowCheck of the notes that still count, its Steadiness) with these faults standing."""
    keep = _after(faults, tally)
    check = testpass.check_row(tally, versions, keep)
    if not check.seen_parts:
        return "", {PROOF: ["no note that counts"], OFTEN: ["no note that counts"]}, check, None
    steady = testpass.steadiness(check, bar)
    common = list(steady.short)
    if not _answered(faults, tally, keep):
        common.append("not seen working since a fault")
    state = claims_state(row, claims)
    proof, often = list(common), list(common)
    if state != CHECKED:
        proof.append(CLAIM_WORDS[state])
    else:
        proof += [f"{name}: nothing shows it yet" for name in claims.needs]
        for part in check.parts:
            if part.good < shown["notes"] or len(part.days) < shown["days"]:
                proof.append(f"{part.name}: shown {part.good} of {shown['notes']} times, on {len(part.days)} of {shown['days']} days")
        if claims.clean:
            mods = {key[0] for key, group in tally.groups.items()
                    if _began(group) and keep(key, group) and not testpass.is_stale(key[0], key[1], versions)}
            proof += _clean_short(sessions, mods, versions, faults, shown)
    if stopped and WAY_WORDS[OFTEN] not in (row.cells[-1] if row.cells else ""):
        often.append(stopped)
    if state == CHANGED:
        often.append(CLAIM_WORDS[CHANGED])
    elif state == NONE:
        word = LOOK.search(passes(row))
        if word:
            often.append(f"may ask for your eyes or ears (\"{word.group(0)}\"): its claims wait to be read")
    elif set(claims.owner.values()) - {WORDS}:
        often.append("asks for your own " + " and ".join(sorted(set(claims.owner.values()) - {WORDS})))
    return (PROOF if not proof else OFTEN if not often else ""), {PROOF: proof, OFTEN: often}, check, steady


def standing(row, tally, versions, claims, faults, bar, shown, sessions, taken_back=False, stopped=""):
    """How one row with no verdict stands (Standing). <stopped> says why no more rows are accepted as seen often, when none are."""
    way, short, check, steady = _judge(row, tally, versions, claims, faults, bar, shown, sessions, stopped)
    found = Standing(way, short=short, faults=faults, steady=steady, state=claims_state(row, claims), by_owner=taken_back)
    if claims is not None:
        found.claims = len(tally.parts) + len(claims.clean) + len(claims.needs)
        found.owner = dict(claims.owner)
    if taken_back:
        found.way = ""
        return found
    if way:
        found.but_for = dict(claims.owner) if claims is not None else {}
        last = max(check.sightings, key=lambda s: s.last)
        found.mod, found.version, found.last = last.mod, last.version, last.last
    elif faults:
        cell = row.cells[-1] if row.cells else ""
        found.taken_back = bool(testpass.ACCEPTED_MARK.search(cell)
                                or _judge(row, tally, versions, claims, [], bar, shown, sessions, stopped)[0])
    return found


def own_errors(tally, methods):
    """A mod's own errors, newest first, each with the rows whose code it came through. <methods> is asked once, and only when there
    is an error."""
    if tally is None or not tally.groups:
        return []
    rows_of = methods() if methods else {}
    found = []
    for (mod, version, method), bucket in tally.groups.items():
        note = bucket.newest[-1][1]
        rows = {r for name in (method, *note.through) for r in rows_of.get(name, ())}
        found.append(OwnError(mod, version, method, bucket.count, bucket.last, note.detail, note.through, sorted(rows, key=_row_order)))
    return sorted(found, key=lambda e: (e.last, e.mod, e.method), reverse=True)


def _row_order(row):
    return (0, int(row), "") if row.isdigit() else (1, 0, row)


def _spotted(row, evidence, noes):
    """A fault for each row the owner said no to in the spot check that was accepted on a note this row is accepted on too. It names no
    version, so a version first seen after the no answers it."""
    from .testpass_spot import same_note
    found = []
    for no in noes:
        key = same_note(evidence.mapping, row.id, no.row) if no.row != row.id else ""
        if key:
            found.append(Fault("spot", "", "", no.time, f"the owner said no to row {no.row} in the spot check, accepted on the same note ({key})"))
    return found


def stand(evidence, tallied, shown, methods=None, findings=()):
    """Works out every row's Standing into the evidence, and the errors no row's code explains."""
    errors = own_errors(tallied.watch.get("errors"), methods)
    sessions = tallied.watch["sessions"].groups if "sessions" in tallied.watch else {}
    evidence.errors = [e for e in errors if not e.rows]
    noes = evidence.spot.noes(evidence.taken_back) if evidence.spot else []
    stopped = evidence.spot.stopped_words() if evidence.spot and evidence.spot.stopped else ""
    for row in evidence.rows:
        tally = tallied.rows.get(row.id)
        if tally is None or row.id in evidence.verdicts or testpass.has_owners_word(row):
            continue                                 # the owner's word, in part or whole, always stands over this
        versions = evidence.versions[row.line]
        faults = _faults(row, tally, versions, evidence.order, errors, findings) + _spotted(row, evidence, noes)
        back = row.id in evidence.taken_back or "**Taken back: the owner" in (row.cells[-1] if row.cells else "")
        evidence.standing[row.line] = standing(row, tally, versions, evidence.claims.get(row.id), faults, evidence.bar, shown, sessions, back,
                                               stopped)
