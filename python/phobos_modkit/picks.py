"""picks: the pictures and sounds waiting for the owner to pick one, each with its tries, and the owner's picks (1.83.0).

    picks list --root REPO [--root REPO ...]                          every pick, waiting ones first, with any answer
    picks answer --root REPO --id ID --pick TRY [--words W]           records the owner's pick (TRY is a try's id, or "none")
    picks answer --root REPO --id ID --pick A --pick B [--use all]    several tries, ranked in the order given (1.302.0)
    picks offer --root REPO --file PICK.json                          adds or replaces one waiting pick (for a repository's art tools)
    picks settle --root REPO --id ID                                  removes a pick once its answer is applied
    picks settle --root REPO --applied                                removes every answered pick whose try is in the game
    picks check --root REPO                                           the gate's step: refuses a file the reader would refuse (1.281.0)

Round two (1.125.0; the owner's answers of 23 Nov 2026 on D'thorga Companion's Decisions page): cards that ship as the same file
carry the same `slot` (that file, relative to the repository, never a folder: 1.349.0) and are **one pick**, so answering one answers them all; a pick
whose picked try is the file in use, byte for byte, is **in the game** and is settled by itself (`--applied`); `list` with no
`--root` reads **every repository on the games list**, and says which; `settle` says what it settled and with which answer.

A repository lists what waits in config/picks.json; its art tools offer a pick whenever they make tries for the owner to choose
from, so the owner picks on D'thorga Companion's Picks page instead of from cards in a conversation (the owner's choices of 23 Nov
2026: a file each repository keeps; a pick kept as an answer). Answers are appended, one JSON line each, to a file per repository in
the Companion's folder (companionPicksPath, PHOBOS_PICKS), as decisions' are; the last line for a pick decides, so a pick can be
changed. **An agent session or an art tool applies an answer** (exports the try, records it) **and settles the pick in the same
commit**, so the file holds only what still waits.

config/picks.json:

    {"schemaVersion": 1,
     "grounds": [{"name": "Soil", "colour": "#5C4C3A"}, {"name": "Dark stone", "colour": "#303034"}],
     "picks": [
       {"id": "billy-kettle", "title": "The billy kettle", "kind": "picture",
        "inUse": "mods/Thing/Textures/Kettle.png",
        "tries": [{"id": "3", "label": "Try 3", "path": "K:/art/cards/kettle/export/billy-kettle-3.png", "note": "4 loose specks"}],
        "context": "A redraw: the old one's spout was hidden.", "from": "assets/thing/requests/redraw.json", "asked": "2026-11-23"}]}

A try may have up to four other files to look at or hear beside it (1.176.0), never shipped: `"also": [{"label": "Highs moved down",
"path": ...}]`, such as a sound's copy for an ear that loses the high notes, or its picture.

Several tries may be picked, ranked (1.302.0; the owner, 22 Dec 2026: "the ability to choose multiple things", "the ability to
rank those multiple choices, too", and of what they mean, "the ability to choose from any of those"): an answer keeps its top
try as `pick`, so a tool that reads one pick reads it as ever, the whole order as `ranked`, and as `use` what the owner meant:
`top`, the first ships and the rest are runners-up that steer the next tries, or `all`, every one ships, as variants, in that
order.

A path is the repository's own (relative) or anywhere on this PC (absolute); the list says whether each file is there. `kind` is
"picture" or "sound". Grounds are colours a game's pictures are seen on, offered beside the Companion's own. No game in it.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from . import design_progress, file_lock, games_list
from .gate import tree
from .manifest import READS, WRITES
from .paths import companion_data, resolve
from .report import Bullets, Report, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FAILED, EXIT_USAGE, EXIT_REFUSED = 0, 1, 2, 3
ANSWERS = ("companionPicksPath", "PHOBOS_PICKS")
CONFIG = Path("config") / "picks.json"
SCHEMA_VERSION = 1
ANSWER_FORMAT = 1
NONE = "none"
TOP, ALL = "top", "all"
USES = (TOP, ALL)
KINDS = ("picture", "sound")
ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,79}$")
COLOUR = re.compile(r"^#[0-9A-Fa-f]{6}$")
# A file's name with an ending. A folder such as Textures or a game version's 1.7 has none.
ONE_FILE = re.compile(r"[^/]\.(?!\d+$)\w+$")
MAX_TEXT = 2000
MAX_WORDS = 4000
MAX_TRIES = 40
MAX_GROUNDS = 6
MAX_ALSO = 4


class PickError(ValueError):
    """A request or a file this command refuses, with the reason in words."""


def answers_file(root, environ=None):
    """The owner's picks for a repository: companionPicksPath (a folder), else picks/<repository>.jsonl in the Companion's folder."""
    folder = resolve(*ANSWERS, companion_data(environ) / "picks", None, environ)
    return Path(folder) / f"{Path(root).resolve().name}.jsonl"


def _text(value, limit=MAX_TEXT):
    return value.strip()[:limit] if isinstance(value, str) else ""


def _path(root, value):
    """A try's or the picture in use's file, made absolute: the repository's own when relative."""
    if not isinstance(value, str) or not value.strip():
        return None
    path = Path(value.strip())
    return path if path.is_absolute() else Path(root).resolve() / path


