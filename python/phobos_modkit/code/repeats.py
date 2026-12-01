"""The repeat finder: blocks of code that are the same shape apart from names and values, and those that have drifted apart.
Game-free; it only reads, and never fails a gate.

The owner's card of 1 Dec 2026, after a day of merging repeated rules in phobos-rimworld's mods into single shared places: find
the next ones by tool, not by reading. How:

1. Each file is reduced to its **lines of code** (blank lines, lines of brackets alone, `using`, `namespace` and preprocessor lines
   left out), each to its **shape**: comments and literals blanked by the language's own blanker, then every name a `$`, every
   number, `true` and `false` a `0`, every string a `"`; the language's keywords and punctuation kept. Each line also keeps a
   hash of its **text** (comments and strings out, spaces collapsed: a string is a key, a label or a message, each copy's
   own), and whether it names a declaration (a class, a method). This per-file
   work is cached in the kit's cache, keyed by each file's size and time.
2. Every run of `min_lines` lines (a window) is hashed, unless it is slight (under MIN_TOKENS tokens) or a list (fewer than half
   its lines differ in shape from each other: fields, Scribe calls, registrations). Windows with the same hash in two or more
   places are the seeds.
3. Each seed grows backward and forward while every place still matches, to the largest block: a **family**.
4. Two families in the same files, one just after the other in each with at most GAP differing lines between, are one family.
5. Within a family, lines whose text differs between members are its differences; a line naming each member's own declaration
   (its class, its method) is a name, not a difference. A family with no difference is a **copy**; one with a few (at most a
   quarter of its lines, and at least one) has **drifted**: the same rule, changed in one place; the rest share a **shape**.

A family is ranked by roughly how many lines a shared version would save: its lines times its members less one.
"""
from __future__ import annotations

from array import array
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass, field
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import sqlite3

from .. import __version__
from .. import cache as derived
from . import languages, scan

CONFIG = Path("config") / "code-repeats.json"
CACHE_FOLDER = "code-repeats"
FORMAT = "1"
# Agent defaults (1 Dec 2026), chosen on phobos-rimworld's src: smaller blocks were mostly lists, larger ones missed real copies.
MIN_LINES = 6          # lines of code in the smallest block reported
MIN_TOKENS = 40        # tokens in the smallest block: six one-word lines are no repeat worth a shared version
MIN_SAME = 0.1         # a shape family is shown only when at least this share of its lines reads the same in every member
GAP = 3                # lines that may differ between two matching parts of one family
DRIFT_SHARE = 0.25     # a family with differences on at most this share of its lines (and at least one) has drifted
SKIPPED_PARTS = {"obj", "bin", ".git", ".vs", "node_modules", "external", ".local", "target", "dist", "__pycache__"}
_BRACKETS = frozenset("{}()[];,")
_TYPE_KINDS = ("class", "struct", "interface", "enum", "record", "delegate")


class RepeatsError(ValueError):
    """A file or a request the finder cannot use; the words say why."""


# ---------------------------------------------------------------- one file

def _hash(text):
    return int.from_bytes(hashlib.blake2b(text.encode("utf-8"), digest_size=8).digest(), "little", signed=True)


@dataclass
class File:
    path: str              # relative to the root, forward slashes
    numbers: array         # the line number of each line of code
    shapes: array          # each line's shape, hashed
    texts: array           # each line's text, hashed
    tokens: array          # each line's tokens, counted
    heads: array           # 1 where the line names a declaration, else 0


