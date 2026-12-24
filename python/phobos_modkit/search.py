"""Search, overview first: full-text indexes of what the tools read, built ahead, and answers while a person types (1.214.0).

Game-free. A *source* is one kind of thing the tools can read for a game (its data files as mods change them, a save, the log, the
mods' settings), with a stamp of what it was built from and the rows it yields. Each source's rows go into one SQLite file in the
kit's cache (`search/<game>-<source>.sqlite`), with the kit's `meta` table of provenance (`cache.py`), built under
`cache.one_builder` so two runs never build one file at once, and rebuilt when the stamp changes. The file holds two full-text
tables over the same rows (SQLite's FTS5, in Python's own sqlite3):

- `words`, tokenised `unicode61` (diacritics removed): **Whole words**. A name's parts count as words too (`ChunkGranite` holds
  `Chunk` and `Granite`), through a hidden column of its parts.
- `letters`, tokenised `trigram`: **Any letters**, three at least.

Answers rank with bm25, a name before a label before a description (`WEIGHTS`), and in Any letters whole words first. Asking never
builds and never reads a raw file: it reads the indexes as they stand, and each says how old it is. `build` brings them up to date,
ahead of the typing (D'thorga Companion asks it when Search opens).

A person's words may carry filters, borrowed from the RimWorld mod Needle (ZIPender) where they fit: `mod:` (the mod, or one
that changes it), `kind:`, `in:` (a source), `id:` (a package ID or Workshop number) and `def:` (a data type, such as a Def type). A value with
spaces goes in double quotes. What a match opens is a `target`, a small dict saying what it is (`def`, `save`, `log`, `file`), never
a page: the program that shows it decides where it goes.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import time
from typing import Callable, Iterable

from . import __version__
from . import cache as derived
from .query import like

CACHE_FOLDER = "search"
INDEX_FORMAT = "2"          # 2 (1.335.0): each entry has its mod's Workshop number
# Sources, in the order an overview lists them; each a `Source` id. A game adapter gives the ones it can read.
DATA, SAVE, LOG, SETTINGS, RECORDINGS = "data", "save", "log", "settings", "recordings"
SOURCE_IDS = (DATA, SAVE, LOG, SETTINGS, RECORDINGS)
WORDS, LETTERS = "words", "letters"
MODES = (WORDS, LETTERS)
FILTER_KEYS = ("mod", "kind", "in", "id", "def")
# bm25's weights for the indexed columns, in their order: name, its parts, label, description (agent default: names first).
WEIGHTS = (10.0, 6.0, 4.0, 1.0)
MIN_LETTERS = 3                 # the trigram index matches three letters at least
MAX_WORDS_LENGTH = 300          # what a person may type, as a check here as well as in the program
GROUPS_LISTED = 30              # groups an overview lists per source, biggest first; the rest are counted
PER_PAGE = (25, 50, 100)
SNIPPET = 200                   # characters of a description shown around its first match
BATCH = 2000
NO_GROUP = ""                   # a row no mod or repository is known for

SCHEMA = """
CREATE TABLE entry (id INTEGER PRIMARY KEY, grp TEXT NOT NULL, mods TEXT NOT NULL, package TEXT NOT NULL,
                    workshop TEXT NOT NULL, kind TEXT NOT NULL,
                    def_type TEXT NOT NULL, name TEXT NOT NULL, parts TEXT NOT NULL, label TEXT NOT NULL,
                    description TEXT NOT NULL, target TEXT NOT NULL);
CREATE INDEX entry__grp ON entry (grp);
CREATE VIRTUAL TABLE words USING fts5(name, parts, label, description, content='entry', content_rowid='id',
                                      tokenize='unicode61 remove_diacritics 2');
CREATE VIRTUAL TABLE letters USING fts5(name, parts, label, description, content='entry', content_rowid='id',
                                        tokenize='trigram remove_diacritics 1');
"""


class SearchError(ValueError):
    """A request refused, with the reason in words."""


class Missing(Exception):
    """A source this game's tools cannot read now, or at all: the message says why, in words a person can read."""


