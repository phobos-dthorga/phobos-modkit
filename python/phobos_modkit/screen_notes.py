"""screen-notes: what the owner flagged or asked about in D'thorga Companion, for agent sessions to read at the start (1.41.0).

    screen-notes list [--all]              the open notes (--all: the dealt-with ones too), newest first
    screen-notes show ID                   one note whole: its words, the page's own text and where its picture is
    screen-notes resolve ID --how WORDS    marks a note dealt with, saying how (or answering its question)
    screen-notes reopen ID                 marks a dealt-with note open again
    screen-notes brief --root REPO         the open notes on that repository's game's pages, for a session's start (1.261.0)
    screen-notes brief --root DIR --session-start   the same from one hook in the owner's own settings, for any folder (1.263.0)

The owner presses one key on any page of the Companion ("something's off"), adds a few words or none, and the Companion writes a
folder for the note: `picture.png`, the page as it was, and `note.json` (when, the game, the page, its address, the words, the
Companion's version, the window's size). A long page's picture comes in parts from Companion 0.187.0, top to bottom:
`picture.png`, then `picture-2.png`, `picture-3.png` and on, each about as tall as it is wide, so a reader that fits a picture to
its window can still read the words (the owner, 15 Dec 2026: one picture 16,123 pixels tall was unreadable). Since 1.166.0 a note may be a question (`kind`: "Is this all good?"), and may carry the text
of the part it is about (`shown`), so nothing has to be read off the picture. A session reads the picture with its own file
reader. Resolving writes `resolved.json` beside them; nothing is ever deleted, so the owner can look back at what was flagged and what was done.

The notes live in the Companion's own folder (`screen-notes`), where it writes them; PHOBOS_SCREEN_NOTES names another folder, for
tests. It is not a setting: the Companion and this command must agree on the folder, and only the folder the Companion writes holds
notes.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys

from urllib.parse import urlparse

from . import games_list
from .manifest import READS, WRITES
from .paths import companion_data
from .report import Bullets, Code, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3
FOLDER_NAME = "screen-notes"
VARIABLE = "PHOBOS_SCREEN_NOTES"
NOTE_FILE = "note.json"
RESOLVED_FILE = "resolved.json"
PICTURE_FILE = "picture.png"
PICTURE_PART = re.compile(r"^picture-(?P<part>[0-9]{1,3})\.png$")    # the second part on: picture-2.png, picture-3.png...
RESOLVED_FORMAT = 1
NOTE_ID = re.compile(r"^[0-9]{8}-[0-9]{6}(-[0-9]{1,3})?$")
MAX_HOW = 2000
WORDS_SHOWN = 160
SHOWN_MAX = 20000
OFF, QUESTION = "off", "question"


class NoteError(ValueError):
    """A request this command refuses, with the reason in words."""


def folder(environ=None):
    """Where the notes are: PHOBOS_SCREEN_NOTES, else `screen-notes` in D'thorga Companion's own folder."""
    environ = os.environ if environ is None else environ
    named = environ.get(VARIABLE)
    return Path(named) if named else companion_data(environ) / FOLDER_NAME


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as handle:
            found = json.load(handle)
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def _text(value, limit=4000):
    return value[:limit] if isinstance(value, str) else ""


def pictures(where):
    """A note's pictures, top to bottom: picture.png, then its further parts by number; empty when none was kept."""
    if not (where / PICTURE_FILE).is_file():
        return []
    parts = sorted((int(found.group("part")), child) for child in where.iterdir()
                   if child.is_file() and (found := PICTURE_PART.match(child.name)) and int(found.group("part")) >= 2)
    return [where / PICTURE_FILE] + [child for _, child in parts]


def game_of_address(address):
    """The game a note's page was showing, from its address (dthorga://mods/rimworld?tab=installed gives rimworld), or ""."""
    try:
        parsed = urlparse(address or "")
    except ValueError:
        return ""
    return parsed.path.strip("/").split("/")[0] if parsed.scheme == "dthorga" else ""