def read_file(path, text, language):
    """A file's lines of code, in order."""
    blanked = language.blank(text).split("\n")
    named = language.heads(text, blanked) if language.heads else set()
    found = File(path, array("i"), array("q"), array("q"), array("H"), array("b"))
    keywords, values = language.keywords, language.values
    for number, code in enumerate(blanked, 1):
        if not code.strip() or language.skipped.match(code):
            continue
        shape = []
        for token in language.token.findall(code):
            first = token[0]
            if first.isalpha() or first == "_":
                shape.append(token if token in keywords else "0" if token in values else "$")
            elif first.isdigit():
                shape.append("0")
            elif first in "\"'":
                shape.append(first)
            elif first in "$@" and len(token) == 1:
                continue                                  # a literal's prefix, or a verbatim name's
            else:
                shape.append(token)
        if not shape or all(token in _BRACKETS for token in shape):
            continue
        found.numbers.append(number)
        found.shapes.append(_hash(" ".join(shape)))
        found.texts.append(_hash(" ".join(code.split())))     # strings are each copy's own: blanked here too
        found.tokens.append(min(len(shape), 65535))
        found.heads.append(1 if number in named else 0)
    return found


# ---------------------------------------------------------------- the files, through the cache

def source_files(root: Path, include=(), exclude=()):
    """Every file a language row reads under root (or under each folder of `include`), skipping build and private folders and
    paths matching an `exclude` glob, as sorted relative paths."""
    root = Path(root)
    tops = [root / folder for folder in include] or [root]
    found = set()
    for top in tops:
        if top.is_file():
            found.add(top.relative_to(root).as_posix())
            continue
        if not top.is_dir():
            raise RepeatsError(f"no folder at {top}")
        for folder, folders, names in os.walk(top):
            folders[:] = sorted(f for f in folders if f not in SKIPPED_PARTS and not f.startswith("."))
            for name in names:
                if languages.for_path(name):
                    found.add((Path(folder) / name).relative_to(root).as_posix())
    return sorted(p for p in found if not any(matches(p, pattern) for pattern in exclude))


def matches(relative, pattern):
    """Whether a relative path matches a glob, or lies under a folder named by one (a path, or a bare folder name)."""
    pattern = pattern.replace("\\", "/").strip("/")
    return (relative == pattern or relative.startswith(pattern + "/") or fnmatch.fnmatchcase(relative, pattern)
            or fnmatch.fnmatchcase(relative, "*/" + pattern) or pattern in relative.split("/")[:-1])


def cache_path(cache, root):
    key = hashlib.sha256(str(Path(root).resolve()).lower().encode()).hexdigest()[:10]
    return Path(cache) / f"{Path(root).resolve().name[:60] or 'root'}-{key}.sqlite"


_COLUMNS = ("numbers", "shapes", "texts", "tokens", "heads")
_KINDS = ("i", "q", "q", "H", "b")
_SCHEMA = f"CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, size INTEGER, mtime_ns INTEGER, {', '.join(c + ' BLOB' for c in _COLUMNS)})"


def _reader_digest():
    """A hash of the cache's table and of the code that reads a file, so a changed reader reads every file again."""
    digest = hashlib.sha256(_SCHEMA.encode())
    for module in (Path(__file__), Path(languages.__file__), Path(scan.__file__)):
        digest.update(module.read_bytes())
    return digest.hexdigest()[:derived.DIGEST_LENGTH]


def _unpack(kind, blob):
    values = array(kind)
    values.frombytes(blob)
    return values


