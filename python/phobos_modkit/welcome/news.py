"""A changelog as in-game news (1.244.0; docs/welcome-kit.md): one page per Workshop upload, the same versions the upload's
change note carries, and a page for what the next upload will carry.

Reads the Phobos changelog form (`## [1.2.0] - 2026-11-08 - Draft`) and Keep a Changelog's (`## [1.2.0] - 2026-11-08`), so another
modder's changelog works as it is. Each page:

- merges its versions' sections in the shared order (Added, Changed, Fixed, Balance, Dependencies, Save compatibility,
  Compatibility and limits; any other heading after them, as first met), newest version first, a line repeated word for word kept
  once;
- keeps each entry's opening paragraphs, but not the sentence that says nothing changed in the settings, wherever it stands in a
  line, and a "Needs <mod> <version>." sentence only from the newest version that has one for that mod (1.256.3);
- keeps a For modders section apart, for its own tab, with any item marked "(for modders)" after its bold opening or starting
  "For modders:", under its own section's heading;
- takes as its headline the bold opening of the newest version's first Added item, else its first Changed item, else its first
  Fixed item, looking further back in the page when the newest has none.

Text is kept as Markdown's own small subset: **bold** stays, a link becomes its words, backticks go. Game-free.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re

VERSION = r"\d+(?:\.\d+){1,3}"
HEADING = re.compile(r"^## \[(" + VERSION + r")\](?:\s+-\s+(\d{4}-\d{2}-\d{2}))?(?:\s+-\s+(Draft|Released))?\s*$")
UNRELEASED = re.compile(r"^## \[Unreleased\]", re.IGNORECASE)
HISTORY = re.compile(r"^## [^\[].* history$")
ORDER = ("Added", "Changed", "Fixed", "Balance", "Dependencies", "Save compatibility", "Compatibility and limits")
MODDERS = frozenset({"for modders"})
QUIET = frozenset({"No setting is new or changed."})
# A sentence ends at a full stop, question or exclamation mark before a space, so a version's own dots stay inside it.
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
NEEDS = re.compile(r"^Needs (.+?) v?" + VERSION + r"\.$")
HEADLINE_FROM = ("Added", "Changed", "Fixed")
ARCHIVE = "archive"
BOLD_OPENING = re.compile(r"^\*\*(.+?)\*\*")


class NewsError(ValueError):
    pass


def version_key(version):
    """A version as a tuple of numbers: 1.10.0 comes after 1.9.0."""
    return tuple(int(part) for part in version.split("."))


def plain(text):
    """One line in the kept subset: a link as its words, no backticks, spaces tidied."""
    text = re.sub(r"\[([^\]\n]+)\]\(([^)\n]+)\)", r"\1", text)
    return re.sub(r"\s+", " ", text.replace("`", "")).strip()


def _lines(body):
    """A body's lines as Markdown reads them: a wrapped paragraph or bullet joined into one line."""
    lines = []
    for line in body.splitlines():
        previous = lines[-1] if lines else ""
        if line.strip() and line.startswith((" ", "\t")) and previous.startswith("- "):
            lines[-1] = previous + " " + line.strip()
        elif line.strip() and not line.startswith(("- ", "#", " ", "\t")) and previous and not previous.startswith(("- ", "#")):
            lines[-1] = previous + " " + line.strip()
        else:
            lines.append(line.rstrip())
    return lines


@dataclass(frozen=True)
class Entry:
    """One version's entry: its opening paragraphs and its sections, each a heading and its items, as written."""
    version: str
    date: str
    opening: tuple
    sections: tuple   # ((heading, (item, ...)), ...)


def entries(text):
    """Every version's entry, in the order written. Raises NewsError on a heading that is not a version's."""
    found, current, body, seen = [], None, [], set()

    def finish():
        if not current:
            return
        opening, sections, heading = [], [], None
        for line in _lines("\n".join(body)):
            if line.startswith("### "):
                heading = plain(line[4:])
                sections.append((heading, []))
            elif line.strip():
                item = plain(line[2:] if line.startswith("- ") else line)
                (sections[-1][1] if heading else opening).append(item)
        found.append(Entry(current[0], current[1] or "", tuple(opening),
                           tuple((h, tuple(items)) for h, items in sections if items)))

    for line in text.splitlines():
        if line.startswith("## "):
            finish()
            current, body = None, []
            if UNRELEASED.match(line):
                continue
            if HISTORY.fullmatch(line) and found:
                break
            match = HEADING.fullmatch(line)
            if not match:
                raise NewsError(f"Not a version's heading: {line}")
            if match[1] in seen:
                raise NewsError(f"The version {match[1]} has two entries")
            seen.add(match[1])
            current = match.groups()
        elif current:
            body.append(line)
    finish()
    return found