def read_note(where):
    """One note as a dict, or None when its folder holds no readable note."""
    note = _read_json(where / NOTE_FILE)
    if note is None:
        return None
    resolved = _read_json(where / RESOLVED_FILE)
    drawn = pictures(where)
    window = note.get("window") if isinstance(note.get("window"), dict) else {}
    return {
        "id": where.name,
        "time": _text(note.get("time"), 40),
        "game": _text(note.get("game"), 200),
        "page": _text(note.get("page"), 200),
        "address": _text(note.get("address")),
        "words": _text(note.get("words")),
        "kind": QUESTION if note.get("kind") == QUESTION else OFF,
        "shown": _text(note.get("shown"), SHOWN_MAX),
        "version": _text(note.get("version"), 40),
        "window": {k: window.get(k) for k in ("width", "height") if isinstance(window.get(k), int)},
        "picture": str(drawn[0]) if drawn else None,
        "pictures": [str(p) for p in drawn],
        "gameId": game_of_address(note.get("address")),
        "folder": str(where),
        "resolved": ({"time": _text(resolved.get("time"), 40), "how": _text(resolved.get("how"))}
                     if resolved is not None else None),
    }


def notes(where, include_resolved=False):
    """Every note in the folder, newest first; the dealt-with ones only when asked for."""
    if not where.is_dir():
        return []
    found = []
    for child in where.iterdir():
        if child.is_dir() and NOTE_ID.match(child.name):
            note = read_note(child)
            if note is not None and (include_resolved or note["resolved"] is None):
                found.append(note)
    return sorted(found, key=lambda n: (n["time"], n["id"]), reverse=True)


def _note_folder(where, note_id):
    if not isinstance(note_id, str) or not NOTE_ID.match(note_id):
        raise NoteError(f"{note_id!r} is not a note's name (they look like 20261119-101500)")
    found = where / note_id
    if not (found / NOTE_FILE).is_file():
        raise NoteError(f"there is no note {note_id}")
    return found