def read_files(root: Path, paths, cache: Path | None):
    """Each file's lines of code, from the cache where its size and time match, else read now. Returns (files, read now)."""
    root = Path(root)
    if cache is None:
        return [_fresh(root, relative) for relative in paths], len(paths)
    stamps = {}
    for relative in paths:
        info = (root / relative).stat()
        stamps[relative] = (info.st_size, info.st_mtime_ns)
    target = cache_path(cache, root)
    target.parent.mkdir(parents=True, exist_ok=True)
    expected = {"format": FORMAT, "kit_version": __version__, "root": str(root.resolve()),
                "schema_sha": _reader_digest()}
    with derived.one_builder(target, RepeatsError, wait_s=5 * 60, stale_s=10 * 60):
        if not derived.is_current(target, expected):
            derived.remove(target)
        with closing(sqlite3.connect(target, timeout=30)) as conn:
            conn.execute(_SCHEMA)
            derived.write_meta(conn, expected)
            kept = {row[0]: row[1:] for row in conn.execute(f"SELECT path, size, mtime_ns, {', '.join(_COLUMNS)} FROM files")}
            files, fresh = [], []
            for relative in paths:
                row = kept.get(relative)
                if row and (row[0], row[1]) == stamps[relative]:
                    files.append(File(relative, *(_unpack(kind, blob) for kind, blob in zip(_KINDS, row[2:]))))
                else:
                    found = _fresh(root, relative)
                    files.append(found)
                    fresh.append((relative, *stamps[relative], *(getattr(found, c).tobytes() for c in _COLUMNS)))
            # Rows of files read by another run's --include stay; only files gone from the disk are let go.
            gone = sorted(p for p in kept if p not in stamps and not (root / p).is_file())
            if fresh or gone:
                conn.executemany(f"INSERT OR REPLACE INTO files VALUES ({', '.join('?' * (3 + len(_COLUMNS)))})", fresh)
                conn.executemany("DELETE FROM files WHERE path = ?", [(p,) for p in gone])
                conn.commit()
    return files, len(fresh)


def _fresh(root, relative):
    text = (Path(root) / relative).read_text(encoding="utf-8", errors="replace")
    return read_file(relative, text, languages.for_path(relative))


# ---------------------------------------------------------------- families

@dataclass
class Member:
    file: int              # index into the files
    start: int             # first line of code, by its index among the file's lines of code
    end: int               # last, inclusive
    parts: list = field(default_factory=list)    # (start, end) of each matching part; more than one across a gap


@dataclass
class Family:
    members: list
    lines: int                                  # lines of code in the smallest member
    shape: str = ""                             # a short key for the family's shape: what an accepted entry may name
    kind: str = "shape"                         # copy, drift or shape
    same: float = 0.0                           # share of its lines whose text is the same in every member (names count)
    differing: list = field(default_factory=list)   # each difference: per member, its line indexes (a list, maybe empty)
    why: str | None = None                      # the reason it was accepted, when it was

    @property
    def saving(self):
        return self.lines * (len(self.members) - 1)