@dataclass
class Page:
    """One page of news: an upload's versions, or the next upload's (pending)."""
    version: str                       # the upload's version, or the current one: the page's name
    date: str
    major: bool
    pending: bool
    versions: list = field(default_factory=list)      # newest first
    opening: list = field(default_factory=list)
    sections: list = field(default_factory=list)      # [(heading, [items])], in the shared order
    modders: list = field(default_factory=list)       # [(heading, [items])]
    headline: str = ""

    def as_data(self):
        return {"version": self.version, "date": self.date, "major": self.major, "pending": self.pending,
                "versions": self.versions, "headline": self.headline, "opening": self.opening,
                "sections": [{"heading": h, "items": i} for h, i in self.sections],
                "modders": [{"heading": h, "items": i} for h, i in self.modders]}


MODDER_ITEM = re.compile(r"^(?:\*\*[^*]+\*\*\s*\(for modders\)|\(?for modders\)?\s*:)", re.IGNORECASE)


def for_modders(item):
    """Whether an item in another section is marked as for modders: "**Opening** (for modders): ..." or "For modders: ..."."""
    return bool(MODDER_ITEM.match(item))


def added_since(text, day):
    """The Added items, not for modders, of every version dated after day (an ISO date) or not dated: what a mod's first steps
    may not have caught up with (1.247.0). [(version, item), ...], in the order written. A version dated day itself is taken as
    known, since the steps changed that day."""
    found = []
    for entry in entries(text):
        if entry.date and entry.date <= day:
            continue
        found.extend((entry.version, item) for item in dict(entry.sections).get("Added", ()) if not for_modders(item))
    return found


def _rank(heading):
    return ORDER.index(heading) if heading in ORDER else len(ORDER)


def headline_of(chosen):
    """The bold opening of the first Added, then Changed, then Fixed item not for modders, newest entry first; "" when none
    has one."""
    for entry in chosen:
        sections = dict(entry.sections)
        for heading in HEADLINE_FROM:
            for item in sections.get(heading, ()):
                match = None if for_modders(item) else BOLD_OPENING.match(item)
                if match:
                    return match[1].strip().rstrip(".:;,").strip()
    return ""


def _told(line, needed):
    """An opening line as a page tells it (1.256.3): without the sentence that says nothing changed in the settings, wherever in
    the line it stands, and with a "Needs <mod> <version>." sentence only the first time the page meets that mod, which is its
    newest version, since entries go newest first. needed: the mods met so far, added to. "" when nothing is left."""
    kept = []
    for sentence in SENTENCE_END.split(line.strip()):
        if not sentence or sentence in QUIET:
            continue
        need = NEEDS.match(sentence)
        if need:
            if need[1] in needed:
                continue
            needed.add(need[1])
        kept.append(sentence)
    return " ".join(kept)


def page(chosen, version, date, major, pending=False):
    """A page from entries (any order), newest first."""
    chosen = sorted(chosen, key=lambda e: version_key(e.version), reverse=True)
    result = Page(version, date or (chosen[0].date if chosen else ""), major, pending, [e.version for e in chosen])
    merged, modders, said, needed = {}, {}, set(), set()
    for entry in chosen:
        for line in entry.opening:
            line = _told(line, needed)
            if line and line not in said:
                said.add(line)
                result.opening.append(line)
        for heading, items in entry.sections:
            for item in items:
                target = modders if heading.lower() in MODDERS or for_modders(item) else merged
                kept = target.setdefault(heading, [])
                if item not in kept:
                    kept.append(item)
    first_met = list(merged)
    result.sections = sorted(merged.items(), key=lambda pair: (_rank(pair[0]), first_met.index(pair[0])))
    result.modders = list(modders.items())
    result.headline = headline_of(chosen)
    return result


def pages(text, uploads=(), current=None):
    """Every page of a changelog's news, oldest first.

    uploads: the versions sent to the Workshop, each a dict with "version", and optionally "date" and "news" ("archive": it
    never opens by itself). The first upload's page holds its own version alone, as Steam's first change note does; each later
    one the versions after the upload before it, up to its own; a pending page holds
    those after the last upload, up to current. With no uploads, every version is its own page. Pages that would hold no entry
    are left out. Every page opens by itself unless its upload says archive.
    """
    found = entries(text)
    if current:
        found = [e for e in found if version_key(e.version) <= version_key(current)]
    if not uploads:
        return [page([e], e.version, e.date, True) for e in sorted(found, key=lambda e: version_key(e.version))]
    history, known = [], set()
    for upload in sorted(uploads, key=lambda u: version_key(u["version"])):
        if upload["version"] not in known:
            known.add(upload["version"])
            history.append(upload)
    result, after = [], None
    for upload in history:
        top = version_key(upload["version"])
        # The first upload carries its own version alone, as its Steam change note does (steam-publish's change_note).
        chosen = [e for e in found if (version_key(e.version) > after if after else version_key(e.version) == top)
                  and version_key(e.version) <= top]
        if chosen:
            result.append(page(chosen, upload["version"], upload.get("date", ""), upload.get("news") != ARCHIVE))
        after = top
    waiting = [e for e in found if after is None or version_key(e.version) > after]
    if waiting:
        newest = max(waiting, key=lambda e: version_key(e.version))
        result.append(page(waiting, current or newest.version, "", True, pending=True))
    return result