def _also(found, where):
    """The other files of a try, tidied: each a label and a path."""
    also = found.get("also") or []
    if not isinstance(also, list) or len(also) > MAX_ALSO:
        raise PickError(f"{where} may have up to {MAX_ALSO} other files to look at or hear beside it (also)")
    tidied = [{"label": _text(one.get("label"), 120), "path": _text(one.get("path"), 1000)} for one in also if isinstance(one, dict)]
    if len(tidied) != len(also) or not all(one["label"] and one["path"] for one in tidied):
        raise PickError(f"each other file of {where} needs a label and a path: {also}")
    return tidied


def _slot(pick_id, value, reading=False):
    """The one file a pick ships as, checked; None without one. **Cards of one slot are one pick**, so a folder there makes unrelated
    pictures answer each other (1.349.0; phobos-rimworld, 28 Dec 2026: two sheets for one folder, and picking one refused the other
    unseen). It is refused where a card is written; in a file already written it is no slot, so each card stands alone and is seen."""
    slot = _text(value, 400).replace("\\", "/")
    if not slot:
        return None
    if slot.startswith("/") or ".." in slot.split("/") or ":" in slot:
        raise PickError(f"{pick_id}: its slot is the file it ships as, inside the repository, not {slot!r}")
    if ONE_FILE.search(slot):
        return slot
    if reading:
        return None
    raise _a_folder(pick_id, slot)


def _a_folder(pick_id, slot):
    return PickError(f"{pick_id}: its slot is a folder, not a file: {slot!r}. Give the one file the pick would become, with its ending, "
                     f"such as '{slot.rstrip('/')}/Name.png'; or leave slot out when it becomes several files, or a session has to put it in")


def check_pick(item, where="a pick", reading=False):
    """One pick, checked and tidied; raises PickError in words. Paths stay as written. `reading` is for a file already written, where
    a slot that is a folder is left out rather than refused (`_slot`)."""
    pick_id = item.get("id") if isinstance(item, dict) else None
    if not isinstance(pick_id, str) or not ID.match(pick_id):
        raise PickError(f"{where} needs an id of lower-case letters, digits, dots, hyphens and underscores: {item}")
    kind = item.get("kind")
    if kind not in KINDS:
        raise PickError(f"{pick_id}: kind is 'picture' or 'sound', not {kind!r}")
    slot = _slot(pick_id, item.get("slot"), reading)
    tries, seen = [], set()
    for found in item.get("tries") or []:
        try_id = found.get("id") if isinstance(found, dict) else None
        if not isinstance(try_id, str) or not ID.match(try_id) or try_id == NONE or try_id in seen:
            raise PickError(f"{pick_id}: each try needs a unique id (not 'none'): {found}")
        if not _text(found.get("path"), 1000):
            raise PickError(f"{pick_id}: try {try_id} has no path")
        seen.add(try_id)
        also = _also(found, f"{pick_id}'s try {try_id}")
        tries.append({"id": try_id, "label": _text(found.get("label"), 120) or f"Try {try_id}",
                      "path": _text(found.get("path"), 1000), "note": _text(found.get("note"), 400), **({"also": also} if also else {})})
    if not tries:
        raise PickError(f"{pick_id} has no tries to pick from")
    if len(tries) > MAX_TRIES:
        raise PickError(f"{pick_id} has more than {MAX_TRIES} tries")
    picked = {"id": pick_id, "title": _text(item.get("title"), 200) or pick_id, "kind": kind,
              "inUse": _text(item.get("inUse"), 1000) or None, "tries": tries, "context": _text(item.get("context")),
              "from": _text(item.get("from"), 400), "asked": _text(item.get("asked"), 40)}
    if offered := _text(item.get("offered"), 40):
        picked["offered"] = offered
    slices = design_progress.parse_slices(item.get("slices"))
    if slices is None:
        raise PickError(f"{pick_id}: its slices must be a list of slice IDs, as [\"wi-s2\", \"wi-s3.1\"]")
    if slices:
        # 1.284.0 (phobos-rimworld's slice dp-s2, DP6): the design slices this pick blocks.
        picked["slices"] = slices
    if slot is not None:
        picked["slot"] = slot
    return picked


