"""What licence an author's own words name: a licence file, a README, a mod's description or its public page (1.308.0).

Game-free, and never a guess. A licence is **named** only when the words say it of the whole work: a line that is nothing but the
licence's name, or a sentence such as "This mod is licensed under ...". Words that name one for the art or the sounds alone, name
two, or speak of a licence without naming one the kit knows are kept with their state, for a person to read. This is a reader of
words, not legal advice.

    named    one known licence, said of the whole work
    terms    one known licence, with terms the author added beside it, or a file whose full text was not checked: read them
    part     a licence named for a part of the work, or not said of what
    unclear  words about a licence that name none the kit knows, or places that name different ones
    none     every place was read, and none says anything about a licence
    unread   a place could not be read, so "none" cannot be said
"""
from __future__ import annotations

from dataclasses import dataclass
import re

NAMED, TERMS, PART, UNCLEAR, NONE, UNREAD = "named", "terms", "part", "unclear", "none", "unread"
WORDS_KEPT = 240            # characters of the author's words kept in a register
MIT_LENGTH = 1300           # the MIT licence's own text, with a copyright line: anything longer has something added
TEXT_ENDINGS = ("", ".md", ".txt", ".rst")
LICENCE_FILE = re.compile(r"(licen[cs]es?|copying|unlicense)([-_. ].*)?$", re.I)
README_FILE = re.compile(r"readme([-_. ].*)?$", re.I)

CC_ADDRESS = re.compile(r"creativecommons\.org/licenses/(by(?:-nc)?(?:-sa|-nd)?)/(\d\.\d)", re.I)
CC_ZERO = re.compile(r"creativecommons\.org/publicdomain/zero/1\.0|\bCC0\b|\bCC[- ]Zero\b", re.I)
CC_SHORT = re.compile(r"\b(?:CC|Creative Commons)[- ](BY(?:-NC)?(?:-SA|-ND)?)(?:[- ]v?(\d\.\d))?(?![\w-])", re.I)
CC_LONG = re.compile(r"\bAttribution((?:\s*-\s*|\s+)Non-?Commercial)?((?:\s*-\s*|\s+)(?:Share-?Alike|No-?Deriv(?:ative)?s?))?"
                     r"\s+v?(\d\.\d)", re.I)
OTHERS = (
    ("LGPL-{}", re.compile(r"\b(?:LGPL|(?:GNU )?Lesser General Public Licen[cs]e)[-, ]*(?:v(?:ersion)?\s*)?(\d(?:\.\d)?)", re.I)),
    ("AGPL-{}", re.compile(r"\b(?:AGPL|(?:GNU )?Affero General Public Licen[cs]e)[-, ]*(?:v(?:ersion)?\s*)?(\d(?:\.\d)?)", re.I)),
    ("GPL-{}", re.compile(r"(?<!Lesser )(?<!Affero )\b(?:GPL|(?:GNU )?General Public Licen[cs]e)[-, ]*(?:v(?:ersion)?\s*)?(\d(?:\.\d)?)", re.I)),
    ("Apache-{}", re.compile(r"\bApache(?: Licen[cs]e)?[-, ]*(?:v(?:ersion)?\s*)?(\d\.\d)", re.I)),
    ("MPL-{}", re.compile(r"\b(?:MPL|Mozilla Public Licen[cs]e)[-, ]*(?:v(?:ersion)?\s*)?(\d\.\d)", re.I)),
    ("MIT", re.compile(r"\bMIT\b")),
    ("Unlicense", re.compile(r"\bThe Unlicense\b|\bunlicense\.org", re.I)),
    ("WTFPL", re.compile(r"\bWTFPL\b")),
)
# Words that speak of a licence, though they may name none. Chinese ones too: many RimWorld authors write in it.
SPEAKS = re.compile(r"licen[cs]\w*|\b[LA]?GPL|\bMPL\b|\bCC[- ]BY\b|copyright|\(c\) ?\d{4}|©|all rights reserved|public domain|creative ?commons|redistribut\w*"
                    r"|permission (?:to|from|is|of)|full permission|without (?:\w+ ){0,3}permission"
                    r"|(?:do not|don't|may not|not allowed to|please don't) (?:re-?upload|copy|reuse|re-?distribute|repost)"
                    r"|free to (?:use|modify|copy|reuse|re-?use|fork|adapt)"
                    r"|许可|許可|授权|授權|版权|版權|转载|轉載", re.I)