@dataclass
class Entry:
    """One thing a search can find."""
    name: str
    label: str = ""
    description: str = ""
    group: str = NO_GROUP           # the mod (or repository) it belongs to
    mods: tuple = ()                # other mods that change it, for `mod:`
    package: str = ""               # the group's package ID, for `id:`
    kind: str = ""                  # what sort of thing it is, in the source's words
    def_type: str = ""              # its data type, for `def:`
    target: dict = field(default_factory=dict)
    workshop: str = ""              # the group's Workshop number, for `id:` too (1.335.0)


@dataclass
class Source:
    """One source for one game. `stamp()` gives the provenance a current index carries, or raises Missing; `rows(progress)`
    yields its Entries."""
    id: str
    title: str
    built_from: str
    stamp: Callable[[], dict] = None
    rows: Callable[..., Iterable[Entry]] = None
    missing: str = ""               # set when the game's tools have no such source at all
    context: str = "play"


def unavailable(source_id, title, reason):
    """A source the game's tools lack, said in words."""
    return Source(source_id, title, "", missing=reason)


# ---- Words and filters ----

TOKEN = re.compile(r'(?P<key>[A-Za-z]+):(?:"(?P<quoted_value>[^"]*)"|(?P<value>\S+))|"(?P<phrase>[^"]*)"|(?P<word>\S+)')
PART = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+|[^\W\d_]+", re.UNICODE)


@dataclass
class Query:
    words: str
    mode: str
    terms: list
    filters: dict
    dropped: list = field(default_factory=list)     # terms too short for Any letters

    @property
    def short(self):
        """Nothing to look for: no term long enough and no filter."""
        return not self.terms and not self.filters


def parse(words, mode=WORDS):
    """The person's words as terms and filters. A `key:` this search does not know is an ordinary word."""
    if not isinstance(words, str):
        raise SearchError("the words must be text")
    if "\n" in words or "\r" in words or "\0" in words:
        raise SearchError("keep the words to one line")
    if len(words) > MAX_WORDS_LENGTH:
        raise SearchError(f"keep the words under {MAX_WORDS_LENGTH} characters")
    if mode not in MODES:
        raise SearchError(f"the mode is {' or '.join(MODES)}")
    terms, filters, dropped = [], {}, []
    for found in TOKEN.finditer(words):
        key = (found.group("key") or "").lower()
        if key:
            value = found.group("quoted_value") if found.group("quoted_value") is not None else found.group("value")
            if key in FILTER_KEYS:
                if value.strip():
                    filters[key] = value.strip()
                continue
            text = found.group(0)
        else:
            text = found.group("phrase") if found.group("phrase") is not None else found.group("word")
        text = " ".join(text.split())
        if not text:
            continue
        if mode == LETTERS and len(text) < MIN_LETTERS:
            dropped.append(text)
            continue
        terms.append(text)
    return Query(words, mode, terms, filters, dropped)


def name_parts(text):
    """A name's words, its parts of mixed case split apart: `ChunkGranite` gives `Chunk Granite`, `HTTPServer` `HTTP Server`."""
    return " ".join(PART.findall(text or ""))


def _fts(terms):
    """An FTS5 expression: every term must match; each is quoted, so nothing in it is read as syntax."""
    return " ".join('"' + term.replace('"', '""') + '"' for term in terms)


def _word_spans(text):
    """(start, end) of every word in text, a name's parts included."""
    spans = []
    for word in re.finditer(r"[^\W_]+", text):
        spans.append((word.start(), word.end()))
        for part in PART.finditer(word.group(0)):
            if part.end() - part.start() < word.end() - word.start():
                spans.append((word.start() + part.start(), word.start() + part.end()))
    return spans


