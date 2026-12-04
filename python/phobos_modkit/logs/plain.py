"""Any game's log, read by the signs most logs share (1.173.0), for a game with no reader of its own.

A message is a line that is not indented and is no part of a stack, with the lines that follow it. Its level is the word the line gives
it, else ERROR when it names an exception; its time is what the line begins with. **No mod is named**: which mod a line is about is
known only to a reader made for the game.
"""
from __future__ import annotations

from pathlib import Path
import re

from .model import Entry, LogFile

LAYOUT = "plain"
LONGEST = 64 * 1024 * 1024      # of a log larger than this, the end
FRAMES_KEPT, FINGERPRINT_FRAMES = 16, 4

TIME = re.compile(r"^[\[(]?((?:\d{4}[-./]\d{2}[-./]\d{2}[T _-]+)?\d{1,2}[:.]\d{2}[:.]\d{2}(?:[.,:]\d{1,6})?)Z?[\])]?[\s:|,-]*")
WORDS = {"FATAL": "FATAL", "CRITICAL": "FATAL", "SEVERE": "FATAL", "ERROR": "ERROR", "ERR": "ERROR", "EXCEPTION": "ERROR", "WARNING": "WARN",
         "WARN": "WARN", "INFO": "INFO", "LOG": "INFO", "DEBUG": "DEBUG", "TRACE": "TRACE", "VERBOSE": "TRACE"}
# A level as a log writes it: in capitals or between brackets anywhere near the front, or at the very front with a colon.
LEVEL = re.compile(rf"(?:^|[\s|\[(<:])(?:({'|'.join(WORDS)})(?=[\s\])>|:,]|$))")
BRACKETED = re.compile(rf"[\[(<]\s*({'|'.join(WORDS)})\s*[\])>]", re.IGNORECASE)
LEADING = re.compile(rf"^({'|'.join(WORDS)})\s*[:\-]", re.IGNORECASE)
NEAR = 80
EXCEPTION = re.compile(r"\b((?:[A-Za-z_]\w*\.)*[A-Za-z_]\w*(?:Exception|Error))(?=:|\s*$| was thrown)")
# One step of a stack, as .NET, Java, Unity and Python write it.
FRAME = re.compile(r"^\s*at (?P<method>[^\s(]+)\s?\([^)]*\)(?: ?\[0x[0-9a-fA-F]+\])?(?: in (?P<file>.+?):(?:line )?(?P<line>\d+)| \(at (?P<file2>.+?):(?P<line2>\d+)\))?")
JAVA = re.compile(r"^\s*at (?P<method>[\w.$<>/]+)\((?P<file>[\w$]+\.java):(?P<line>\d+)\)")
UNITY = re.compile(r"^(?P<method>[\w.<>`+/]+:[\w.<>`+]+) ?\([^)]*\)(?: \(at (?P<file>.+?):(?P<line>\d+)\))?\s*$")
PART = re.compile(r"^(?:\s|at |---|\(Filename:|Caused by:|Rethrow as|Stack ?trace:?$|Parameter name:)", re.IGNORECASE)


def read(path):
    """(the log's text, whether only its end was read)."""
    with open(Path(path), "rb") as held:
        size = held.seek(0, 2)
        held.seek(max(0, size - LONGEST))
        text = held.read().decode("utf-8-sig", errors="replace")
    cut = size > LONGEST
    return (text.partition("\n")[2] if cut else text), cut


def _level(text):
    near = text[:NEAR]
    found = BRACKETED.search(near) or LEADING.match(near) or LEVEL.search(near)
    if found:
        return WORDS[found.group(1).upper()]
    return "ERROR" if EXCEPTION.search(text[:NEAR * 2]) else ""


def _frame(line):
    found = JAVA.match(line) or FRAME.match(line) or UNITY.match(line)
    if not found:
        return None
    parts = found.groupdict()
    return {"method": parts["method"].replace(":", "."), "file": parts.get("file") or parts.get("file2") or "",
            "line": int(parts.get("line") or parts.get("line2") or 0), "assembly": ""}


def _finish(entry):
    stack = [frame for frame in map(_frame, entry.body) if frame]
    entry.frames = stack[:FRAMES_KEPT]
    thrown = next((found for found in map(EXCEPTION.search, (entry.headline, *entry.body)) if found), None)
    if thrown and stack:
        entry.fingerprint = " < ".join([thrown.group(1), *(frame["method"] for frame in stack[:FINGERPRINT_FRAMES])])
        # An exception printed under a line that names no level is a fault all the same.
        entry.level = entry.level or "ERROR"


def parse(text, name, cut=False):
    lines = text.splitlines()
    entries = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        if entries and (PART.match(line) or UNITY.match(line)):
            entries[-1].body.append(line.rstrip())
            continue
        time = TIME.match(line)
        rest = line[time.end():] if time else line
        entries.append(Entry(number, _level(rest), "", rest.strip() or line.strip(), time=time.group(1) if time else ""))
    for entry in entries:
        _finish(entry)
    # In a log that says levels, a line without one is only told; in one that says none, nothing is known of any.
    other = "INFO" if any(entry.level for entry in entries) else "UNKNOWN"
    for entry in entries:
        entry.level = entry.level or other
    limits = ["This game has no log reader of its own, so its log is read by the signs most logs share: the words ERROR and WARNING, the "
              "names of exceptions and the stacks under them. No mod is named."]
    if cut:
        limits.append(f"The log is larger than {LONGEST // 1024 // 1024} MB, so only its end was read, and lines are counted from there.")
    return LogFile(name, LAYOUT, entries, limits=limits, line_total=len(lines))