def resolve(where, note_id, how, now=None):
    """Marks a note dealt with, saying how. Writes resolved.json beside the note; returns the note as it now reads."""
    how = (how or "").strip()
    if not how:
        raise NoteError("say how the note was dealt with (--how)")
    if len(how) > MAX_HOW:
        raise NoteError(f"keep --how under {MAX_HOW} characters")
    found = _note_folder(where, note_id)
    when = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")
    partial = found / (RESOLVED_FILE + ".partial")
    partial.write_text(json.dumps({"format": RESOLVED_FORMAT, "time": when, "how": how}, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8", newline="\n")
    os.replace(partial, found / RESOLVED_FILE)
    return read_note(found)


def reopen(where, note_id):
    """Marks a dealt-with note open again: its resolved.json is removed. The note itself is never touched."""
    found = _note_folder(where, note_id)
    resolved = found / RESOLVED_FILE
    if not resolved.is_file():
        raise NoteError(f"note {note_id} is already open")
    resolved.unlink()
    return read_note(found)


# The repositories whose sessions are told of every game's notes: D'thorga Companion draws every game's pages (1.263.0).
EVERY_GAME_REPOSITORIES = ("phobos-companion",)


def _within(child, parent):
    """Whether a folder is another or inside it, however its letter case and slashes are written."""
    child, parent = os.path.normcase(os.path.abspath(child)), os.path.normcase(os.path.abspath(parent))
    return child == parent or child.startswith(parent.rstrip(os.sep) + os.sep)


def session_start(found, folder, environ=None):
    """What one start-up hook in the owner's own settings tells a session opened in any folder (1.263.0; the owner's choice by
    card, 15 Dec 2026: "One hook in my own settings"): `(notes, game_name)`. A folder inside a listed repository (a worktree, a
    subfolder) is that repository: its game's notes, or every game's for D'thorga Companion's own. One under the games list's
    root but in no listed repository gets every note, as `concerning` does. Anywhere else, or with no list to read, gets none:
    a session outside the owner's repositories is told nothing."""
    try:
        path = games_list.games_file(None, environ)
        listed, top = games_list.entries(path), games_list.root(path)
    except games_list.GamesListError:
        return [], None
    mine = max((entry for entry in listed if _within(folder, entry.folder)), key=lambda e: len(str(e.folder)), default=None)
    if mine is None:
        return (found, None) if top is not None and _within(folder, top) else ([], None)
    if mine.name in EVERY_GAME_REPOSITORIES:
        return found, None
    return [n for n in found if n["gameId"] == mine.game or (not n["gameId"] and n["game"] == mine.game_name)], mine.game_name


def concerning(found, root, environ=None):
    """The notes that concern a repository, and why: those on its game's pages, by the games list (`(notes, game_name)`). A
    repository the games list does not name, or a list that cannot be read, gets every note (`game_name` None): better a note too
    many at a session's start than one missed."""
    try:
        listed = games_list.entries(games_list.games_file(None, environ))
    except games_list.GamesListError:
        listed = []
    here = Path(root).resolve()
    mine = next((entry for entry in listed if entry.folder.resolve() == here), None)
    if mine is None:
        return found, None
    return [n for n in found if n["gameId"] == mine.game or (not n["gameId"] and n["game"] == mine.game_name)], mine.game_name


def brief_report(found, game_name):
    """A few lines for a session's start: the open notes that concern its repository, or None when there are none."""
    if not found:
        return None
    where = f"on {game_name}'s pages" if game_name else "on every game's pages"
    report = Report(f"Screen notes: {len(found)} open {where}, flagged by the owner in D'thorga Companion")
    report.section("Notes", Table(["Note", "Kind", "When", "Page", "Words", "Pictures"],
                                  [[n["id"], n["kind"], n["time"], n["page"], _short(n["words"]) or "(no words)",
                                    f"{len(n['pictures']):,}"] for n in found]))
    report.section("What to do", Bullets([
        "Raise each with the owner before other work: screen-notes show ID prints it whole, with where its pictures are; read them",
        "A note may be the Companion's to fix rather than this repository's: say which",
        "When one is dealt with: screen-notes resolve ID --how \"what was done, and in which version\""]))
    return report


def _parser():
    p = argparse.ArgumentParser(prog="screen-notes", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("list", help="the open notes, newest first")
    s.add_argument("--all", action="store_true", help="the dealt-with notes too")
    for name, helptext in (("show", "one note whole: its words, the page's own text and where its picture is"),
                           ("resolve", "marks a note dealt with, saying how"), ("reopen", "marks a dealt-with note open again")):
        s2 = sub.add_parser(name, help=helptext)
        s2.add_argument("id", help="the note's name, as list shows it")
        if name == "resolve":
            s2.add_argument("--how", required=True, help="how it was dealt with, or the answer to its question, in a sentence or two")
        s2.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s2.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    b = sub.add_parser("brief", help="the open notes on a repository's game's pages, for a session's start; nothing when none")
    b.add_argument("--root", default=".", help="the repository (default: the current folder)")
    b.add_argument("--every-game", action="store_true",
                   help="every open note, whatever game its page showed: for D'thorga Companion's own repository, which draws them all")
    b.add_argument("--session-start", action="store_true",
                   help="for one hook in the owner's own settings: --root is wherever the session opened, and only the owner's "
                        "repositories, by the games list, are told anything")
    b.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    b.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def _short(words):
    words = " ".join(words.split())
    return words if len(words) <= WORDS_SHOWN else words[:WORDS_SHOWN - 1] + "…"


def show_report(note):
    """One note whole, for the session that will deal with it."""
    report = Report(f"Screen note {note['id']}: " + ("a question" if note["kind"] == QUESTION else "something's off"))
    lines = [f"The owner's words: {' '.join(note['words'].split()) or '(none)'}",
             f"Page: {note['page']}" + (f" ({note['game']})" if note["game"] else "") + f", {note['address']}",
             f"When: {note['time']}, Companion {note['version']}",
             (f"Picture: {note['picture']}" if len(note["pictures"]) == 1 else
              f"Pictures, {len(note['pictures'])} parts from top to bottom: " + ", ".join(note["pictures"]))
             if note["pictures"] else "No picture was kept."]
    if note["resolved"]:
        lines.append(f"Dealt with {note['resolved']['time']}: {note['resolved']['how']}")
    report.section("The note", Bullets(lines))
    if note["shown"]:
        report.section("What the page said", Code(note["shown"].splitlines()))
    if not note["resolved"]:
        report.section("When it is dealt with",
                       Bullets([f"screen-notes resolve {note['id']} --how \"what was done, or the answer\"."]))
    return report


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    where = folder(environ)
    if args.report in ("show", "resolve", "reopen"):
        try:
            if args.report == "show":
                note = read_note(_note_folder(where, args.id))
                if note is None:
                    raise NoteError(f"note {args.id} could not be read")
            else:
                note = resolve(where, args.id, args.how) if args.report == "resolve" else reopen(where, args.id)
        except NoteError as refused:
            out.write((envelope_text("screen-notes", Report("Refused"), redact, {"ok": False, "refusal": str(refused)})
                       if args.json else f"Refused: {refused}") + "\n")
            return EXIT_REFUSED
        if args.report == "show":
            report = show_report(note)
            out.write((envelope_text("screen-notes", report, redact, {"note": note}) if args.json
                       else render_markdown(report, redact)) + "\n")
            return EXIT_OK
        report = Report(f"Screen note {note['id']} " + ("dealt with" if args.report == "resolve" else "open again"))
        report.section("The note", Bullets([f"{note['page']} ({note['game']}), {note['time']}: {_short(note['words']) or '(no words)'}"]))
        out.write((envelope_text("screen-notes", report, redact, {"note": note}) if args.json
                   else render_markdown(report, redact)) + "\n")
        return EXIT_OK
    if args.report == "brief":
        if args.every_game:
            found, game_name = notes(where), None
        elif args.session_start:
            found, game_name = session_start(notes(where), args.root, environ)
        else:
            found, game_name = concerning(notes(where), args.root, environ)
        report = brief_report(found, game_name)
        if args.json:
            out.write(envelope_text("screen-notes", report or Report("Screen notes: none open"), redact,
                                    {"repository": Path(args.root).resolve().name, "game": game_name, "open": len(found),
                                     "notes": found}) + "\n")
        elif report is not None:
            out.write(render_markdown(report, redact) + "\n")
        return EXIT_OK
    found = notes(where, include_resolved=args.all)
    open_count = sum(1 for n in found if n["resolved"] is None)
    report = Report(f"Screen notes: {open_count} open" + (f", {len(found) - open_count} dealt with" if args.all else ""))
    if found:
        report.section("Notes", Table(["Note", "Kind", "When", "Page", "Words", "Dealt with"],
                                      [[n["id"], n["kind"], n["time"], f"{n['page']} ({n['game']})" if n["game"] else n["page"],
                                        _short(n["words"]) or "(no words)",
                                        _short(n["resolved"]["how"]) if n["resolved"] else ""] for n in found]))
        report.section("Reading one", Bullets([
            "One note whole, with the page's own text where it was kept: screen-notes show ID.",
            "Each note's picture is picture.png in its folder, and a long page's further parts picture-2.png and on: read them to "
            "see the page as the owner saw it.",
            "A question wants an answer: tell the owner, and give it to resolve too, so the Companion shows it.",
            "When it is dealt with: screen-notes resolve ID --how \"what was done\"."]))
    else:
        report.section("Notes", Bullets(["Nothing flagged." if where.is_dir() else
                                         "Nothing flagged yet: the Companion has never saved a note here."]))
    out.write((envelope_text("screen-notes", report, redact, {"folder": str(where), "open": open_count, "notes": found})
               if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"list": {"question": "What has the owner flagged or asked about in the Companion?"},
                        "show": {},
                        "brief": {"question": "Which of the owner's screen notes concern this repository, as a session starts?"},
                        "resolve": {"effect": WRITES, "note": "writes resolved.json beside one note; nothing is deleted"},
                        "reopen": {"effect": WRITES, "note": "removes one note's resolved.json, so it is open again"}}}