ADDED = re.compile(r"prohibit\w*|forbid\w*|must not|may not|may only|not allowed|do not|don't|except\b|as long as|provided that"
                   r"|without (?:\w+ ){0,3}permission|禁止", re.I)
PARTS = re.compile(r"\b(?:assets?|art|artworks?|textures?|sprites?|sounds?|audio|music|icons?|fonts?|images?|pictures?|models?"
                   r"|translations?|code|parts?|some|contents?)\b", re.I)
WHOLE = re.compile(r"^\W*(?:(?:this|the|our|my) (?:\w+ )?(?:mod|work|project|repository|framework)\b"
                   r"|(?:it is |it's )?(?:licen[cs]ed|released|distributed|available) under\b|MIT[- ]licen[cs]ed\b|open source under\b)", re.I)
# What a line may hold beside a licence's name and still say nothing else.
FILLER = re.compile(r"creative ?commons|international|public|licen[cs]ed?|under|the|this|is|a|an|terms|of|version|v?\d\.\d|spdx|identifier", re.I)
ONE_OF = re.compile(r"\bOR\b|\beither\b")
# BBCode's own tags go before Markdown's links: Steam's "[url=...](CC BY-NC-ND 4.0)[/url]" is one of the first, not the second.
MARKS = ((re.compile(r"!\[[^\]]*\]\([^)]*\)|\[img\].*?\[/img\]|<!--.*?-->", re.I | re.S), " "),
         (re.compile(r"\[url=[^\]]*\]|\[/?(?:url|b|i|u|h[1-6]|list|olist|\*|quote|code|table|tr|td|th|hr|strike|spoiler|noparse)\]", re.I), " "),
         (re.compile(r"\[([^\]]*)\]\((?:[^)]*)\)"), r"\1"),
         (re.compile(r"<[^>]+>|https?://\S+|[*_`#>|]+", re.I), " "))


@dataclass
class Reading:
    """What one place says: its state, the licence it names ("" for none) and the author's words."""
    place: str
    state: str
    licence: str = ""
    words: str = ""


def names(text):
    """The licences a text names, as SPDX writes them, in a stable order. One without its version is not named here."""
    found = {f"CC-{kind.upper()}-{version}" for kind, version in CC_ADDRESS.findall(text)}
    found |= {f"CC-{kind.upper()}-{version}" for kind, version in CC_SHORT.findall(text) if version}
    for commercial, kind, version in CC_LONG.findall(text):
        end = "-SA" if "share" in kind.lower() else "-ND" if kind else ""
        found.add(f"CC-BY{'-NC' if commercial else ''}{end}-{version}")
    if CC_ZERO.search(text):
        found.add("CC0-1.0")
    for name, pattern in OTHERS:
        for match in pattern.finditer(text):
            version = match.group(1) if match.groups() else ""
            found.add(name.format(version if "." in version else version + ".0") if version else name)
    return sorted(found)


def plain(line):
    """A line without Markdown, BBCode, tags, pictures and addresses."""
    for pattern, instead in MARKS:
        line = pattern.sub(instead, line)
    return " ".join(line.split())


def _only_a_name(line):
    """Whether a line says a licence's name and nothing else. A licence known only by its address counts when nothing is left."""
    left = plain(line)
    for pattern in (CC_LONG, CC_SHORT, CC_ZERO, *(p for _, p in OTHERS)):
        left = pattern.sub(" ", left)
    return not re.search(r"\w", FILLER.sub(" ", left))


def _sentences(line):
    return [s for s in re.split(r"(?<=[^\d\W])[.;!](?=\s|$)|(?<=\d)[.;!](?=\s+[A-Z]|\s*$)", line) if s.strip()]


def _quote(text):
    text = plain(text) or " ".join(text.split())
    return text if len(text) <= WORDS_KEPT else text[:WORDS_KEPT - 3].rstrip() + "..."