def _windows(files, size):
    """For each file, the hash of every run of `size` lines of code (None where the run is too slight, or a list)."""
    found = []
    variety = max(3, (size + 1) // 2)
    for item in files:
        shapes, tokens = item.shapes, item.tokens
        count = len(shapes) - size + 1
        hashes = [None] * max(count, 0)
        if count > 0:
            total = sum(tokens[:size])
            for i in range(count):
                if i:
                    total += tokens[i + size - 1] - tokens[i - 1]
                if total >= MIN_TOKENS:
                    run = tuple(shapes[i:i + size])
                    if len(set(run)) >= variety:
                        hashes[i] = hash(run)
        found.append(hashes)
    return found


def _seeds(windows, size):
    groups = defaultdict(list)
    for index, hashes in enumerate(windows):
        for i, value in enumerate(hashes):
            if value is not None:
                groups[value].append((index, i))
    for places in groups.values():
        if len(places) < 2:
            continue
        kept = []
        for place in places:                          # a run overlapping the last kept one in the same file is the same run
            if kept and kept[-1][0] == place[0] and place[1] - kept[-1][1] < size:
                continue
            kept.append(place)
        if len(kept) >= 2:
            yield kept


def _grow(windows, places):
    """How far every place's windows keep matching each other, backward and forward."""
    def same(step):
        value = None
        for index, i in places:
            j = i + step
            if j < 0 or j >= len(windows[index]) or windows[index][j] is None:
                return False
            if value is None:
                value = windows[index][j]
            elif windows[index][j] != value:
                return False
        return True
    back = 0
    while same(-back - 1):
        back += 1
    forward = 0
    while same(forward + 1):
        forward += 1
    return back, forward


def _overlaps(members):
    ordered = sorted(members, key=lambda m: (m.file, m.start))
    return any(a.file == b.file and b.start <= a.end + 1 for a, b in zip(ordered, ordered[1:]))


def families(files, size=MIN_LINES):
    """Every family of blocks at least `size` lines of code long, two parts within GAP lines joined."""
    windows = _windows(files, size)
    seen, found = set(), {}
    for places in _seeds(windows, size):
        if tuple(places) in seen:
            continue
        back, forward = _grow(windows, places)
        for step in range(-back, forward + 1):
            seen.add(tuple((index, i + step) for index, i in places))
        members = [Member(index, i - back, i + forward + size - 1) for index, i in places]
        if _overlaps(members):                        # one block running on into the next: a list, not two copies
            continue
        key = tuple((m.file, m.start, m.end) for m in members)
        found.setdefault(key, Family(members, back + forward + size))
    return _join(list(found.values()))


def _join(found):
    """Families in the same files, each member of one followed within GAP lines by the same member of the next, as one."""
    by_files = defaultdict(list)
    for family in found:
        family.members.sort(key=lambda m: (m.file, m.start))
        for member in family.members:
            member.parts = [(member.start, member.end)]
        by_files[tuple(m.file for m in family.members)].append(family)
    joined = []
    for group in by_files.values():
        group.sort(key=lambda f: f.members[0].start)
        used = set()
        for at, first in enumerate(group):
            if at in used:
                continue
            current = first
            for later in range(at + 1, len(group)):
                nxt = group[later]
                if later in used:
                    continue
                if nxt.members[0].start > current.members[0].end + GAP + 1:
                    break
                gaps = [b.start - a.end - 1 for a, b in zip(current.members, nxt.members)]
                if not (all(0 <= gap <= GAP for gap in gaps) and any(gaps)):
                    continue
                members = [Member(a.file, a.start, b.end, a.parts + b.parts) for a, b in zip(current.members, nxt.members)]
                if _overlaps(members):
                    continue
                used.add(later)
                current = Family(members, min(m.end - m.start + 1 for m in members))
            joined.append(current)
    return joined


def classify(family, files):
    """Sets a family's kind, its share of same text, its differences and its shape key."""
    first = files[family.members[0].file]
    shape = hashlib.blake2b(digest_size=6)
    for start, end in family.members[0].parts:
        shape.update(first.shapes[start:end + 1].tobytes() + b"|")
    family.shape = shape.hexdigest()
    rows, same, total = [], 0, 0
    parts = len(family.members[0].parts)
    for part in range(parts):
        spans = [m.parts[part] for m in family.members]
        for offset in range(spans[0][1] - spans[0][0] + 1):
            places = [(files[m.file], span[0] + offset) for m, span in zip(family.members, spans)]
            total += 1
            if len({item.texts[i] for item, i in places}) == 1 or all(item.heads[i] for item, i in places):
                same += 1
            else:
                rows.append([[i] for _, i in places])
        if part + 1 < parts:                          # the lines between two parts: one difference, whatever its lines
            rows.append([list(range(m.parts[part][1] + 1, m.parts[part + 1][0])) for m in family.members])
    family.same = same / total if total else 0.0
    family.differing = rows
    if not rows:
        family.kind = "copy"
    elif len(rows) <= max(1, int(total * DRIFT_SHARE)):
        family.kind = "drift"
    else:
        family.kind = "shape"


# ---------------------------------------------------------------- what the repository left on purpose

def load_config(root: Path, path: Path | None = None) -> dict:
    """The repository's file, or {} when it has none (the finder works without one)."""
    default = Path(root) / CONFIG
    path = Path(path) if path else default
    if not path.is_file():
        if path != default:
            raise RepeatsError(f"no file at {path}")
        return {}
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as fault:
        raise RepeatsError(f"{path.name} is not JSON: {fault}") from None
    for number, entry in enumerate(config.get("accepted", []), 1):
        if not isinstance(entry, dict) or not (entry.get("shape") or entry.get("files")):
            raise RepeatsError(f"accepted entry {number} names neither a \"shape\" nor \"files\"")
        if not str(entry.get("why", "")).strip():
            raise RepeatsError(f"accepted entry {number} ({entry.get('shape') or entry.get('files')}) has no \"why\"")
    return config


def accepts(entry, family, files):
    """Whether an accepted entry covers a family: its shape key starts with the entry's `shape`, and every member lies in one
    of the entry's `files` (globs, or folders); either may be left out, never both."""
    if entry.get("shape") and not family.shape.startswith(str(entry["shape"]).lower()):
        return False
    globs = entry.get("files") or []
    return all(any(matches(files[m.file].path, glob) for glob in globs) for m in family.members)


# ---------------------------------------------------------------- one run

@dataclass
class Run:
    files: list
    lines: int                # lines of code read
    families: list            # shown: not accepted, largest saving first
    accepted: list
    stale: list               # accepted entries that cover nothing now
    faint: int                # shape families below min_same, left out
    read_now: int
    size: int


def find(root: Path, config: dict, cache: Path | None, size=None, include=(), exclude=(), min_same=None):
    size = int(size or config.get("minLines", MIN_LINES))
    if size < 2:
        raise RepeatsError("--min-lines must be 2 or more")
    min_same = MIN_SAME if min_same is None else float(min_same)
    include = list(include) or list(config.get("include", []))
    exclude = list(exclude) + list(config.get("exclude", []))
    paths = source_files(root, include, exclude)
    files, read_now = read_files(root, paths, cache)
    found = families(files, size)
    for family in found:
        classify(family, files)
    found.sort(key=lambda f: (-f.saving, -f.lines, files[f.members[0].file].path, f.members[0].start))
    entries = config.get("accepted", [])
    used, kept, accepted, faint = set(), [], [], 0
    for family in found:
        entry = next((at for at, e in enumerate(entries) if accepts(e, family, files)), None)
        if entry is not None:
            family.why = entries[entry]["why"]
            accepted.append(family)
            used.add(entry)
        elif family.kind == "shape" and family.same < min_same:
            faint += 1
        else:
            kept.append(family)
    stale = [entry for at, entry in enumerate(entries) if at not in used]
    return Run(files, sum(len(f.numbers) for f in files), kept, accepted, stale, faint, read_now, size)


# ---------------------------------------------------------------- reading the members' text, for a report

class Texts:
    """The members' files as written (comments out) and their declarations, read once each, for the families a report shows."""

    def __init__(self, root):
        self.root = Path(root)
        self._lines, self._decls = {}, {}

    def lines(self, relative):
        if relative not in self._lines:
            text = (self.root / relative).read_text(encoding="utf-8", errors="replace")
            language = languages.for_path(relative)
            self._lines[relative] = language.uncommented(text).split("\n")
            self._decls[relative] = scan.declarations(text) if language.name == "csharp" else []
        return self._lines[relative]

    def line(self, relative, number):
        lines = self.lines(relative)
        return lines[number - 1].strip() if 0 < number <= len(lines) else ""

    def holder(self, relative, start, end=None):
        """The innermost declaration (not a namespace) holding the block from start to end, named Type.Member: the first
        member any of its lines lies in, else the type holding its first line; "" when none."""
        self.lines(relative)
        declared = [d for d in self._decls[relative] if d.kind != "namespace"]
        for line in range(start, (end or start) + 1):
            holding = [d for d in declared if d.start <= line <= d.end]
            if not holding:
                continue
            inner = min(holding, key=lambda d: d.end - d.start)
            if inner.kind in _TYPE_KINDS and line < (end or start):
                continue
            owner = inner.owner.rsplit(".", 1)[-1]
            return f"{owner}.{inner.name}" if owner and inner.kind not in _TYPE_KINDS else inner.name
        return ""