def read_file(root):
    """(grounds, picks) from config/picks.json, checked; ([], []) without one. Raises on a malformed one."""
    path = Path(root) / CONFIG
    if not path.is_file():
        return [], []
    return parse_file(path.read_text(encoding="utf-8"), path)


def parse_file(text, where=CONFIG, reading=True):
    """(grounds, picks) in a config/picks.json's text, checked as read_file checks them; raises PickError with the reason (1.281.0:
    split out so the gate can read what is staged, `check`, which also refuses a slot that is a folder: `reading` False)."""
    path = where
    try:
        data = json.loads(text)
    except ValueError as error:
        raise PickError(f"{path} could not be read: {error}") from None
    if not isinstance(data, dict):
        raise PickError(f"{path} is not a picks file")
    grounds = []
    for ground in (data.get("grounds") or [])[:MAX_GROUNDS]:
        if isinstance(ground, dict) and _text(ground.get("name"), 60) and COLOUR.match(str(ground.get("colour", ""))):
            grounds.append({"name": _text(ground["name"], 60), "colour": ground["colour"].upper()})
    picks, seen = [], set()
    for item in data.get("picks") or []:
        pick = check_pick(item, f"{path}: a pick", reading)
        if pick["id"] in seen:
            raise PickError(f"{path}: {pick['id']} is offered twice")
        seen.add(pick["id"])
        picks.append(pick)
    return grounds, picks


def check(root, environ=None):
    """(the number of picks, the tree read) of config/picks.json read as the reader reads it, for the gate (1.281.0): the working
    tree, or what is staged when the commit guard asks; (None, tree) without one. Raises PickError with the reason, and for a slot
    that is a folder too, which the reader only leaves out (1.349.0)."""
    text, kind = tree.one_text(root, CONFIG.as_posix(), environ)
    if text is None:
        return None, kind
    found = parse_file(text, CONFIG.as_posix(), reading=False)[1]
    # 1.284.0 (DP6): a slice no design list holds is refused, read from the same tree.
    wrong = design_progress.unknown_slices(root, [(p["id"], s) for p in found for s in p.get("slices", [])], environ)
    if wrong:
        raise PickError(f"{CONFIG.as_posix()}: {wrong[0]}")
    return len(found), kind


def file_text(grounds, picks):
    """config/picks.json as it is written, for a tool whose files are put in place by someone else (1.176.0)."""
    return json.dumps({"schemaVersion": SCHEMA_VERSION, "grounds": grounds, "picks": picks}, indent=2, ensure_ascii=False) + "\n"


def write_file(root, grounds, picks):
    path = Path(root) / CONFIG
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".json.partial")
    partial.write_text(file_text(grounds, picks), encoding="utf-8", newline="\n")
    # Retried while another program holds the file a moment (1.103.1: the Companion or a sync reading it refused the swap, and an
    # art tool's offers stopped part-way).
    file_lock.patiently(lambda: partial.replace(path))


