"""Old recordings put away (1.336.0; the owner's card of 23 Dec 2026: old recordings packed harder). At 14 days, a recording's trace is
packed again at the strongest setting and its index packed too; its summary and counters stay plain, so the list still reads.

A report that needs the index of a recording put away writes it out plain again, and the next daily run puts it away again. Neither
moves the folder's own time, which says when Clean up offers it: a recording is offered at the same age as before, at its new size.
"""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path

from ... import cache as derived, dotnet_diagnostics as dd, packed

INDEX_NAME = "index.sqlite"
AWAY = "away.json"          # says a recording is put away, and holds its index's meta (its label, when it was recorded)
AFTER_DAYS = 14             # as Clean up's own age: put away and offered from the same day


@contextmanager
def keeping_time(folder):
    """Leaves a folder's own time as it was, whatever is written in it meanwhile."""
    stamp = Path(folder).stat()
    try:
        yield
    finally:
        os.utime(folder, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))


def kept(folder):
    """Whether a folder holds a recording's index, plain or put away."""
    index = Path(folder) / INDEX_NAME
    return index.is_file() or packed.packed_of(index).is_file()


def index_of(folder):
    """A recording's index as a plain file, written out first when the recording was put away."""
    index = Path(folder) / INDEX_NAME
    if not index.is_file() and packed.packed_of(index).is_file():
        with keeping_time(folder):
            packed.unpack(packed.packed_of(index), index)
    return index


def index_meta(folder):
    """An index's meta, without writing out one put away."""
    index = Path(folder) / INDEX_NAME
    if index.is_file():
        return derived.read_meta(index)
    try:
        found = json.loads((Path(folder) / AWAY).read_text(encoding="utf-8")).get("meta")
    except (OSError, ValueError, AttributeError):
        found = None
    return found if isinstance(found, dict) else derived.read_meta(index_of(folder))


def index_time(folder):
    """When the index was made, plain or put away: what a summary is checked against."""
    index = Path(folder) / INDEX_NAME
    found = index if index.is_file() else packed.packed_of(index)
    return found.stat().st_mtime_ns if found.is_file() else 0


def forget(folder):
    """After an index was made again: what was put away is of the old one."""
    derived.remove(packed.packed_of(Path(folder) / INDEX_NAME))
    derived.remove(Path(folder) / AWAY)


def put_away(folder):
    """Packs a recording's trace harder and its index; returns the bytes freed. Done already, it frees nothing."""
    folder = Path(folder)
    index, trace = folder / INDEX_NAME, folder / dd.TRACE_FILE
    small = packed.packed_of(index)
    if not kept(folder) or ((folder / AWAY).is_file() and not index.is_file()):
        return 0
    freed = 0
    with keeping_time(folder):
        meta = index_meta(folder)
        if index.is_file():
            before = index.stat().st_size
            if small.is_file():
                if packed.packed_sha256(small) == packed.sha256_of(index):
                    derived.remove(index)             # written out for a report; the packed one never went
                else:
                    small.unlink()
            if index.is_file():
                packed.pack(index, packed.STRONGEST, long=True)
                before -= small.stat().st_size
            freed += before
        if trace.is_file():
            before = trace.stat().st_size
            freed += before - packed.pack(trace, packed.STRONGEST, long=True).stat().st_size
        elif packed.packed_of(trace).is_file() and not (folder / AWAY).is_file():
            freed += packed.repack(packed.packed_of(trace))
        (folder / AWAY).write_text(json.dumps({"meta": meta}, indent=1, ensure_ascii=False), encoding="utf-8")
    return freed
