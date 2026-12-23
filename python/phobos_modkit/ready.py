"""A run of the kit begun before it is asked (1.318.0; phobos-rimworld's slice sp-s5, docs/development/companion-speed.md SP20 and SP25).

    python -m phobos_modkit --ready

starts Python, reads the kit's opening and what almost every report uses, and waits for one line on standard input: a JSON list of the
words an ordinary run is given (`["claims", "list", "--json"]`). It then runs them as an ordinary run does, prints the same answer and
ends with the same code. **It answers once.** Its input ending before a line came ends it, so none outlives the program that began it.

It is a switch and not a command: it is no report, so the manifest does not list it. Whoever begins one decides what it may be asked,
and must not use it once the kit's files, or the games' tools it was begun with, have changed.

**The kit's compiled files.** A program that starts the kit with PYTHONDONTWRITEBYTECODE, so that nothing the kit starts leaves
compiled files in a repository, may give it a folder for its own with `-X pycache_prefix=FOLDER`: `__main__.py` lets this process
write there, while the variable still holds for everything it starts. D'thorga Companion's is FOLDER in the kit's cache, with one inside
it for each of its versions, and Clean up lists those no longer used.
"""
from __future__ import annotations

import json
import os
import sys

SWITCH = "--ready"
FOLDER = "companion-compiled"
CACHE_POLICY = {"folder": FOLDER,
                "aged": "the kit's compiled files, kept by a version of the Companion not used for {days} days; made again when needed"}
_READ = 65536


def _read_ahead():
    """Loads what almost every report uses, so it is there when the words come."""
    import argparse, datetime, hashlib, subprocess  # noqa: E401, F401
    from . import manifest, paths, progress, report  # noqa: F401


def _line(read):
    """The first line of the input without its newline, or None when it ended first."""
    got = b""
    while b"\n" not in got:
        piece = read(_READ)
        if not piece:
            return None
        got += piece
    return got.split(b"\n", 1)[0]


def _close_input():
    """Leaves standard input as an ordinary run has it, at nothing, for this process and whatever it starts."""
    nothing = os.open(os.devnull, os.O_RDONLY)
    os.dup2(nothing, 0)
    os.close(nothing)


def words_of(line):
    """The words in the line that came. ValueError when it is not a list of words."""
    said = json.loads(line.decode("utf-8"))
    if not isinstance(said, list) or not said or not all(isinstance(word, str) for word in said):
        raise ValueError("not a list of words")
    if said[0] == SWITCH:
        raise ValueError("a ready run answers once")
    return said


def words():
    """Waits for the words and returns them; None when the input ended first. ValueError when the line is not a list of words."""
    _read_ahead()
    # Read past sys.stdin, whose buffer would keep what is left of the pipe.
    line = _line(lambda size: os.read(0, size))
    if line is None:
        return None
    _close_input()
    said = words_of(line)
    sys.argv[1:] = said
    return said