def read_answers(path):
    """{pick id: the last answer for it}; lines that cannot be read are skipped."""
    found = {}
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return found
    for line in lines:
        try:
            answer = json.loads(line)
        except ValueError:
            continue
        if isinstance(answer, dict) and isinstance(answer.get("id"), str) and isinstance(answer.get("pick"), str):
            found[answer["id"]] = {"pick": answer["pick"], "ranked": _ranked_read(answer), "use": _use_read(answer),
                                   "words": _text(answer.get("words"), MAX_WORDS), "time": _text(answer.get("time"), 40)}
    return found


def _ranked_read(answer):
    """The tries an answer picked, best first (1.302.0); an answer of one pick, as every answer before, is that one alone."""
    ranked = answer.get("ranked")
    if isinstance(ranked, list) and ranked and all(isinstance(one, str) for one in ranked) and ranked[0] == answer["pick"]:
        return ranked[:MAX_TRIES]
    return [] if answer["pick"] == NONE else [answer["pick"]]


def _use_read(answer):
    return answer.get("use") if answer.get("use") in USES else TOP


def ranked_of(pick):
    """A pick's tries in the owner's order, checked: a try's id, or a list of them best first; "none" stands alone. Raises."""
    ranked = [pick] if isinstance(pick, str) else list(pick or [])
    if not ranked or not all(isinstance(one, str) and one for one in ranked):
        raise PickError("name at least one try, or 'none'")
    if NONE in ranked and len(ranked) > 1:
        raise PickError("'none' is an answer alone, never ranked beside a try")
    if len(set(ranked)) != len(ranked):
        raise PickError(f"a try is ranked once: {', '.join(ranked)}")
    return ranked


def moment(text):
    """An ISO time, in UTC when it names no zone; None when it cannot be read. Read by decisions.py too (1.348.0)."""
    try:
        found = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


def answers_for(root, picks, environ=None):
    """The answer to each of these picks, by its id. One given before the pick was last offered is none: it was to other tries
    (1.176.0; a picture asked for again, after "none of these", came back already answered)."""
    found = read_answers(answers_file(root, environ))
    given = {}
    for pick in picks:
        answered, offered = found.get(pick["id"]), moment(pick.get("offered"))
        at = moment(answered["time"]) if answered else None
        if answered and not (offered and at and at < offered):
            given[pick["id"]] = answered
    return given


def _digest(path):
    hasher = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            hasher.update(block)
    return hasher.hexdigest()


def in_game(root, pick, answer):
    """Whether a pick's answer is applied: its picked try's file is the file in use, byte for byte (1.125.0)."""
    if not answer or answer.get("pick") in (None, NONE):
        return False
    if answer.get("use") == ALL and len(answer.get("ranked") or []) > 1:
        # 1.302.0: several files ship, as variants; the session that ships them settles the pick.
        return False
    in_use = _path(root, pick.get("inUse"))
    chosen = next((t for t in pick["tries"] if t["id"] == answer["pick"]), None)
    tried = _path(root, chosen["path"]) if chosen else None
    if not (in_use and tried and in_use.is_file() and tried.is_file()):
        return False
    try:
        return in_use.stat().st_size == tried.stat().st_size and _digest(in_use) == _digest(tried)
    except OSError:
        return False


def _found(root, item):
    path = _path(root, item["path"])
    return {"path": str(path), "there": path.is_file()}


def listed(root, environ=None):
    """The repository's grounds and picks, waiting ones first; each file made absolute with whether it is there, any answer, and
    whether that answer is already in the game."""
    grounds, picks = read_file(root)
    answers = answers_for(root, picks, environ)
    found = []
    for pick in picks:
        in_use = _path(root, pick["inUse"])
        tries = []
        for item in pick["tries"]:
            tries.append({**item, **_found(root, item), **({"also": [{**one, **_found(root, one)} for one in item["also"]]}
                                                           if item.get("also") else {})})
        given = answers.get(pick["id"])
        found.append({**pick, "inUse": str(in_use) if in_use else None, "inUseThere": bool(in_use and in_use.is_file()),
                      "tries": tries, "answer": given, "inGame": in_game(root, pick, given)})
    return grounds, sorted(found, key=lambda p: p["answer"] is not None)


