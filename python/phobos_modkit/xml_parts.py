"""What fills a large XML file, by size: its named parts and its paths a level at a time (1.225.0; D'thorga Companion's
"What fills this save", the owner's choice of 6 Dec 2026). Game-free: it reads any xml-index census (`element_path`, with
`bytes` since 1.225.0), and a game names its parts in a data file of its own.

A path's bytes hold its children's, so the paths of one level add up to no more than the one above them. Parts take their
bytes in the order the data file lists them, so a broad part listed last ("the rest of the map") gets only what earlier parts
left, and each byte counts once.

A part in a game's data file is {"name", "paths": [patterns], "whose", "about"}. Patterns match whole paths from the root:
`*` is one part of a path and `**` any number of parts, as in xml-index's schemas.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from . import sizes
from .report import Ref, Section, Table

# Open the one part below while it holds this share of its parent or more, so the first level shown is one with a choice.
OPEN_PAST = 0.95


class PartsError(RuntimeError):
    pass


@dataclass(frozen=True)
class Part:
    name: str
    paths: tuple
    whose: str = ""
    about: str = ""


def load_parts(path):
    """The named parts in a game's data file ({"format": 1, "parts": [...]})."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("format") != 1:
        raise PartsError(f"{Path(path).name}: unknown format {data.get('format')!r}")
    return [Part(p["name"], tuple(p["paths"]), p.get("whose", ""), p.get("about", "")) for p in data["parts"]]


def has_bytes(conn):
    """True when the index measures its paths in bytes (xml-index 1.225.0 or newer)."""
    return any(row[1] == "bytes" for row in conn.execute("PRAGMA table_info(element_path)"))


def total(conn):
    """The root element's bytes: the whole file but its declaration."""
    row = conn.execute("SELECT bytes FROM element_path WHERE depth = 1 ORDER BY bytes DESC LIMIT 1").fetchone()
    return row[0] if row else 0


def matches(pattern, path):
    """True when the pattern matches the whole path."""
    want = [p for p in pattern.strip("/").split("/") if p]
    have = path.split("/")

    def go(i, j):
        if i == len(want):
            return j == len(have)
        if want[i] == "**":
            return any(go(i + 1, k) for k in range(j, len(have) + 1))
        return j < len(have) and want[i] in ("*", have[j]) and go(i + 1, j + 1)
    return go(0, 0)


def _ancestors(path):
    """Every path above this one: a/b/c gives a and a/b."""
    parts = path.split("/")
    return ["/".join(parts[:i]) for i in range(1, len(parts))]


def named(conn, parts):
    """[(part, bytes, how many or None, [paths])], biggest first: how many is None for a part named by exact paths (a container such
    as the world's people), where a count of one says nothing. Parts take their bytes in the data file's order: a part listed
    earlier keeps what it took, and a later part whose path holds it gets the rest (storage filters first, then the rest of
    the things on the maps). Each byte counts once."""
    rows = conn.execute("SELECT path, count, bytes FROM element_path ORDER BY depth, path").fetchall()
    taken = {}                                       # path -> bytes, of what every part took so far
    out = []
    for part in parts:
        mine = {}
        for path, count, size in rows:
            if path in taken or any(a in taken or a in mine for a in _ancestors(path)):
                continue
            if any(matches(p, path) for p in part.paths):
                mine[path] = (count, size)
        if not mine:
            continue
        held = [t for t in taken if any(a in mine for a in _ancestors(t))]
        size = sum(b for _, b in mine.values()) - sum(taken[t] for t in held)
        for t in held:
            del taken[t]
        taken.update({m: b for m, (_, b) in mine.items()})
        many = sum(c for c, _ in mine.values()) if any("*" in p for p in part.paths) else None
        out.append((part, size, many, list(mine)))
    return sorted(out, key=lambda f: (-f[1], f[0].name))


def opened_under(conn, under=""):
    """The path to list the children of: `under` itself, or, when none is given, the root opened while one child holds nearly
    all of it (savegame, then savegame/game). Raises PartsError when `under` is not a path in the file."""
    if under:
        row = conn.execute("SELECT id FROM element_path WHERE path = ?", (under.strip("/"),)).fetchone()
        if row is None:
            raise PartsError(f"No part of the file is at {under}.")
        return under.strip("/")
    row = conn.execute("SELECT id, path, bytes FROM element_path WHERE depth = 1 ORDER BY bytes DESC LIMIT 1").fetchone()
    if row is None:
        return ""
    pid, path, size = row
    while True:
        child = conn.execute("SELECT id, path, bytes FROM element_path WHERE parent_id = ? ORDER BY bytes DESC LIMIT 1",
                             (pid,)).fetchone()
        if child is None or not size or child[2] < OPEN_PAST * size:
            return path
        pid, path, size = child


def level(conn, under):
    """[(name, path, how many, bytes)] directly below `under`, biggest first."""
    row = conn.execute("SELECT id FROM element_path WHERE path = ?", (under,)).fetchone()
    if row is None:
        return []
    return conn.execute("""SELECT name, path, count, bytes FROM element_path WHERE parent_id = ?
                           ORDER BY bytes DESC, path""", (row[0],)).fetchall()


def sections(conn, parts, under="", top=30, file_word="file"):
    """(the whole file's bytes, the two sections, the path listed): the named parts with the rest, and one level of paths.
    `file_word` is what the game calls the file ("save")."""
    whole = total(conn)
    found = named(conn, parts)
    rest = whole - sum(f[1] for f in found)
    rows = [(part.name, part.whose, part.about) for part, *_ in found] + [("Everything else", "", "")]
    numbers = [f[1] for f in found] + [rest]
    shown = list(zip(rows, numbers, [f[2] for f in found] + [None]))
    size_cells = sizes.column([n for _, n, _ in shown])
    table = Table(["Part", "Size", f"Share of the {file_word}", "How many", "Whose", "What it is"],
                  [(name, size_cells[i], sizes.share(n, whole), "" if count is None else f"{count:,}", whose, about)
                   for i, ((name, whose, about), n, count) in enumerate(shown)],
                  refs=[{0: Ref("place", f[3][0])} for f in found] + [{}])
    opened = opened_under(conn, under)
    below = level(conn, opened)
    cells = sizes.column([b for *_, b in below[:top]])
    tree = Table(["Part", "Size", f"Share of the {file_word}", "How many", "Path"],
                 [(name, cells[i], sizes.share(size, whole), f"{count:,}", path)
                  for i, (name, path, count, size) in enumerate(below[:top])],
                 len(below), refs=[{0: Ref("place", path)} for _, path, _, _ in below[:top]])
    return whole, [Section(f"What fills this {file_word}", [table]),
                   Section(f"Inside {opened or 'the ' + file_word}, a level at a time", [tree])], opened


def require_bytes(conn):
    if not has_bytes(conn):
        raise PartsError("This index has no sizes: it was made by an older tool kit. Index the file again (--rebuild).")
