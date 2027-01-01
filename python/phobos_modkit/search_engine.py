"""Search's engine: the one module that knows how an index is kept and asked, today SQLite's FTS5 (1.394.0; phobos-companion's
docs/later.md, 31 Dec 2026: "When Search is next changed, keep its engine behind one interface").

`search.py` and `search_records.py` say what is searched and how an answer is shown; only this module writes SQL for either. Another
engine would take its place by offering the same two classes and functions, and nothing else would change:

- `Writer(path)`: `add(entries, unit)`, `replace(unit, entries)`, `forget(unit)`, `units()`, `keep(unit, stamp, state)`, `commit()` and
  `finish(meta)`. A *unit* is one thing a source reads whole or from where it left off (a file, a session), so an index can be brought up to
  date a file at a time. An index built in one go names none.
- `Reader(path)`: `groups(asked)`, `count(asked)`, `best(asked, limit, offset, group)`, `around(unit, spot, before, after)`.
- `meta(path)` and `forget_index(path)`.

An index is one SQLite file with the kit's `meta` table (cache.py), and two full-text tables over the same rows:

- `words`, tokenised `unicode61` (diacritics removed): **Whole words**. A name's parts count as words too (`ChunkGranite` holds
  `Chunk` and `Granite`), through a hidden column of its parts.
- `letters`, tokenised `trigram`: **Any letters**, three at least.

Answers rank with bm25, a name before its parts before a label before a description (`WEIGHTS`), and in Any letters whole words first.
There is no list of engines and nothing to plug in: that waits for somebody who needs a second one.
"""
from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import re
import sqlite3

from . import cache as derived
from .query import like

WORDS, LETTERS = "words", "letters"
Busy = sqlite3.OperationalError         # an index that somebody else is writing at this moment
# bm25's weights for the indexed columns, in their order: name, its parts, label, description (agent default: names first).
WEIGHTS = (10.0, 6.0, 4.0, 1.0)
TEXT = ("name", "parts", "label", "description")        # what is searched; the other columns say what a match is
REST = ("grp", "mods", "package", "workshop", "kind", "def_type", "target", "unit", "spot")
CACHE_PAGES = -128 * 1024                                # 128 MB, so a long run of writing holds no reader up before it commits

SCHEMA = """
CREATE TABLE IF NOT EXISTS entry (id INTEGER PRIMARY KEY, grp TEXT NOT NULL, mods TEXT NOT NULL, package TEXT NOT NULL,
                    workshop TEXT NOT NULL, kind TEXT NOT NULL,
                    def_type TEXT NOT NULL, name TEXT NOT NULL, parts TEXT NOT NULL, label TEXT NOT NULL,
                    description TEXT NOT NULL, target TEXT NOT NULL, unit TEXT NOT NULL, spot INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS entry__grp ON entry (grp);
CREATE INDEX IF NOT EXISTS entry__unit ON entry (unit, spot);
CREATE TABLE IF NOT EXISTS unit (key TEXT PRIMARY KEY, stamp TEXT NOT NULL, state TEXT NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS words USING fts5(name, parts, label, description, content='entry', content_rowid='id',
                                      tokenize='unicode61 remove_diacritics 2');
CREATE VIRTUAL TABLE IF NOT EXISTS letters USING fts5(name, parts, label, description, content='entry', content_rowid='id',
                                        tokenize='trigram remove_diacritics 1');
"""

PART = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+|[^\W\d_]+", re.UNICODE)


def name_parts(text):
    """A name's words, its parts of mixed case split apart: `ChunkGranite` gives `Chunk Granite`, `HTTPServer` `HTTP Server`."""
    return " ".join(PART.findall(text or ""))


def meta(path):
    """What an index says of itself; {} where there is none that can be read."""
    return derived.read_meta(path)


def forget_index(path):
    """Deletes an index, and what a writer that was stopped left beside it."""
    for file in (Path(path), Path(f"{path}-journal")):
        derived.remove(file)


def _row(entry, unit=""):
    return {"grp": entry.group or "", "mods": "; ".join(m for m in entry.mods if m), "package": entry.package or "",
            "workshop": entry.workshop or "", "kind": entry.kind or "", "def_type": entry.def_type or "", "name": entry.name or "",
            "parts": name_parts(entry.name), "label": entry.label or "", "description": entry.description or "",
            "target": json.dumps(entry.target or {}, ensure_ascii=False, sort_keys=True), "unit": unit, "spot": entry.spot}