def answer(root, pick_id, pick, words=None, environ=None, now=None, use=TOP):
    """Appends the owner's pick: a try's id, "none", or several tries best first (1.302.0), with `use` saying whether the top one
    ships ("top") or every one, as variants ("all"); refuses an unknown pick or try. Returns the answer."""
    found = next((p for p in read_file(root)[1] if p["id"] == pick_id), None)
    if found is None:
        raise PickError(f"{Path(root).resolve().name} has no waiting pick {pick_id!r}")
    ranked = ranked_of(pick)
    if use not in USES:
        raise PickError(f"use is 'top' (the first ships) or 'all' (every one ships), not {use!r}")
    tries = [t["id"] for t in found["tries"]]
    for one in ranked:
        if one != NONE and one not in tries:
            raise PickError(f"{one!r} is not one of {pick_id}'s tries")
    pick = ranked[0]
    time = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")
    line = {"format": ANSWER_FORMAT, "id": pick_id, "pick": pick, "words": _text(words, MAX_WORDS), "time": time}
    if len(ranked) > 1:
        line["ranked"], line["use"] = ranked, use
    lines = [line]
    # One pick per file (1.125.0): the other cards of the same slot are answered with it, as not the one shipped.
    if found.get("slot"):
        line["slot"] = found["slot"]
        for other in read_file(root)[1]:
            if other["id"] != pick_id and other.get("slot") == found["slot"]:
                said = (f"The same file was picked in {pick_id}: {pick}" if pick != NONE else (_text(words, MAX_WORDS) or
                        f"None of the tries for {found['slot']}"))
                lines.append({"format": ANSWER_FORMAT, "id": other["id"], "pick": NONE, "words": said, "time": time,
                              "slot": found["slot"], "by": pick_id})
    path = answers_file(root, environ)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        for written in lines:
            handle.write(json.dumps(written, ensure_ascii=False) + "\n")
    line["alsoAnswered"] = [written["id"] for written in lines[1:]]
    return line


def offer(root, item, grounds=None, now=None):
    """Adds one waiting pick, or replaces the one with its id (tries made again); grounds, when given, replace the file's. For a
    repository's art tools. Refuses to replace a pick of the other kind (a sound under a picture's id), and a slot that is a folder
    (1.349.0). Returns the pick as kept."""
    pick = check_pick(item)
    if pick.get("slot") and (Path(root) / pick["slot"]).is_dir():
        raise _a_folder(pick["id"], pick["slot"])
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    pick["asked"] = pick["asked"] or now.date().isoformat()
    pick["offered"] = now.isoformat(timespec="seconds")
    kept_grounds, picks = read_file(root)
    other = next((p for p in picks if p["id"] == pick["id"] and p["kind"] != pick["kind"]), None)
    if other is not None:
        # 1.103.1: a sound offered under a picture's id replaced the picture, which then never reached the owner.
        raise PickError(f"{pick['id']} is already waiting as a {other['kind']}; a {pick['kind']} needs an id of its own")
    if grounds is not None:
        kept_grounds = [g for g in grounds if isinstance(g, dict) and COLOUR.match(str(g.get("colour", "")))][:MAX_GROUNDS]
    picks = [p for p in picks if p["id"] != pick["id"]] + [pick]
    write_file(root, kept_grounds, picks)
    return pick


def settle(root, pick_id, environ=None):
    """Removes a pick once its answer is applied; refuses one not waiting, saying so. Returns the answer it was settled with, or
    None when none was recorded (1.125.0: a settle used to say nothing)."""
    grounds, picks = read_file(root)
    if not any(p["id"] == pick_id for p in picks):
        raise PickError(f"{Path(root).resolve().name} has no waiting pick {pick_id!r}: it is settled already, or was never offered")
    given = answers_for(root, picks, environ).get(pick_id)
    write_file(root, grounds, [p for p in picks if p["id"] != pick_id])
    return given


