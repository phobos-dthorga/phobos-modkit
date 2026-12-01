"""The languages the code guards and the repeat finder read, by file suffix. Game-free.

Each language is a row: how to blank its comments and literals (so a word in a comment never counts), how to blank its comments
alone (for a guard that must see a string), how to split a line into tokens, and which words are its own (kept as they are when a
line is reduced to its shape). C# is the first row, read by the code scanner's blanker (`scan.blank`).

**A next language needs one row here**: its suffixes, a blanker that keeps every newline (so line numbers hold), a comment-only
blanker, and its keywords; optionally a reader of the lines that name a declaration, so the repeat finder can tell two copies
that differ only in their own names from a copy that changed. Lua, for Project Zomboid, would take its blanker from
`connections.lua`, which already blanks Lua's comments and strings, and a list of Lua's 22 keywords.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Callable

from . import scan


@dataclass(frozen=True)
class Language:
    name: str
    suffixes: tuple
    blank: Callable[[str], str]          # comments and literals' insides to spaces; newlines kept
    uncommented: Callable[[str], str]    # comments alone to spaces; literals kept; newlines kept
    keywords: frozenset                  # kept as themselves in a line's shape
    values: frozenset                    # words that are literal values (true, false): a shape's 0
    token: re.Pattern                    # one token of blanked text: a word, a number, a literal, or one character
    skipped: re.Pattern                  # a line that is no code of its own (a using, a namespace, a preprocessor line)
    heads: Callable | None = None        # (text, blanked lines) -> the line numbers naming a declaration (a class, a method)


CSHARP_KEYWORDS = frozenset("""
abstract as base bool break byte case catch char checked class const continue decimal default delegate do double else enum
event explicit extern finally fixed float for foreach goto if implicit in int interface internal is lock long namespace new
null object operator out override params private protected public readonly ref return sbyte sealed short sizeof stackalloc
static string struct switch this throw try typeof uint ulong unchecked unsafe ushort using virtual void volatile while
var get set init add remove value yield async await when where nameof record required dynamic not and or with
""".split())


_NAMING = frozenset({"class", "struct", "interface", "enum", "record", "delegate", "method", "constructor"})


def _csharp_heads(text, blanked):
    """The lines where the code scanner finds a type, a method or a constructor named: the line holding its name, after any
    attributes. Fields and properties are left out: a list of them differing in name is a list, not one copy renamed."""
    found = set()
    for declaration in scan.declarations(text):
        if declaration.kind not in _NAMING:
            continue
        name = re.escape(declaration.name.split()[-1].lstrip("~"))
        word = re.compile(r"(?<![\w@])" + name + r"(?!\w)")
        for number in range(declaration.start, min(declaration.end, declaration.start + 8) + 1):
            if number <= len(blanked) and word.search(blanked[number - 1]):
                found.add(number)
                break
    return found


CSHARP = Language(
    name="csharp",
    suffixes=(".cs",),
    blank=scan.blank,
    uncommented=scan.uncommented,
    keywords=CSHARP_KEYWORDS,
    values=frozenset({"true", "false"}),
    # After blanking a string is its quotes around spaces ("   "), a character literal likewise; $ and @ prefixes are their own
    # tokens and are dropped from a shape.
    token=re.compile(r"[A-Za-z_]\w*|\d[\w.]*|\"[ ]*\"|'[ ]*'|=>|[-+*/%&|^!=<>?]=|&&|\|\||\?\?|\+\+|--|::|\S"),
    skipped=re.compile(r"^\s*(?:#|using\s+[\w.=\s]+;|namespace\b|global\s+using\b|extern\s+alias\b)"),
    heads=_csharp_heads,
)

LANGUAGES = {CSHARP.name: CSHARP}
_BY_SUFFIX = {suffix: language for language in LANGUAGES.values() for suffix in language.suffixes}
SUFFIXES = tuple(sorted(_BY_SUFFIX))


def for_path(path) -> Language | None:
    """The language a file is read as, by its suffix; None when no row reads it."""
    return _BY_SUFFIX.get(Path(path).suffix.lower())
