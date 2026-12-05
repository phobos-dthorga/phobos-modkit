"""The two files D'thorga Companion reads from an editor (`docs/editors.md`, "The files Companion reads"): where the editor is
(`following.json`) and a place it asks the window to open (`open.json`). Written whole under a name of their own and swapped in, so
the window never reads half a file. Only these two files are ever written, and only in Companion's own folder."""
from __future__ import annotations

from datetime import datetime, timezone
import itertools
import json
import os
from urllib.parse import quote

from .. import file_lock
from ..paths import companion_data

SCHEMA = 1
FOLDER = "editors"
FOLLOWING = "following.json"
OPEN = "open.json"
_SEQ = itertools.count(1)


def folder(environ=None):
    return companion_data(environ) / FOLDER


def address(game, repository, node=None):
    """A Companion address for a place: the Code map on a thing, else the repository's changes. None without a game, since every
    address names one (cross-links N3)."""
    if not game or not repository:
        return None
    if node:
        return f"dthorga://codemap/{quote(game, safe='')}?repository={quote(repository, safe='')}&node={quote(node, safe='')}"
    return f"dthorga://changes/{quote(game, safe='')}?repository={quote(repository, safe='')}"


def _now(now=None):
    return (now or datetime.now(timezone.utc)).isoformat(timespec="seconds").replace("+00:00", "Z")


def write(name, data, environ=None, now=None):
    """Writes one of the two files and returns its path; `seq` grows within this run, so the window can tell a new request."""
    if name not in (FOLLOWING, OPEN):
        raise ValueError(f"{name} is not a file Companion reads from an editor")
    target = folder(environ) / name
    target.parent.mkdir(parents=True, exist_ok=True)
    whole = {"schema": SCHEMA, "at": _now(now), "seq": next(_SEQ), **data}
    temporary = target.with_name(f".{name}.{os.getpid()}.writing")
    temporary.write_text(json.dumps(whole, ensure_ascii=False), encoding="utf-8")
    file_lock.patiently(lambda: temporary.replace(target))
    return target


def following(editor, repository, game, file, line, column, thing, environ=None, now=None):
    return write(FOLLOWING, {"editor": editor, "repository": repository, "game": game, "file": file, "line": line,
                             "column": column, "thing": thing}, environ, now)


def open_request(editor, target, environ=None, now=None):
    return write(OPEN, {"editor": editor, "address": target}, environ, now)


def read(name, environ=None):
    """One of the files as written, or None; for tests and `lsp check`."""
    try:
        return json.loads((folder(environ) / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


__all__ = ["address", "folder", "following", "open_request", "read", "write", "FOLLOWING", "OPEN", "SCHEMA"]
