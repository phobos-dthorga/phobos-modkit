"""Answers kept by what they depend on (1.211.0, the owner's choice by card of 7 Dec 2026 for the Mods page: "remember by commit").

A slow answer worked out from a repository (what a repository's command printed, what git's history says of a changelog) is kept
in the kit's cache with a digest of everything it depends on: a commit, a file's size and time, the state of the working tree. A
later run asks again with the digest it would depend on now and gets the kept answer only when the two match, so an uncommitted
edit, a new commit or a newer kit always works the answer out afresh. One SQLite file per repository, in the namespace a tool
names; its meta table records the kit that wrote it, and a file from another kit is started again empty.
"""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3

from . import __version__, cache as derived

FORMAT = "1"
SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")
BUSY_TIMEOUT_S = 30


def digest(*parts):
    """One digest of the things an answer depends on, given as JSON-able values in a fixed order."""
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


class Answers:
    """The answers kept for one repository, in the kit's cache folder `namespace`. get and put never raise for the cache's own
    sake: a cache that cannot be read or written is only slower."""

    def __init__(self, namespace, root, environ=None, settings=None):
        root = Path(root).resolve()
        tag = hashlib.sha1(str(root).lower().encode("utf-8")).hexdigest()[:10]
        self.path = derived.folder(namespace, None, environ, settings) / f"answers-{SAFE_NAME.sub('-', root.name)}-{tag}.sqlite"
        self.expected = {"format": FORMAT, "kit_version": __version__}

    def _connect(self):
        if not derived.is_current(self.path, self.expected):
            with derived.one_builder(self.path):
                if not derived.is_current(self.path, self.expected):
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    derived.remove(self.path)
                    with closing(sqlite3.connect(self.path)) as conn:
                        conn.execute("CREATE TABLE answers (question TEXT PRIMARY KEY, depends TEXT, value TEXT)")
                        derived.write_meta(conn, self.expected)
                        conn.commit()
        return sqlite3.connect(self.path, timeout=BUSY_TIMEOUT_S)

    def get(self, question, depends):
        """The answer kept for question while it still depends on the same things; None when there is none."""
        try:
            with closing(self._connect()) as conn:
                row = conn.execute("SELECT depends, value FROM answers WHERE question = ?", (question,)).fetchone()
        except (sqlite3.Error, OSError, derived.CacheError):
            return None
        if not row or row[0] != depends:
            return None
        try:
            return json.loads(row[1])
        except ValueError:
            return None

    def put(self, question, depends, value):
        """Keeps value (JSON-able) as the answer to question, depending on depends; replaces what was kept before."""
        try:
            with closing(self._connect()) as conn:
                conn.execute("INSERT OR REPLACE INTO answers VALUES (?, ?, ?)",
                             (question, depends, json.dumps(value, ensure_ascii=False)))
                conn.commit()
        except (sqlite3.Error, OSError, derived.CacheError):
            pass
