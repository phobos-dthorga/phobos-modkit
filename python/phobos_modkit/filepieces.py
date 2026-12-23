"""What one file gave, kept until that file changes (1.314.0), and one walk over a repository's folders for many patterns.

phobos-rimworld's slice sp-s3 (rows SP15 to SP17 of its docs/development/companion-speed.md). A slow answer about a repository is
put together from what each of its files gives. Keeping the whole answer helps nobody while sessions work, since some file is always
new; so what each file gave is kept, by that file's size and time and the reader's own way's number (remembered.py: never the kit's
version, so two kits share what they keep). A tool reads the files that changed, and joins the pieces afresh every time.

A piece is never a record: deleting the store only makes the next reading slow. PHOBOS_MODKIT_FRESH=1 has every tool that keeps
pieces read every file again and keep nothing; the gate sets it for its steps when it is run `--fresh`.
"""
from __future__ import annotations

from contextlib import closing
import glob
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import zlib

from . import __version__, cache as derived
from .remembered import BUSY_TIMEOUT_S, SAFE_NAME

FORMAT = "1"
FRESH = "PHOBOS_MODKIT_FRESH"
_WILD = re.compile(r"[*?\[]")


def fresh(environ=None):
    """Whether this run was asked to read everything again."""
    return (os.environ if environ is None else environ).get(FRESH) == "1"


def stamp(path):
    """A file's size and time as text; None when it is not there."""
    try:
        info = os.stat(path)
    except OSError:
        return None
    return f"{info.st_size}|{info.st_mtime_ns}"


class Pieces:
    """What each of a repository's files gave one reader, in the kit's cache folder `namespace`: {name: value}. `way` is the reader's
    own number, raised when it reads a file differently. It never raises for the cache's own sake: a cache that cannot be read or
    written is only slower."""

    def __init__(self, namespace, root, way, environ=None, settings=None):
        root = Path(root).resolve()
        tag = hashlib.sha1(str(root).lower().encode("utf-8")).hexdigest()[:10]
        self.path = derived.folder(namespace, None, environ, settings) / f"pieces-{SAFE_NAME.sub('-', root.name)}-{tag}.v{way}.sqlite"
        self.expected = {"format": FORMAT, "way": str(way)}
        self.fresh = fresh(environ)

    def _load(self):
        if self.fresh or not derived.is_current(self.path, self.expected):
            return {}
        try:
            with closing(derived.open_read_only(self.path)) as conn:
                return {name: (depends, value) for name, depends, value in conn.execute("SELECT name, depends, value FROM pieces")}
        except (sqlite3.Error, OSError):
            return {}

    def _save(self, changed, gone):
        try:
            if not derived.is_current(self.path, self.expected):
                with derived.one_builder(self.path):
                    if not derived.is_current(self.path, self.expected):
                        self.path.parent.mkdir(parents=True, exist_ok=True)
                        derived.remove(self.path)
                        with closing(sqlite3.connect(self.path)) as conn, conn:
                            conn.execute("CREATE TABLE pieces (name TEXT PRIMARY KEY, depends TEXT, value BLOB)")
                            derived.write_meta(conn, {**self.expected, "kit_version": __version__})
            with closing(sqlite3.connect(self.path, timeout=BUSY_TIMEOUT_S)) as conn, conn:
                conn.executemany("INSERT OR REPLACE INTO pieces VALUES (?, ?, ?)", changed)
                conn.executemany("DELETE FROM pieces WHERE name = ?", [(name,) for name in gone])
        except (sqlite3.Error, OSError, derived.CacheError):
            pass

    def read(self, files, work, also=None):
        """{name: what the file gives} for each (name, path). `work([(name, path)])` gives {name: JSON-able value} of the files that
        changed since they were kept; a name it leaves out is not kept. `also(name)` is text a piece depends on besides its file.
        What was kept for a file no longer among them goes."""
        kept, found, wanted, stamps = self._load(), {}, [], {}
        for name, path in files:
            stamps[name] = f"{stamp(path)}|{also(name) if also else ''}"
            was = kept.get(name)
            if was and was[0] == stamps[name]:
                try:
                    found[name] = json.loads(zlib.decompress(was[1]))
                    continue
                except (ValueError, TypeError, zlib.error):
                    pass
            wanted.append((name, path))
        # Stamped before it is read: a file changed meanwhile is read again next time.
        read = work(wanted) if wanted else {}
        changed = [(name, stamps[name], zlib.compress(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 1))
                   for name, value in read.items()]
        gone = set(kept) - set(stamps)
        if (changed or gone) and not self.fresh:
            self._save(changed, gone)
        found.update(read)
        return found


# ---------------------------------------------------------------- one walk for many patterns

def _base(pattern):
    """The folder a pattern starts from: its parts before the first wildcard, never the file's own name."""
    parts = pattern.split("/")
    wild = next((n for n, part in enumerate(parts) if _WILD.search(part)), len(parts) - 1)
    return "/".join(parts[:min(wild, len(parts) - 1)])


def matching(root, patterns, skipped=()):
    """{pattern: its files under root, as sorted relative paths}: Path.glob's answer for each, from one walk over the folders they
    share, which never enters a folder named in `skipped`."""
    root, skipped = Path(root), set(skipped)
    cleaned = {pattern: pattern.replace("\\", "/").removeprefix("./") for pattern in dict.fromkeys(patterns)}
    tests = {pattern: re.compile(glob.translate(text, recursive=True, include_hidden=True, seps="/"),
                                 re.IGNORECASE if os.name == "nt" else 0) for pattern, text in cleaned.items()}
    bases = sorted({_base(text) for text in cleaned.values()})
    bases = [b for b in bases if not any(b != other and (not other or b.startswith(other + "/")) for other in bases)]
    found = {pattern: [] for pattern in cleaned}
    for base in bases:
        if not skipped.isdisjoint(base.split("/")):
            continue
        for folder, folders, files in os.walk(root / base if base else root):
            folders[:] = [f for f in folders if f not in skipped]
            under = Path(folder).relative_to(root).as_posix()
            prefix = "" if under == "." else under + "/"
            for name in files:
                relative = prefix + name
                for pattern, test in tests.items():
                    if test.match(relative):
                        found[pattern].append(relative)
    return {pattern: sorted(files) for pattern, files in found.items()}