def settle_applied(root, environ=None):
    """Settles every answered pick that is in the game (1.125.0; the owner's choice: "Settle it by itself"), and the other cards
    of its slot. Returns [(id, answer)] for each settled."""
    grounds, picks = read_file(root)
    answers = answers_for(root, picks, environ)
    applied = {p["id"] for p in picks if in_game(root, p, answers.get(p["id"]))}
    slots = {p["slot"] for p in picks if p["id"] in applied and p.get("slot")}
    gone = {p["id"] for p in picks if p["id"] in applied or (p.get("slot") in slots and answers.get(p["id"]))}
    if gone:
        write_file(root, grounds, [p for p in picks if p["id"] not in gone])
    return [(pick_id, answers.get(pick_id)) for pick_id in sorted(gone)]


def roots_to_read(given, environ=None):
    """The repositories `list` reads: those named; else every one on the games list (1.125.0), else the current folder. Returns
    (roots, where they came from)."""
    if given:
        return list(given), "named"
    try:
        listed_roots = [entry.folder for entry in games_list.entries(games_list.games_file(None, environ))]
    except games_list.GamesListError:
        listed_roots = []
    return (listed_roots, "games list") if listed_roots else (["."], "this folder")


def _parser():
    p = argparse.ArgumentParser(prog="picks", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("list", help="every pick, waiting ones first, with any answer")
    s.add_argument("--root", action="append", default=[],
                   help="a repository (repeatable; default: every repository on the games list, else the current folder)")
    a = sub.add_parser("answer", help="records the owner's pick")
    a.add_argument("--root", required=True, help="the repository the pick belongs to")
    a.add_argument("--id", required=True, help="the pick")
    a.add_argument("--pick", required=True, action="append",
                   help="the chosen try's id, or 'none' (say why with --words); repeat it for several, best first")
    a.add_argument("--use", choices=USES, default=TOP,
                   help="with several: 'top', the first ships and the rest steer the next tries, or 'all', every one ships, as variants")
    a.add_argument("--words", help="anything the owner added")
    o = sub.add_parser("offer", help="adds or replaces one waiting pick")
    o.add_argument("--root", required=True, help="the repository")
    o.add_argument("--file", required=True, help="a JSON file holding one pick, as config/picks.json holds them")
    t = sub.add_parser("settle", help="removes a pick once its answer is applied")
    t.add_argument("--root", required=True, help="the repository")
    t.add_argument("--id", help="the pick (or --applied)")
    t.add_argument("--applied", action="store_true", help="every answered pick whose try is in the game, byte for byte")
    c = sub.add_parser("check", help="the gate's step: exit 1, with the reader's reason, when it would refuse config/picks.json")
    c.add_argument("--root", required=True, help="the repository")
    for parser in (s, a, o, t, c):
        parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()

    def write(report, data):
        out.write((envelope_text("picks", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")

    if args.report == "check":
        try:
            count, kind = check(args.root, environ)
        except (PickError, tree.TreeError, OSError, UnicodeDecodeError) as refused:
            write(Report(f"Refused: {refused}", ["The Picks page can't show these picks as they were meant, so put the file right "
                                                 "before committing."]), {"ok": False, "refusal": str(refused)})
            return EXIT_FAILED
        where = "as staged" if kind == tree.STAGED else "in the working tree"
        found = f"no {CONFIG.as_posix()}" if count is None else f"{count} picks read"
        write(Report(f"Picks file: {found} {where}"), {"ok": True, "picks": count, "tree": kind})
        return EXIT_OK
    try:
        if args.report == "answer":
            line = answer(args.root, args.id, args.pick, args.words, environ, use=args.use)
            report = Report(f"Picked: {args.id}, {_ranked_words(line)}")
            if line["alsoAnswered"]:
                report.lines.append(f"The same file's other cards are answered with it: {', '.join(line['alsoAnswered'])}.")
            write(report, {"ok": True, "answer": line})
            return EXIT_OK
        if args.report == "offer":
            try:
                item = json.loads(Path(args.file).read_text(encoding="utf-8"))
            except (OSError, ValueError) as error:
                raise PickError(f"{args.file} could not be read: {error}") from None
            pick = offer(args.root, item)
            write(Report(f"Offered: {pick['id']}, {len(pick['tries'])} tries"), {"ok": True, "pick": pick})
            return EXIT_OK
        if args.report == "settle":
            if args.applied:
                settled = settle_applied(args.root, environ)
                report = Report(f"Settled {len(settled)} picks already in the game" if settled else "Nothing to settle: no "
                                "answered pick is in the game yet")
                report.lines.extend(f"Settled {pick_id} ({_answer_words(given)})" for pick_id, given in settled)
                write(report, {"ok": True, "settled": [pick_id for pick_id, _ in settled]})
                return EXIT_OK
            if not args.id:
                raise PickError("name the pick with --id, or settle every one in the game with --applied")
            given = settle(args.root, args.id, environ)
            write(Report(f"Settled {args.id} ({_answer_words(given)})"), {"ok": True, "id": args.id, "answer": given})
            return EXIT_OK
        roots, came_from = roots_to_read(args.root, environ)
        repositories = [_each(root, environ) for root in roots]
    except PickError as refused:
        # 1.125.0: the reason in the title too, so a refused settle never says only "Refused".
        write(Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    waiting = sum(1 for r in repositories for p in r["picks"] if p["answer"] is None)
    report = Report(f"Picks: {waiting} waiting")
    report.lines.append(f"Read from {came_from}: " + ", ".join(
        r["repository"] + ("" if r["hasFile"] else " (no config/picks.json)") for r in repositories) + ".")
    for repository in repositories:
        if repository.get("refusal"):
            report.section(f"{repository['repository']}: its picks file is refused", Bullets([
                repository["refusal"], "None of its picks can be shown until the file is put right"]))
        if repository["picks"]:
            # The owner's words with the pick (1.123.1): a "none" with a reason, or a wish beside a pick, was read by nobody.
            report.section(repository["repository"], Bullets([
                f"{p['id']}: {p['title']} ({p['kind']}, {len(p['tries'])} tries)"
                + (f" [slot {p['slot']}]" if p.get("slot") else "")
                + (f" [blocks slice {', '.join(p['slices'])}]" if p.get("slices") else "")
                + (f" PICKED {_ranked_words(p['answer'])}" if p["answer"] else " waiting")
                + (" IN THE GAME" if p.get("inGame") else "")
                + (f': "{p["answer"]["words"]}"' if p["answer"] and p["answer"].get("words") else "") for p in repository["picks"]]))
    write(report, {"waiting": waiting, "readFrom": came_from, "repositories": repositories})
    return EXIT_OK


def _each(root, environ):
    """One repository's entry for `list`: its grounds and picks, or, when its file is refused, none and the reason (1.282.0; as
    decisions' list since 1.281.0: one repository's bad pick emptied the whole Picks page)."""
    entry = {"repository": Path(root).resolve().name, "root": str(Path(root).resolve())}
    try:
        entry["grounds"], entry["picks"] = listed(root, environ)
    except PickError as refused:
        entry["grounds"], entry["picks"], entry["refusal"] = [], [], str(refused)
    entry["hasFile"] = (Path(root) / CONFIG).is_file()
    return entry


def _ranked_words(given):
    """An answer's tries in words: one alone, or the order and what it means (1.302.0)."""
    ranked = given.get("ranked") or [given["pick"]]
    if len(ranked) < 2:
        return given["pick"]
    meant = "every one ships, in this order" if given.get("use") == ALL else "the first ships, the rest are runners-up"
    return f"{', then '.join(ranked)} ({meant})"


def _answer_words(given):
    if not given:
        return "no answer was recorded"
    return "none of the tries" if given["pick"] == NONE else f"picked {_ranked_words(given)}"


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"list": {"question": "Which pictures and sounds are waiting for the owner to pick one?",
                                 "surface": "picks"},
                        "check": {"question": "Would the kit read this repository's picks file, as it is or as staged?"},
                        "answer": {"effect": WRITES, "surface": "picks", "note": "appends the owner's pick to the Companion's picks file"},
                        "offer": {"effect": WRITES, "note": "adds a waiting pick to the repository's config/picks.json"},
                        "settle": {"effect": WRITES, "surface": "picks",
                                   "note": "removes an applied pick, or with --applied every one in the game, from the repository's "
                                           "config/picks.json"}}}
