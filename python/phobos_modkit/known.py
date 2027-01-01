"""Statements: what two records say together about one thing (1.394.0). Game-free.

phobos-companion docs/joined-statements.md. A statement joins two records that neither could say alone, and says how sure the join is:

- **exact**: both sides hold the same key (a commit, a version of a known product, a method's full name);
- **time**: the nearest thing before or after. It says what came first, never what did it;
- **name**: words matched;
- **unknown**: a key is missing on one side. It says why, and is never left out or given as "none".

This module holds the statement's shape and the choice of the one line; `known_rows`, `known_versions`, `known_faults` and `known_mods`
make the joins for each kind of thing, and hold no facts of their own.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import re

EXACT, BY_TIME, BY_NAME, CANT_TELL = "exact", "time", "name", "unknown"
SURE_WORDS = {EXACT: "", BY_TIME: "by time", BY_NAME: "by name", CANT_TELL: "can't tell"}
# What a statement asks of the reader: nothing, a look, good news, or something that may be wrong.
PLAIN, LOOK, GOOD, WARN = "plain", "look", "good", "warn"


@dataclass
class Statement:
    """One joined statement. `id` is its number in the design (JS7); `kind` names it for a window with words of its own, which fills them
    from `values`; `words` are this kit's own, for a reader that does not know the kind. `source` says which records it came from, `read`
    when they were read, `to` where it leads: [{kind, ...}]."""
    id: str
    kind: str
    words: str
    values: dict = field(default_factory=dict)
    sure: str = EXACT
    source: str = ""
    read: str = ""
    to: list = field(default_factory=list)
    tone: str = PLAIN
    line: bool = False

    def data(self):
        return {"id": self.id, "kind": self.kind, "words": self.words, "values": self.values, "sure": self.sure, "source": self.source,
                "read": self.read, "to": self.to, "tone": self.tone, "line": self.line}

    def short(self):
        """The one line of a page of them, without where it came from: that is in the full account of the one thing."""
        return {"id": self.id, "kind": self.kind, "words": self.words, "values": self.values, "sure": self.sure, "tone": self.tone}


def cant_tell(identity, kind, why, source="", read="", to=()):
    """A join that could not be made, with the reason in words."""
    return Statement(identity, kind, f"Can't tell: {why}", {"why": why}, CANT_TELL, source, read, list(to))


def choose_line(statements, order):
    """Marks the statement whose kind comes first in `order` as the one line, and returns it; None when none of them is worth one."""
    for kind in order:
        for statement in statements:
            if statement.kind == kind:
                statement.line = True
                return statement
    return None


def iso(moment=None):
    return (moment or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")


def moment(text):
    """An ISO time as an aware datetime, or None. A time with no zone is this computer's own."""
    try:
        found = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return found if found.tzinfo else found.astimezone()


def version_text(version):
    return ".".join(str(n) for n in version) if isinstance(version, tuple) else str(version)


def plural(count, one, many=None):
    return f"{count:,} {one if count == 1 else many or one + 's'}"


def listed(words, most=3):
    """"a, b and c", or "a, b, c and 4 more"."""
    words = list(words)
    if len(words) > most:
        return ", ".join(words[:most]) + f" and {len(words) - most:,} more"
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + f" and {words[-1]}" if words else ""


_ROWS = re.compile(r"\brows? ((?:\d+(?:(?: to |-| and |, (?:and )?)(?=\d))?)+)", re.IGNORECASE)


def rows_named(text):
    """The test rows a changelog entry names ("row 980", "rows 4071 to 4075", "rows 12, 14 and 15"), in the order it names them."""
    found = []
    for match in _ROWS.finditer(text or ""):
        said = match.group(1)
        for part in re.split(r", (?:and )?| and ", said):
            ends = re.split(r" to |-", part)
            first, last = ends[0].strip(), ends[-1].strip()
            if first.isdigit() and last.isdigit() and 0 <= int(last) - int(first) <= 200:
                found += [str(n) for n in range(int(first), int(last) + 1)]
    return list(dict.fromkeys(found))