def marks(text, terms, mode):
    """Where the terms stand in text, as [[start, end], ...] in order: the program shows the words in place from these."""
    if not text or not terms:
        return []
    folded = text.casefold()
    found = set()
    if mode == LETTERS:
        for term in terms:
            needle = term.casefold()
            start = folded.find(needle)
            while needle and start >= 0:
                found.add((start, start + len(needle)))
                start = folded.find(needle, start + 1)
    else:
        words = {word for term in terms for word in re.findall(r"[^\W_]+", term.casefold())}
        for start, end in _word_spans(text):
            if folded[start:end] in words:
                found.add((start, end))
    merged = []
    for start, end in sorted(found):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def snippet(text, terms, mode, width=SNIPPET):
    """(a piece of text around its first match, its marks): the whole text when it is short."""
    text = " ".join((text or "").split())
    if len(text) <= width:
        return text, marks(text, terms, mode)
    found = marks(text, terms, mode)
    start = max(0, (found[0][0] if found else 0) - width // 4)
    piece = text[start:start + width]
    lead = "… " if start else ""
    tail = " …" if start + width < len(text) else ""
    shown = lead + piece + tail
    return shown, marks(shown, terms, mode)


# ---- Indexes ----

def index_path(cache, game, source_id):
    return Path(cache) / f"{_plain(game)}-{source_id}.sqlite"


def _plain(text):
    return re.sub(r"[^a-z0-9-]+", "-", str(text or "any").lower()).strip("-") or "any"


def provenance(source):
    """The meta keys a current index of this source carries; raises Missing when the source cannot be read now."""
    if source.missing:
        raise Missing(source.missing)
    return {"index_format": INDEX_FORMAT, "kit_version": __version__, "source": source.id,
            **{key: str(value) for key, value in source.stamp().items()}}


def build(source, target, expected, progress=None, now=None):
    """Writes the source's rows into a new index at target; returns (entries, seconds)."""
    progress = progress or (lambda *a, **k: None)
    started = time.monotonic()
    temporary = target.with_suffix(".building")
    derived.remove(temporary)
    count = 0
    with closing(sqlite3.connect(temporary)) as conn:
        conn.executescript(SCHEMA)
        batch = []
        for entry in source.rows(progress):
            batch.append(_row(entry))
            if len(batch) >= BATCH:
                count += _insert(conn, batch)
                batch = []
                progress(detail=f"  {count:,} read")
        count += _insert(conn, batch)
        progress(f"Indexing {source.title.lower()}: {count:,} things")
        conn.execute("INSERT INTO words(words) VALUES ('rebuild')")
        conn.execute("INSERT INTO letters(letters) VALUES ('rebuild')")
        seconds = time.monotonic() - started
        derived.write_meta(conn, {**expected, "entries": count, "built_seconds": f"{seconds:.2f}",
                                  "built_at": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
                                  "title": source.title})
        conn.commit()
    derived.remove(target)
    temporary.replace(target)
    return count, seconds


def _row(entry):
    return (entry.group or NO_GROUP, "; ".join(m for m in entry.mods if m), entry.package or "", entry.workshop or "",
            entry.kind or "", entry.def_type or "", entry.name or "", name_parts(entry.name), entry.label or "", entry.description or "",
            json.dumps(entry.target or {}, ensure_ascii=False, sort_keys=True))


def _insert(conn, batch):
    conn.executemany("INSERT INTO entry (grp, mods, package, workshop, kind, def_type, name, parts, label, description, "
                     "target) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", batch)
    return len(batch)


def ensure(source, cache, game, rebuild=False, progress=None):
    """{"state": "reused" | "built", "entries", "seconds"}: the source's index, built only when missing or stale. Raises Missing."""
    expected = provenance(source)
    target = index_path(cache, game, source.id)
    if not rebuild and derived.is_current(target, expected):
        return {"state": "reused", **_built(target)}
    target.parent.mkdir(parents=True, exist_ok=True)
    with derived.one_builder(target, SearchError):
        if not rebuild and derived.is_current(target, expected):
            return {"state": "reused", **_built(target)}
        entries, seconds = build(source, target, expected, progress)
    return {"state": "built", "entries": entries, "seconds": round(seconds, 2), **_built(target)}


def _built(target):
    meta = derived.read_meta(target)
    return {"entries": int(meta.get("entries") or 0), "builtAt": meta.get("built_at"),
            "builtSeconds": float(meta.get("built_seconds") or 0)}


def state(source, cache, game):
    """What a person needs to know of one source: whether it can be read, whether its index is there and current, how old."""
    found = {"id": source.id, "title": source.title, "builtFrom": source.built_from, "context": source.context}
    target = index_path(cache, game, source.id)
    meta = derived.read_meta(target)
    if source.missing:
        return {**found, "available": False, "reason": source.missing, "built": False}
    found.update(available=True, built=bool(meta), **(_built(target) if meta else {}))
    try:
        expected = provenance(source)
    except Missing as why:
        return {**found, "available": False, "reason": str(why)}
    found["current"] = bool(meta) and all(meta.get(k) == str(v) for k, v in expected.items())
    return found


# ---- Asking ----

class Asked:
    """One question to one source's index: the WHERE clause and its parameters, for overview, group and every match."""

    def __init__(self, query):
        self.query = query
        self.table = LETTERS if query.mode == LETTERS else WORDS
        self.expression = _fts(query.terms) if query.terms else None
        self.filters, self.filter_params = [], []
        for key, column in (("kind", "e.kind"), ("def", "e.def_type")):
            if key in query.filters:
                self.filters.append(f"{column} LIKE ? ESCAPE '\\'")
                self.filter_params.append(like(f"*{query.filters[key]}*"))
        if "id" in query.filters:
            self.filters.append("(e.package LIKE ? ESCAPE '\\' OR e.workshop = ?)")
            self.filter_params += [like(f"*{query.filters['id']}*"), query.filters["id"]]
        if "mod" in query.filters:
            self.filters.append("(e.grp LIKE ? ESCAPE '\\' OR e.mods LIKE ? ESCAPE '\\')")
            self.filter_params += [like(f"*{query.filters['mod']}*")] * 2

    @staticmethod
    def _where(clauses):
        return (" WHERE " + " AND ".join(clauses)) if clauses else ""

    @property
    def where(self):
        """The WHERE clause over `entry e` alone (for counting), with `params`."""
        terms = [f"e.id IN (SELECT rowid FROM {self.table} WHERE {self.table} MATCH ?)"] if self.expression else []
        return self._where(terms + self.filters)

    @property
    def params(self):
        return ([self.expression] if self.expression else []) + self.filter_params

    def ranked(self, extra_clause="", extra_params=()):
        """(SQL for the matches best first, its parameters)."""
        clauses = self.filters + ([extra_clause] if extra_clause else [])
        params = self.filter_params + list(extra_params)
        if not self.expression:
            return (f"SELECT e.*, 0.0 AS score, 0 AS part FROM entry e{self._where(clauses)} "
                    f"ORDER BY e.name COLLATE NOCASE, e.id", params)
        whole, first = "0", []
        if self.table == LETTERS:
            # Whole words before parts of words: a match the words index finds too comes first.
            whole = "CASE WHEN e.id IN (SELECT rowid FROM words WHERE words MATCH ?) THEN 0 ELSE 1 END"
            first = [self.expression]
        weights = ", ".join(str(w) for w in WEIGHTS)
        sql = (f"SELECT e.*, s.score, {whole} AS part FROM entry e "
               f"JOIN (SELECT rowid, bm25({self.table}, {weights}) AS score FROM {self.table} WHERE {self.table} MATCH ?) s "
               f"ON s.rowid = e.id{self._where(clauses)} ORDER BY part, s.score, e.id")
        return sql, first + [self.expression] + params


def _open(target):
    return derived.open_read_only(target)


def _sources_asked(sources, query):
    """The sources a question goes to: all, or only those `in:` names (by id or title, any part of it)."""
    wanted = query.filters.get("in", "").casefold()
    return [s for s in sources if not wanted or wanted in s.id.casefold() or wanted in s.title.casefold()]


def overview(sources, cache, game, query, groups_listed=GROUPS_LISTED):
    """Counts by source, then by group within each, biggest first. Reads only the indexes as they stand."""
    started = time.monotonic()
    asked = Asked(query)
    rows, total = [], 0
    chosen = {s.id for s in _sources_asked(sources, query)}
    for source in sources:
        row = {"id": source.id, "title": source.title, "context": source.context, "asked": source.id in chosen}
        target = index_path(cache, game, source.id)
        if source.missing:
            rows.append({**row, "available": False, "reason": source.missing, "count": 0, "groups": []})
            continue
        meta = derived.read_meta(target)
        if not meta:
            rows.append({**row, "available": True, "built": False, "count": 0, "groups": []})
            continue
        row.update(available=True, built=True, builtAt=meta.get("built_at"), entries=int(meta.get("entries") or 0))
        if not row["asked"] or query.short:
            rows.append({**row, "count": 0, "groups": []})
            continue
        with closing(_open(target)) as conn:
            counted = conn.execute(f"SELECT e.grp, COUNT(*) FROM entry e{asked.where} GROUP BY e.grp "
                                   f"ORDER BY COUNT(*) DESC, e.grp", asked.params).fetchall()
        count = sum(n for _, n in counted)
        total += count
        rows.append({**row, "count": count, "groups": [{"name": g, "count": n} for g, n in counted[:groups_listed]],
                     "moreGroups": max(0, len(counted) - groups_listed)})
    return {"words": query.words, "mode": query.mode, "terms": query.terms, "filters": query.filters, "dropped": query.dropped,
            "short": query.short, "total": total, "sources": rows, "ms": round((time.monotonic() - started) * 1000, 1)}


def _item(row, source, query):
    data = dict(row)
    terms = query.terms
    text, text_marks = snippet(data["description"], terms, query.mode)
    return {"source": source.id, "name": data["name"], "label": data["label"], "text": text, "group": data["grp"],
            "mods": [m for m in data["mods"].split("; ") if m], "package": data["package"],
            "workshop": data["workshop"], "kind": data["kind"],
            "defType": data["def_type"], "target": json.loads(data["target"] or "{}"), "whole": not data["part"],
            "score": round(float(data["score"] or 0), 4),
            "marks": {"name": marks(data["name"], terms, query.mode), "label": marks(data["label"], terms, query.mode),
                      "text": text_marks}}


def _per(per):
    if per not in PER_PAGE:
        raise SearchError(f"a page holds {', '.join(map(str, PER_PAGE))} matches")
    return per


def group(sources, cache, game, query, source_id, group_name, page=1, per=PER_PAGE[0]):
    """One group's matches, best first, a page at a time."""
    started = time.monotonic()
    per = _per(per)
    source = next((s for s in sources if s.id == source_id), None)
    if source is None:
        raise SearchError(f"there is no source {source_id!r}")
    target = index_path(cache, game, source.id)
    if source.missing or not derived.read_meta(target) or query.short:
        return {"source": source_id, "group": group_name, "count": 0, "page": 1, "per": per, "items": [],
                "ms": round((time.monotonic() - started) * 1000, 1)}
    asked = Asked(query)
    sql, params = asked.ranked("e.grp = ?", (group_name,))
    with closing(_open(target)) as conn:
        conn.row_factory = sqlite3.Row
        count = conn.execute(f"SELECT COUNT(*) FROM ({sql})", params).fetchone()[0]
        pages = max(1, -(-count // per))
        page = min(max(1, int(page)), pages)
        rows = conn.execute(f"{sql} LIMIT ? OFFSET ?", (*params, per, (page - 1) * per)).fetchall()
    return {"source": source_id, "title": source.title, "group": group_name, "count": count, "page": page, "pages": pages,
            "per": per, "items": [_item(r, source, query) for r in rows], "ms": round((time.monotonic() - started) * 1000, 1)}


def every(sources, cache, game, query, page=1, per=PER_PAGE[0]):
    """Every match in the sources asked, one ranked list, a page at a time: each source's best, merged by score."""
    started = time.monotonic()
    per = _per(per)
    page = max(1, int(page))
    wanted = page * per
    found, count = [], 0
    asked = Asked(query)
    if not query.short:
        for source in _sources_asked(sources, query):
            target = index_path(cache, game, source.id)
            if source.missing or not derived.read_meta(target):
                continue
            sql, params = asked.ranked()
            with closing(_open(target)) as conn:
                conn.row_factory = sqlite3.Row
                count += conn.execute(f"SELECT COUNT(*) FROM entry e{asked.where}", asked.params).fetchone()[0]
                found += [(r["part"], float(r["score"] or 0), source.id, r["id"], _item(r, source, query))
                          for r in conn.execute(f"{sql} LIMIT ?", (*params, wanted)).fetchall()]
    found.sort(key=lambda f: f[:4])
    pages = max(1, -(-count // per))
    page = min(page, pages)
    items = [f[4] for f in found[(page - 1) * per:page * per]]
    return {"count": count, "page": page, "pages": pages, "per": per, "items": items,
            "ms": round((time.monotonic() - started) * 1000, 1)}


# ---- Sources no game owns ----

def doc_tables_settings(roots, game):
    """The mods' settings source over the repositories given: each `mod-settings` table their config/doc-tables.json lists, read
    by the game's adapter as doc-tables reads it. Missing, in words, where none lists one or no adapter reads them."""
    from . import doc_tables
    title = "Your mods' settings"
    tables = []
    for root in roots or ():
        root = Path(root)
        config = root / doc_tables.CONFIG
        if not config.is_file():
            continue
        try:
            entries = json.loads(config.read_text(encoding="utf-8")).get("tables", [])
        except (OSError, ValueError):
            continue
        tables += [(root, e.get("options") or {}) for e in entries if isinstance(e, dict) and e.get("kind") == "mod-settings"]
    if not tables:
        return unavailable(SETTINGS, title, "No repository of this game lists its mods' settings yet (a `mod-settings` table in "
                                            "config/doc-tables.json), so there is nothing to search here.")
    readers = {options.get("game"): doc_tables.settings_reader(options.get("game")) for _, options in tables}
    if not any(readers.values()):
        return unavailable(SETTINGS, title, "The tools cannot read this game's mod settings yet.")

    def files(root, options):
        for pattern in [*(options.get("sources") or ["."]), *([options["mod"] + "/Languages"] if options.get("mod") else [])]:
            for base in sorted(Path(root).glob(pattern)):
                for file in ([base] if base.is_file() else sorted(base.rglob("*"))):
                    if file.is_file() and file.suffix.lower() in (".cs", ".xml") and "obj" not in file.parts:
                        yield file

    def stamp():
        import hashlib
        digest = hashlib.sha256()
        for root, options in tables:
            digest.update(json.dumps([str(root), options], sort_keys=True).encode())
            for file in files(root, options):
                info = file.stat()
                digest.update(f"{file.as_posix()}|{info.st_size}|{info.st_mtime_ns}\n".encode())
        return {"settings_sha": digest.hexdigest()[:derived.DIGEST_LENGTH], "tables": len(tables)}

    def rows(progress):
        for step, (root, options) in enumerate(tables, 1):
            reader = readers.get(options.get("game"))
            mod = Path(options.get("mod") or root.name).name
            progress(f"Reading {mod}'s settings", step, len(tables))
            if reader is None:
                continue
            for setting in reader(root, options).settings:
                where = " · ".join(p for p in (setting.page, setting.section) if p)
                yield Entry(name=setting.label or setting.key, label=setting.key if setting.label else "",
                            description=" ".join(p for p in (setting.description or "", f"Default: {setting.default}."
                                                             if setting.default else "", where) if p),
                            group=mod, kind="Setting" if setting.shown else "Setting, not drawn",
                            target={"kind": "file", "repository": root.name, "path": setting.file, "line": setting.line}
                            if setting.file else {})

    return Source(SETTINGS, title, "each mod's settings, as its source code and language files declare them", stamp, rows)


# Who a recording's method belongs to that Search keeps (`sampling` owners): the mods', the game's and its engine's. .NET's and
# libraries' own methods are on nearly every stack and would only crowd a search out.
RECORDING_OWNERS = ("mod", "game", "engine")
RECORDING_MIN_MS = 1.0          # below about one sample, a method's time is chance (sampling's own warning)


def recordings_source(folder, index_name, record_how="Make one on the Performance page."):
    """The methods in every performance recording kept in `folder` (1.255.0; the owner's answer on D'thorga Companion's Decisions
    page, 15 Dec 2026: "Add recordings as a source"). Game-free: each recording is a folder holding a `sampling` index named
    `index_name`, as the game's own recorder writes it. One row per method a recording saw on its stacks for at least a millisecond,
    in the mod (or the game) it belongs to, with its time in that recording; each recording is read once, when it is first indexed,
    and again only when the set of recordings changes."""
    folder = Path(folder) if folder else None
    title = "Methods in your performance recordings"

    def kept():
        if folder is None or not folder.is_dir():
            return []
        return sorted(p for p in folder.iterdir() if (p / index_name).is_file())

    def stamp():
        found = kept()
        if not found:
            raise Missing(f"No performance recordings are kept yet. {record_how}".strip())
        import hashlib
        digest = hashlib.sha256()
        for recording in found:
            info = (recording / index_name).stat()
            digest.update(f"{recording.name}|{info.st_size}|{info.st_mtime_ns}\n".encode())
        return {"recordings_sha": digest.hexdigest()[:derived.DIGEST_LENGTH], "recordings": len(found)}

    def rows(progress):
        from .sampling import Recording, SamplingError
        found = kept()
        for step, recording in enumerate(found, 1):
            progress(f"Reading the methods in {recording.name}", step, len(found))
            try:
                rec = Recording(recording / index_name)
            except (SamplingError, sqlite3.Error, OSError, ValueError):
                continue
            samples = [(node, kind, ms) for _, node, kind, ms in rec.samples]   # every thread's
            whole = sum(ms for _, _, ms in samples) or 1.0
            label = rec.meta.get("label") or ""
            when = rec.meta.get("recorded_at") or recording.name
            seconds = rec.meta.get("seconds") or ""
            methods = rec.inclusive_methods(samples, lambda owner, patched: owner.kind in RECORDING_OWNERS)
            for (method, owner, patched), share in sorted(methods.items(), key=lambda item: -item[1].total):
                if share.total < RECORDING_MIN_MS:
                    continue
                # Only the method's own words are searched: the recording's label and folder name would otherwise match every
                # method in it. Which recording it is travels in the target, for the window to show.
                yield Entry(name=method, label=f"{share.total:,.0f} ms, recorded {when}",
                            description=f"On the stack for {share.total:,.0f} ms, {100 * share.total / whole:.1f}% of everything "
                                        "sampled" + (f" in {seconds} seconds" if seconds else "") + ".",
                            group=owner.name, mods=(owner.name,),
                            kind=f"{owner.kind.capitalize()} method" + (", rewritten by Harmony" if patched else ""),
                            target={"kind": "recording", "recording": recording.name, "label": label, "method": method})

    return Source(RECORDINGS, title, "every method each kept performance recording saw on its stacks, by mod", stamp, rows)


def plain_log(name, app_id=None, data=None, log=None):
    """The game's log, read by the signs most logs share (`logs.plain`), for a game whose tools have no reader of their own. No
    mod is named."""
    from . import game_files
    from .logs import plain
    from .logs.triage import group as grouped
    title = "The game's log"
    if not name:
        return unavailable(LOG, title, "No game was named, so its log could not be found.")

    def found():
        path, _, _ = game_files.find_log(name, app_id, data, log)
        if path is None or not Path(path).is_file():
            raise Missing(f"No log of {name} was found on this computer.")
        return Path(path)

    def stamp():
        path = found()
        return {"log": str(path), **derived.file_stamp(path, "log")}

    def rows(progress):
        path = found()
        progress(f"Reading {path.name}")
        text, _ = plain.read(path)
        yield from log_entries(grouped(plain.parse(text, path.name).entries))

    return Source(LOG, title, "the newest log the game wrote", stamp, rows)


def log_entries(groups):
    """Entries from a log's triage groups (logs.triage.group): one a group, named by its first message."""
    for found in groups:
        example = found.example
        evidence = found.top_evidence(1)
        mod = (evidence[0].mod or "") if evidence else ""
        body = "\n".join((example.body or [])[:12]) if example is not None else ""
        times = "once" if found.count == 1 else f"{found.count:,} times"
        yield Entry(name=(example.headline if example is not None else found.signature)[:400],
                    label=" ".join(p for p in (found.level, found.category, times) if p), description=body, group=mod,
                    mods=tuple(dict.fromkeys(e.mod for e in found.evidence if e.mod)), kind=found.level,
                    target={"kind": "log", "signature": found.id})