def read_prose(text, place):
    """What a README, a description or a public page says of the whole work's licence."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    whole, part, loose = [], [], []            # (licence, line number); (licences, line number); line number
    for at, line in enumerate(lines):
        named = names(line)
        # MIT is also a university, and a word in a list: it counts only beside words about licences, or alone on its line.
        if named == ["MIT"] and not (SPEAKS.search(line) or _only_a_name(line)):
            named = []
        if not named:
            if SPEAKS.search(line):
                loose.append(at)
            continue
        if len(named) == 1 and _only_a_name(line):
            before = lines[at - 1] if at else ""
            credit = PARTS.search(plain(before)) and "://" in before and not names(before)
            (part.append((named, at)) if credit else whole.append((named[0], at)))
            continue
        said = [s for s in _sentences(line) if names(s)]
        if len(named) == 1 and all(WHOLE.search(plain(s)) and not PARTS.search(_after_subject(plain(s))) for s in said):
            whole.append((named[0], at))
        else:
            part.append((named, at))
    if whole:
        licences = sorted({licence for licence, _ in whole})
        at = whole[0][1]
        if len(licences) > 1:
            return Reading(place, UNCLEAR, "", _quote(" / ".join(lines[n] for _, n in whole)))
        other = [n for named, n in part if named != licences]
        added = [n for _, n in whole if ADDED.search(plain(lines[n]))]
        added += [n + 1 for _, n in whole if n + 1 < len(lines) and ADDED.search(plain(lines[n + 1]))]
        added += [n for n in loose if ADDED.search(plain(lines[n]))]
        if other or added:
            return Reading(place, TERMS, licences[0], _quote(" / ".join(lines[n] for n in sorted({at, *other, *added}))))
        return Reading(place, NAMED, licences[0], _quote(lines[at]))
    if part:
        licences = sorted({licence for named, _ in part for licence in named})
        return Reading(place, PART, licences[0] if len(licences) == 1 else "", _quote(" / ".join(lines[n] for _, n in part)))
    if loose:
        return Reading(place, UNCLEAR, "", _quote(" / ".join(lines[n] for n in loose)))
    return Reading(place, NONE)


def _after_subject(sentence):
    """The words between the subject and the licence are where a part would be named ("the mod's original assets are ...")."""
    return re.split(r"\b(?:licen[cs]ed|released|distributed|available|used|falls?)\b", sentence, maxsplit=1, flags=re.I)[0]


def read_file(text, place, whole=True):
    """What a licence file says. `whole` is false for one lying deeper in the work, which covers only what is beside it.

    Only MIT's text is short enough to know unchanged by its length; any other known licence is given with "read its terms",
    as an author may have added some at its foot (Vanilla Expanded Framework's file does)."""
    lines = [line for line in (text or "").splitlines() if line.strip()]
    if not lines:
        return Reading(place, UNCLEAR, "", "an empty licence file")
    head = " ".join(lines[:4])
    found = names(" ".join(head.split()))
    body = " ".join((text or "").split())
    granted = "Permission is hereby granted, free of charge" in body
    if not found and granted and "The above copyright notice and this permission notice shall be included" in body:
        found = ["MIT"]
    words = _quote(head)
    if len(found) != 1 or ONE_OF.search(head):
        return Reading(place, UNCLEAR if whole else PART, "", words)
    if not whole:
        return Reading(place, PART, found[0], words)
    unchanged = found == ["MIT"] and granted and len(body) <= MIT_LENGTH
    return Reading(place, NAMED if unchanged else TERMS, found[0], words)


def settle(readings, unread=()):
    """One answer from every place read, the first place first. `unread` names places that could not be read."""
    said = [r for r in readings if r.state in (NAMED, TERMS)]
    licences = {r.licence for r in said}
    if len(licences) > 1:
        return Reading(", ".join(r.place for r in said), UNCLEAR, "",
                       _quote("the places differ: " + "; ".join(f"{r.place} says {r.licence}" for r in said)))
    if said:
        # Words with terms added win over a bare name elsewhere: the terms still hold.
        added = [r for r in said if r.state == TERMS]
        return added[0] if added else said[0]
    for state in (PART, UNCLEAR):
        for reading in readings:
            if reading.state == state:
                return reading
    if unread:
        return Reading(", ".join(unread), UNREAD)
    return Reading("", NONE)


def shown(row):
    """A register row's licence for a table: by hand, then GitHub's, then the author's own words, and where."""
    by_hand = (row.get("notes") or {}).get("licence")
    if by_hand:
        return f"{by_hand} (found by hand)"
    detected = row.get("licence") or ""
    if detected not in ("", "NOASSERTION"):
        return detected
    read = row.get("licence_read") or {}
    state, licence, place = read.get("state"), read.get("licence") or "", read.get("place") or ""
    if state == NAMED:
        return f"{licence} ({place})"
    if state == TERMS:
        return f"{licence}, read its terms ({place})"
    if state == PART:
        return f"read it: {licence or 'more than one'}, perhaps for a part ({place})"
    if state == UNCLEAR:
        return f"read it ({place})"
    if state == NONE:
        return "none found"
    if row.get("missing"):
        return "not known"
    return f"not all read yet ({place})" if state == UNREAD else "not read yet"