class Writer:
    """An index being written. `fresh` starts one anew and indexes its words at the end, which is quicker than row by row."""

    def __init__(self, path, fresh=False):
        self.fresh = fresh
        self.conn = sqlite3.connect(path)
        self.conn.execute(f"PRAGMA cache_size = {CACHE_PAGES}")
        self.conn.executescript(SCHEMA)
        self.conn.row_factory = sqlite3.Row

    def __enter__(self):
        return self

    def __exit__(self, *stopped):
        self.conn.close()                       # what was not committed goes

    def add(self, entries, unit=""):
        columns = (*REST, *TEXT)
        sql = f"INSERT INTO entry ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})"
        added = 0
        if self.fresh:
            found = [tuple(_row(e, unit)[c] for c in columns) for e in entries]
            self.conn.executemany(sql, found)
            return len(found)
        for entry in entries:
            row = _row(entry, unit)
            at = self.conn.execute(sql, [row[c] for c in columns]).lastrowid
            for table in (WORDS, LETTERS):
                self.conn.execute(f"INSERT INTO {table} (rowid, {', '.join(TEXT)}) VALUES (?, ?, ?, ?, ?)", (at, *(row[c] for c in TEXT)))
            added += 1
        return added

    def _drop(self, where, params):
        for table in (WORDS, LETTERS):
            self.conn.execute(f"INSERT INTO {table} ({table}, rowid, {', '.join(TEXT)}) SELECT 'delete', id, {', '.join(TEXT)} FROM entry "
                              f"WHERE {where}", params)
        self.conn.execute(f"DELETE FROM entry WHERE {where}", params)

    def replace(self, unit, entries):
        """Makes a unit's rows these. One whose words are as they were is only told where it stands now, so an entry added at the top of a long
        changelog costs one entry, not all of them."""
        held = defaultdict(list)
        for row in self.conn.execute(f"SELECT id, {', '.join(TEXT)} FROM entry WHERE unit = ? ORDER BY id DESC", (unit,)):
            held[tuple(row)[1:]].append(row["id"])
        new = []
        for entry in entries:
            row = _row(entry, unit)
            same = held.get(tuple(row[c] for c in TEXT))
            if same:
                self.conn.execute(f"UPDATE entry SET {', '.join(f'{c} = ?' for c in REST)} WHERE id = ?", (*(row[c] for c in REST), same.pop()))
            else:
                new.append(entry)
        for at in [one for left in held.values() for one in left]:
            self._drop("id = ?", (at,))
        return self.add(new, unit)

    def forget(self, unit):
        self._drop("unit = ?", (unit,))
        self.conn.execute("DELETE FROM unit WHERE key = ?", (unit,))

    def units(self):
        """{unit: (the stamp it was read with, where the reading left off)}."""
        return {row["key"]: (row["stamp"], json.loads(row["state"])) for row in self.conn.execute("SELECT key, stamp, state FROM unit")}

    def keep(self, unit, stamp, state=None):
        self.conn.execute("INSERT OR REPLACE INTO unit VALUES (?, ?, ?)", (unit, stamp, json.dumps(state, ensure_ascii=False)))

    def entries(self):
        return self.conn.execute("SELECT COUNT(*) FROM entry").fetchone()[0]

    def commit(self):
        self.conn.commit()

    def finish(self, told):
        if self.fresh:
            for table in (WORDS, LETTERS):
                self.conn.execute(f"INSERT INTO {table}({table}) VALUES ('rebuild')")
        derived.write_meta(self.conn, told)
        self.conn.commit()


def _fts(terms):
    """An FTS5 expression: every term must match; each is quoted, so nothing in it is read as syntax."""
    return " ".join('"' + term.replace('"', '""') + '"' for term in terms)


class _Asked:
    """One question as SQL: the WHERE clause and its parameters."""

    def __init__(self, query):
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

    def counting(self, group=None):
        """(the WHERE clause over `entry e` alone, its parameters)."""
        clauses = [f"e.id IN (SELECT rowid FROM {self.table} WHERE {self.table} MATCH ?)"] if self.expression else []
        params = [self.expression] if self.expression else []
        clauses, params = clauses + self.filters, params + self.filter_params
        if group is not None:
            clauses, params = clauses + ["e.grp = ?"], params + [group]
        return self._where(clauses), params

    def ranked(self, group=None):
        """(SQL for the matches best first, its parameters)."""
        clauses = self.filters + (["e.grp = ?"] if group is not None else [])
        params = self.filter_params + ([group] if group is not None else [])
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


class Reader:
    """An index being asked. It never changes one. A match is a dict of its entry's columns, with `score`, and `part` where only part of a word
    was found."""

    def __init__(self, path):
        self.conn = derived.open_read_only(path)
        self.conn.row_factory = sqlite3.Row

    def __enter__(self):
        return self

    def __exit__(self, *stopped):
        self.conn.close()

    def groups(self, query):
        """[(group, how many)], biggest first."""
        where, params = _Asked(query).counting()
        return [tuple(r) for r in self.conn.execute(f"SELECT e.grp, COUNT(*) FROM entry e{where} GROUP BY e.grp ORDER BY COUNT(*) DESC, e.grp",
                                                    params)]

    def count(self, query, group=None):
        where, params = _Asked(query).counting(group)
        return self.conn.execute(f"SELECT COUNT(*) FROM entry e{where}", params).fetchone()[0]

    def best(self, query, limit, offset=0, group=None):
        sql, params = _Asked(query).ranked(group)
        return [dict(r) for r in self.conn.execute(f"{sql} LIMIT ? OFFSET ?", (*params, limit, offset))]

    def around(self, unit, spot, before, after):
        """(what stands before, the entry at the spot or the nearest before it, what stands after, how many there are on each side), in order;
        None where the unit is not here."""
        one = self.conn.execute("SELECT * FROM entry WHERE unit = ? AND spot <= ? ORDER BY spot DESC, id DESC LIMIT 1", (unit, spot)).fetchone() \
            or self.conn.execute("SELECT * FROM entry WHERE unit = ? ORDER BY spot, id LIMIT 1", (unit,)).fetchone()
        if one is None:
            return None
        here = (unit, one["spot"], one["spot"], one["id"])
        earlier = "unit = ? AND (spot < ? OR (spot = ? AND id < ?))"
        later = "unit = ? AND (spot > ? OR (spot = ? AND id > ?))"
        first = self.conn.execute(f"SELECT * FROM entry WHERE {earlier} ORDER BY spot DESC, id DESC LIMIT ?", (*here, before)).fetchall()
        then = self.conn.execute(f"SELECT * FROM entry WHERE {later} ORDER BY spot, id LIMIT ?", (*here, after)).fetchall()
        counts = [self.conn.execute(f"SELECT COUNT(*) FROM entry WHERE {side}", here).fetchone()[0] for side in (earlier, later)]
        return [dict(r) for r in reversed(first)], dict(one), [dict(r) for r in then], tuple(counts)

