"""The owner's small spot check on rows accepted without them (1.334.0): a few a week, drawn at random, and what a "no" does.

phobos-rimworld's slice ta-s5 (row TA7 of its docs/development/accepting-tests.md). An accepted row is a machine's word, so the owner
looks at a few: rows accepted as seen often first, being the weaker. A yes is their verdict and passes the row. A no takes it back, and

- **every row accepted on the same note is taken back with it**, until a version first seen after that no shows it working afresh;
- **the weaker way stops when it goes badly**: with `stop` or more "no" among the last `of` answers on rows seen often, no more rows are
  accepted that way until the owner was asked (the map's `spotCheck` then gets `since`, the day of their answer).

The answers are lines of the owner's verdicts file with `spot`, the way the row was accepted. The draw is worked out from the week and
the rows' numbers, so asking again in the same week gives the same rows, and nothing is kept.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib

from . import testpass
from .testpass_accept import OFTEN, PROOF

# Agent defaults, for the owner to revise, but for `week`, which they chose (card ta-spot-check, 23 Dec 2026).
SPOT = {"week": 3, "stop": 3, "of": 12}
YES, NO = "passed", testpass.TAKEN_BACK


def parse_spot(config):
    """How the spot check runs: the kit's default with the map's `spotCheck` over it, and `since`, a day the count starts afresh."""
    given = config.get("spotCheck")
    if given is None:
        return {**SPOT, "since": ""}
    since = given.get("since", "") if isinstance(given, dict) else None
    numbers = {k: v for k, v in given.items() if k != "since"} if isinstance(given, dict) else {}
    if since is None or set(numbers) - set(SPOT) or not _is_day(since) or not all(
            isinstance(v, int) and not isinstance(v, bool) and v >= 1 for v in numbers.values()):
        raise testpass.TestPassError(f"{testpass.CONFIG}: \"spotCheck\" is an object of " + ", ".join(SPOT)
                                     + ", whole numbers of at least 1, and \"since\", a day such as \"2027-01-04\"; found " + repr(given))
    return {**SPOT, **numbers, "since": since}


def _is_day(text):
    if text == "":
        return True
    try:
        return isinstance(text, str) and datetime.strptime(text, "%Y-%m-%d") is not None
    except ValueError:
        return False


@dataclass(frozen=True)
class Answer:
    """The owner's yes or no on one row of the spot check, and the way the row was accepted then."""
    row: str
    yes: bool
    way: str
    time: str


def read_answers(paths):
    """Every answer that still stands, oldest first: a later "cleared" takes one back."""
    found = {}
    for entry in sorted((e for path in paths for e in testpass._lines(path)[0]), key=lambda e: str(e.get("time") or "")):
        row, word, way, time = (str(entry.get(name) or "") for name in ("row", "verdict", "spot", "time"))
        if word == "cleared":
            found.pop(row, None)
        elif row and time and way in (PROOF, OFTEN) and word in (YES, NO):
            found[row] = Answer(row, word == YES, way, time)
    return sorted(found.values(), key=lambda a: (a.time, a.row))


@dataclass
class Spot:
    """How the spot check stands."""
    rules: dict = field(default_factory=lambda: {**SPOT, "since": ""})
    answers: list = field(default_factory=list)

    def recent(self):
        """The last answers on rows accepted as seen often that the stopping rule counts."""
        return [a for a in self.answers if a.way == OFTEN and a.time[:10] >= self.rules["since"]][-self.rules["of"]:]

    @property
    def stopped(self):
        return sum(not a.yes for a in self.recent()) >= self.rules["stop"]

    def stopped_words(self):
        recent = self.recent()
        return (f"the owner's spot check stopped this way: {sum(not a.yes for a in recent)} no among the last {len(recent)} rows seen "
                "often; they are asked before any more")

    def noes(self, taken_back):
        """The answers of no that still stand: the row's latest word is still that it is taken back."""
        return [a for a in self.answers if not a.yes and a.row in taken_back]


def same_note(mapping, row, other):
    """The key two rows were accepted on alike, or "": the same note, with the same case and detail."""
    def items(number):
        return {(i.key, i.variant, i.detail) for part in mapping.get(number, []) for i in part.items}
    return min((key for key, _, _ in items(row) & items(other)), default="")


def week_of(now):
    """The ISO week of a time, "2026-W52", in UTC."""
    year, week, _ = now.astimezone(timezone.utc).isocalendar()
    return f"{year}-W{week:02d}"


def _moment(text):
    try:
        found = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


def draw(evidence, now):
    """(the week, the rows to look at in it, how many were answered in it already). Rows accepted as seen often come first; a row that
    waits for a look of the owner's anyway is not drawn, nor one already answered. One whose wording alone is left is drawn like any
    other (1.338.0): its wording waits last, so without the draw nobody might ever check it."""
    spot, week = evidence.spot, week_of(now)
    done = sum(1 for a in spot.answers if (at := _moment(a.time)) is not None and week_of(at) == week)
    answered = {a.row for a in spot.answers}
    open_rows = []
    for row in evidence.rows:
        accepted = evidence.accepted(row)
        if accepted is not None and not accepted.looks and row.id not in answered:
            chance = hashlib.sha256(f"{week} {row.id}".encode("utf-8")).hexdigest()
            open_rows.append((accepted.way != OFTEN, chance, row.id))
    return week, [row for _, _, row in sorted(open_rows)[:max(0, spot.rules["week"] - done)]], done


def data(evidence, now):
    """The spot check for a program: this week's rows, and whether the weaker way has stopped."""
    week, rows, done = draw(evidence, now)
    recent = evidence.spot.recent()
    return {"week": week, "a_week": evidence.spot.rules["week"], "rows": rows, "answered": done,
            "recent": {"asked": len(recent), "no": sum(not a.yes for a in recent), "of": evidence.spot.rules["of"],
                       "stop": evidence.spot.rules["stop"]},
            "stopped": evidence.spot.stopped}
