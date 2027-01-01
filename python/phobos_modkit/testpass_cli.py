"""test-pass: what a repository's in-game test list is waiting for, from the game's seen-in-play notes and the owner's verdicts.

    test-pass report --root REPO              rows waiting for the owner, rows the game has seen working, verdicts not yet written
    test-pass apply --root REPO               what apply would write into the test list (a preview)
    test-pass apply --root REPO --apply       write it
    test-pass apply --verdict "55:partial:the landing only" --apply
                                              write a verdict the owner gave in conversation
    test-pass code --root REPO                where the code notes each row's keys, and in which method (1.36.0)
    test-pass brief --root REPO --since REV   a short list for the owner at a session's end: a few rows of its work (1.293.0)
    test-pass brief --root REPO --taken-back  rows a fault took back, for a session's start; says nothing when there are none (1.315.0)
    test-pass claims --root REPO --rows ID    a row's words and claims, with the fingerprints the map holds (1.315.0)

The repository's config/test-evidence.json names the test list and maps rows to evidence: keys, narrowed by a case or the detail,
with the figures they should show, in parts, with rules on the order of notes. The notes file comes from --seen, or from the game the
config names (its adapter knows where the mod writes it). Verdicts come from --verdicts, the environment variable
PHOBOS_TEST_VERDICTS, a settings file's companionTestVerdictsPath, or D'thorga Companion's own folder; the owner's decisions on notes
no row names from --decisions, PHOBOS_TEST_KEY_DECISIONS, companionTestKeyDecisionsPath or the same folder. A note never passes a
row; only a verdict does. A row may be accepted without one, by proof or as seen often, and says which (1.315.0). apply writes only
inside the test list.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime, timezone
from importlib import import_module
import json
import os
from pathlib import Path
import sys

from . import cache as derived, changes, checks as check_engine, checks_live, connections, testpass, testpass_accept, testpass_brief, testpass_spot, \
    testpass_code, testpass_saved, testpass_tally, known_rows, products
from .progress import Progress
from .manifest import READS, WRITES
from .paths import COMPANION_ID, companion_data, resolve  # noqa: F401  (COMPANION_ID: read by callers)
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
VERDICTS = ("companionTestVerdictsPath", "PHOBOS_TEST_VERDICTS")
DECISIONS = ("companionTestKeyDecisionsPath", "PHOBOS_TEST_KEY_DECISIONS")
_DECIDED = {"make-row": "make a row", "no-row": "no row needed"}




def companion_verdicts(repository, environ=None):
    """D'thorga Companion's verdicts file for a repository, by its folder's name, whatever path a setting names for another."""
    return companion_data(environ) / "test-verdicts" / f"{repository}.jsonl"


def verdicts_path(root, explicit=None, environ=None, settings=None):
    """The owner's verdicts for this repository: one JSON-lines file per repository, named after its folder."""
    default = companion_verdicts(Path(root).resolve().name, environ)
    return resolve(*VERDICTS, default, explicit, environ, settings)


def decisions_path(root, explicit=None, environ=None, settings=None):
    """The owner's decisions on notes no row names, beside the verdicts: one JSON-lines file per repository."""
    default = companion_data(environ) / "test-key-decisions" / f"{Path(root).resolve().name}.jsonl"
    return resolve(*DECISIONS, default, explicit, environ, settings)


def seen_paths(config, explicit, environ=None, settings=None):
    if explicit:
        return [Path(p) for p in explicit]
    game = config.get("game")
    if not game:
        return []
    try:
        paths = import_module(f".games.{game}.paths", __package__)
    except ImportError:
        return []
    finder = getattr(paths, "seen_in_play_path", None)
    found = [Path(finder(None, environ, settings))] if finder else []
    # Live checks' figures (1.134.0), kept in the kit's cache because a snapshot is not kept.
    live = checks_live.live_notes_path(game, environ, settings)
    return found + ([live] if live.is_file() else [])


def _parser():
    p = argparse.ArgumentParser(prog="test-pass", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", required=True)
    for name, helptext in (("report", "rows waiting for the owner, rows accepted or taken back, rows seen working, verdicts not yet written"),
                           ("apply", "write verdicts, accepted rows and seen-working notes into the test list; a preview without --apply"),
                           ("brief", "a short list for the owner at a session's end: a few rows of its work, for a yes or no")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("--root", help="the repository (default: the current folder)")
        s.add_argument("--seen", action="append", help="a seen-in-play notes file (repeatable; default: from the config's game)")
        s.add_argument("--verdicts", help="the owner's verdicts file (default: D'thorga Companion's, for this repository)")
        s.add_argument("--decisions", help="the owner's decisions on notes no row names (default: D'thorga Companion's)")
        s.add_argument("--settings", help="a JSON settings file naming paths")
        s.add_argument("--verdict", action="append", default=[], metavar="ROW:WORD[:NOTE]",
                       help="a verdict the owner gave in conversation (WORD passed, partial, failed or taken-back; repeatable)")
        s.add_argument("--no-saves", action="store_true",
                       help="leave out the saves' histories, when the evidence map names them (1.121.0); faster")
        s.add_argument("--saves", type=int, metavar="N",
                       help="read the newest N saves this time, not the map's number, so what older ones show is remembered too (1.355.0)")
        s.add_argument("--fresh", action="store_true",
                       help="read the whole notes file again, whatever is kept of it (1.313.0); slower, the same answer")
        if name == "brief":
            s.add_argument("--since", metavar="REV",
                           help="the commit the session's work started from: rows the test list gained or changed since")
            s.add_argument("--rows", action="append", default=[], metavar="ID[,ID]", help="rows to list by number (repeatable)")
            s.add_argument("--taken-back", action="store_true",
                           help="only the rows a fault took back; prints nothing when there are none (1.315.0)")
            s.add_argument("--top", type=int, default=testpass_brief.TOP,
                           help=f"rows in the list (default {testpass_brief.TOP})")
        else:
            s.add_argument("--all", action="store_true", help="list every row, not only those waiting")
            s.add_argument("--top", type=int, default=40, help="rows per table (default 40)")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
        if name == "apply":
            s.add_argument("--apply", action="store_true", help="write the test list; without it, only show what would change")
    s = sub.add_parser("claims", help="rows' words and claims, with the fingerprints the evidence map holds, and what each waits for")
    s.add_argument("--root", help="the repository (default: the current folder)")
    s.add_argument("--rows", action="append", default=[], metavar="ID[,ID]",
                   help="rows to show by number (repeatable; default: every row whose claims are written)")
    s.add_argument("--top", type=int, default=40, help="rows to list (default 40)")
    s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    s = sub.add_parser("code", help="where the code notes each row's keys, and in which method, function or type")
    s.add_argument("--root", help="the repository (default: the current folder)")
    s.add_argument("--top", type=int, default=40, help="places to list (default 40)")
    s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def code_report(root, config, environ, top):
    """Where the code notes each row's keys: the places, and the keys the code never writes as the map names them."""
    conn = connections.open_graph(root, environ, None, Progress(environ))
    try:
        found = testpass_code.places(root, config, conn)
    finally:
        conn.close()
    missing = testpass_code.unplaced(config, found)
    rows = sorted({r for p in found for r in p["rows"]}, key=testpass_code._row_order)
    report = Report(f"Test list code: {len(found):,} places note keys for {len(rows):,} rows")
    report.section("Places", Table(["Key", "Where", "In", "Rows"],
                                   [[p["key"] + ("*" if p["prefix"] else ""), f"{p['file']}:{p['line']}",
                                     p["thing"]["name"] if p["thing"] else "-", ", ".join(p["rows"])] for p in found[:top]],
                                   total=len(found)))
    if missing:
        report.section("Keys no code writes as named", Bullets(missing[:top]))
    return report, {"doc": config["doc"], "places": found, "unplaced": missing}


def claims_report(root, config, ids, top):
    """Rows' claims and the fingerprints that go with them (1.315.0): what a session writing or checking claims copies into the map."""
    rows = testpass.parse_rows((root / config["doc"]).read_text(encoding="utf-8"))
    written = testpass.parse_all_claims(config)
    chosen = [r for r in rows if (r.id in ids if ids else r.id in written)]
    report = Report(f"Claims: {len(chosen):,} rows, {len(written):,} of {len(rows):,} rows have theirs written")
    missing = [i for i in ids if i not in {r.id for r in rows}]
    if missing:
        report.lines.append("Not in the test list: " + ", ".join(missing) + ".")
    found = []
    for row in chosen:
        claims = written.get(row.id)
        state = testpass_accept.claims_state(row, claims)
        found.append({"id": row.id, "title": row.title, "words": testpass_accept.words_of(row), "claims": testpass_accept.fingerprint(row),
                      "checked_as": testpass_accept.agreed(row, claims.parts) if claims else None, "state": state,
                      "read": claims.read_by if claims else "", "checked_by": claims.checked_by if claims else "",
                      "clean": list(claims.clean) if claims else [], "owner": claims.owner if claims else {},
                      "needs": claims.needs if claims else {}})
    if found:
        report.section("Fingerprints", Table(
            ["#", "Row", "\"claims\"", "\"checked\": \"as\"", "Stands"],
            [[f["id"], f["title"], f["claims"], f["checked_as"] or "-", testpass_accept.CLAIM_WORDS[f["state"]]] for f in found[:top]],
            total=len(found)))
        report.lines.append("\"claims\" says which words were read. The second reader, never the one who wrote them, puts their name in "
                            "\"checked\" with the fingerprint beside it; a change to the row's words or its evidence undoes both.")
    problems = testpass_accept.new_row_problems(config, rows)
    if problems:
        report.section("New rows without what they need", Bullets(problems[:top]))
    return report, {"doc": config["doc"], "rows": found, "missing": missing, "problems": problems}


def _version(version):
    return ".".join(str(n) for n in version)


def _figures(values):
    return ", ".join(f"{k} {v:g}" for k, v in sorted(values.items())) or "no figures"


def _note_data(note):
    return {"key": note.key, "time": note.time, "mod": note.mod, "version": note.version, "detail": note.detail, "on": note.on,
            "kind": note.kind, "variant": note.variant, "values": note.values, "tick": note.tick, "source": note.source or "game",
            "failed": note.failed}


def _kinds_words(kinds):
    """"1 kind: L-ATV", "2 kinds: L-ATV, M1075 HEMTT"."""
    return f"{len(kinds)} kind{'' if len(kinds) == 1 else 's'}: " + ", ".join(kinds)[:70]


def _parts_words(check):
    """"2 of 3: wet brakes, air filter" for a row in parts; empty for a row of one."""
    if check is None or len(check.parts) < 2:
        return ""
    return f"{len(check.seen_parts)} of {len(check.parts)}: " + ", ".join(p.name for p in check.seen_parts)


def _row_data(row, evidence):
    verdict = evidence.verdicts.get(row.id)
    check = evidence.checks.get(row.id)
    return {"id": row.id, "section": row.section, "title": row.title, "status": row.status,
            "cells": dict(zip(row.columns, row.cells)),
            "seen": [{"key": s.key, "first": s.first, "last": s.last, "count": s.count, "mod": s.mod, "version": s.version,
                      "detail": s.detail} for s in evidence.sightings(row.id)],
            "evidence_keys": evidence.keys(row.id),
            "parts": [] if check is None else [
                {"name": p.name, "state": p.state, "seen": p.good, "expected": p.expected, "faults": p.fault,
                 "off": [_note_data(n) for n in p.off_last[-3:]], "stale": p.stale,
                 "stale_version": p.stale_version}
                for p in check.parts],
            "kinds": [] if check is None else check.kinds,
            "steady": _steady_data(evidence.steadiness(row.id)),
            "standing": _standing_data(evidence.standing.get(row.line)),
            "versions": {m: _version(v) for m, v in sorted(evidence.versions.get(row.line, {}).items())},
            "order_problems": [_order_data(o) for o in evidence.order if o.row == row.id],
            "verdict": None if verdict is None else {"verdict": verdict.verdict, "time": verdict.time, "note": verdict.note,
                                                     "via": verdict.via, "versions": verdict.versions},
            "pending": evidence.pending(row)}


def _standing_data(standing):
    """How a row with no verdict stands (1.315.0), or None for one with a verdict or no evidence mapped. `way` is "proof", "often" or
    null; accepted is never passed."""
    if standing is None:
        return None
    return {"way": standing.way or None, "text": standing.text().strip("*") if standing.way else None, "but_for": standing.but_for,
            "owner": standing.owner,
            "claims": standing.claims, "claims_state": standing.state, "short": standing.short if not standing.way else {},
            "taken_back": standing.taken_back, "by_owner": standing.by_owner, "mod": standing.mod, "version": standing.version,
            "last": standing.last, "faults": [_fault_data(f) for f in standing.faults]}


def _fault_data(fault):
    return {"kind": fault.kind, "mod": fault.mod, "version": fault.version, "time": fault.time, "text": fault.text}


def _nameless_data(found):
    """Evidence no note can fit (1.356.0), with the detail to write instead."""
    return {"row": found.row, "part": found.part, "key": found.item.key, "variant": found.item.variant, "detail": found.item.detail,
            "count": found.count, "example": found.example, "mend": found.mend}


def _error_data(error):
    return {"mod": error.mod, "version": error.version, "method": error.method, "count": error.count, "last": error.last,
            "text": error.text, "through": list(error.through)}


def accepted_counts(evidence):
    """{"proof", "often", "for_a_look", "for_words", "taken_back", "by_owner"}: how many rows stand each way (1.315.0). "for_a_look" are
    those by proof with a look, sound or feel left for the owner, "for_words" those accepted either way with their wording alone left
    (1.338.0); both are counted in "proof" or "often" too."""
    found = list(evidence.standing.values())
    return {"proof": sum(s.way == testpass_accept.PROOF for s in found), "often": sum(s.way == testpass_accept.OFTEN for s in found),
            "for_a_look": sum(bool(s.way and s.looks) for s in found),
            "for_words": sum(bool(s.way and s.but_for and not s.looks) for s in found), "taken_back": sum(s.taken_back for s in found),
            "by_owner": sum(s.by_owner for s in found)}


def _steady_data(steady):
    """How steadily a row was seen (1.293.0), or None when no note counts for it."""
    if steady is None:
        return None
    return {"notes": steady.notes, "days": steady.days, "saves": steady.saves, "things": steady.things, "often": steady.often,
            "short": list(steady.short)}


def _steady_words(steady):
    """"14 notes, 5 days, 2 saves" for a row's table cell."""
    words = f"{steady.notes:,} note{'' if steady.notes == 1 else 's'}, {steady.days} day{'' if steady.days == 1 else 's'}"
    if steady.saves:
        return words + f", {steady.saves} save{'' if steady.saves == 1 else 's'}"
    if steady.things:
        return words + f", {steady.things} thing{'' if steady.things == 1 else 's'}"
    return words


def _order_data(problem):
    return {"rule": problem.rule, "row": problem.row, "on": problem.on, "kind": problem.kind, "time": problem.time,
            "detail": problem.detail}


def _unrowed_data(evidence):
    rows = []
    for key in evidence.unmapped + sorted(k for k, d in evidence.decisions.items() if d.decision == "no-row" and k in evidence.seen):
        sighting, decision = evidence.seen[key], evidence.decisions.get(key)
        rows.append({"key": key, "count": sighting.count, "last": sighting.last, "detail": sighting.detail,
                     "decision": decision.decision if decision else None, "note": decision.note if decision else ""})
    return rows


def figure_checks(root, game):
    """(the repository's save checks that note figures, or whose fault stands against a test row, a sentence when its check file could not be read) (1.129.0). A broken
    check file never stops the report: its figures are left out, and the report says why."""
    path = Path(root) / check_engine.CHECK_FILE
    if not path.is_file():
        return [], None
    try:
        kinds = import_module(f".games.{game}.save_checks", __package__).KINDS
    except ImportError:
        return [], None
    try:
        return [c for c in check_engine.load_checks(path, "save", kinds) if c.note or check_engine.judges_a_row(c)], None
    except check_engine.CheckError as error:
        return [], f"The figure checks were left out: {error}"


@dataclass
class Saved:
    """What the saves gave a test list: `all`, a testpass_saved.Together, sentences for the report, and what could not be read, each in
    words. Anything unread keeps apply from taking a sentence back (1.354.1)."""
    all: testpass_saved.Together = field(default_factory=testpass_saved.Together)
    sentences: list = field(default_factory=list)
    unread: list = field(default_factory=list)


def saved_notes(config, environ, settings, skip=False, root=None, count=None, now=""):
    """The saves' histories when the evidence map names them and the game's adapter reads them (1.121.0), with the figures the
    repository's save checks note in the same saves (1.129.0) and what saves replaced since had shown (1.355.0): a Saved. A missing Saves
    folder or unreadable save is a sentence, not a failure: the other notes still count, and nothing is taken back (1.354.1)."""
    saved, game = config.get("saved"), config.get("game")
    if not saved or not game:
        return Saved()
    if skip:
        return Saved(unread=["The saves' histories and figures were left out (--no-saves)."])
    try:
        adapter = import_module(f".games.{game}.saved_notes", __package__)
    except ImportError:
        return Saved(unread=[f"The game {game} has no reader for saved histories, so its saves were not read."])
    figures, problem = figure_checks(root, game) if root else ([], None)
    unread = [problem] if problem else []
    # The check file's digest lets the adapter keep each save's answer while nothing it came from changed (1.147.1).
    check_file = Path(root) / check_engine.CHECK_FILE if root else None
    checks_sha = derived.digest(check_file) if check_file and check_file.is_file() else ("" if not figures else None)
    try:
        answers = adapter.for_test_pass(saved, environ, settings, Progress(environ), figures, checks_sha, count)
    except adapter.SavedError as error:
        raise testpass.TestPassError(f"{testpass.CONFIG}: {error}") from None
    except Exception as error:  # noqa: BLE001 - saves that cannot be read must not stop the report
        return Saved(unread=unread + [f"The saves' histories could not be read ({error})."])
    if answers.missing:
        unread.append("The saves' histories could not all be read (" + "; ".join(answers.missing) + ").")
    made = testpass_saved.makers(saved, _written(check_file, figures))
    memory = testpass_saved.Memory(game, answers.folder, environ, settings)
    try:
        found = testpass_saved.together(answers, made, memory, now)
    except testpass_saved.RememberedError as error:
        unread.append(str(error))
        found = testpass_saved.together(answers, made)
    read = found.read
    with_ledger = sum(1 for _, _, ledger in read if ledger)
    from_checks = sum(1 for answer in answers.saves for note in answer.figures if "row" not in note)
    noting = sum(1 for check in figures if check.note)
    said = (f"{found.events:,} notes read from the histories in the newest {len(read):,} saves"
            + (f", and {from_checks:,} figures noted by {noting:,} save checks" if noting else "")
            + (f"; {len(read) - with_ledger:,} of them hold no version ledger, so their notes count as stale for any row "
               "naming a version" if with_ledger < len(read) else "") + "."
            + (f" {found.earlier:,} more are remembered from saves that have been replaced, since {testpass.day(found.since)}."
               if found.earlier else ""))
    return Saved(found, [said] if read or found.earlier else [], unread)


def _written(check_file, figures):
    """The check file's entries for the checks that were run, as they are written: what each one's notes were made by."""
    wanted = {check.id for check in figures}
    entries = json.loads(check_file.read_text(encoding="utf-8"))["checks"] if wanted else ()
    return [entry for entry in entries if entry.get("id") in wanted]


def build_report(evidence, changed=None, applied=False, everything=False, top=40, map_problems=(), row_problems=()):
    rows = evidence.rows
    waiting = [r for r in rows if evidence.waits(r)]
    stands = [(r, evidence.standing[r.line]) for r in rows if r.line in evidence.standing]
    counts = accepted_counts(evidence)
    accepted = counts["proof"] + counts["often"]
    seen = [r for r in waiting if evidence.sightings(r.id)]
    often = [r for r in seen if evidence.often(r.id)]
    once = [r for r in seen if not evidence.often(r.id)]
    unwritten = [r for r in rows if r.id in evidence.verdicts and evidence.pending(r)]
    if changed is None:
        title = (f"Test pass: {len(waiting):,} rows waiting for the owner, {len(often):,} seen often, {len(once):,} seen working, "
                 f"{accepted:,} accepted, {len(unwritten):,} verdicts not yet written")
    else:
        title = f"Test pass: {len(changed):,} rows {'written' if applied else 'to write (preview)'}"
    report = Report(title)
    report.lines.append(f"{len(rows):,} rows in the test list; {sum(r.status == 'passed' for r in rows):,} passed, "
                        f"{sum(r.status == 'partial' for r in rows):,} passed in part, {sum(r.status == 'failed' for r in rows):,} failed, "
                        f"{sum(r.status == 'closed' for r in rows):,} closed.")
    report.lines.append("A seen-working note says a feature ran without an error, never that it looked right; only the owner's "
                        "verdict passes a row.")
    bar = evidence.bar
    report.lines.append(f"Seen often (1.293.0): at least {bar['notes']} notes that count, on {bar['days']} days, from "
                        f"{bar['spread']} saves or on {bar['spread']} things where the notes say, every part seen and none out of "
                        "order; a step before a verdict, never one.")
    report.lines.append(f"Accepted without your word (1.315.0), which is never tested or passed: {counts['proof']:,} by proof "
                        f"({counts['for_a_look']:,} of them but for their look), {counts['often']:,} as seen often; "
                        f"{counts['for_words']:,} of them all have wording left for you to read, in no hurry; "
                        f"{counts['taken_back']:,} taken back by a fault, {counts['by_owner']:,} by you.")
    if evidence.spot is not None and evidence.spot.stopped:
        report.lines.append(f"**No more rows are accepted as seen often**: {evidence.spot.stopped_words()}. Ask them with a card, then "
                            "write the day of their answer as \"since\" under \"spotCheck\" in the evidence map (1.334.0).")
    if changed is not None:
        if changed:
            report.section("Written" if applied else "Would write", Table(
                ["#", "Row", "Adds"], [[r.id, r.title, sentence] for r, sentence in changed[:top]], total=len(changed)))
        else:
            report.lines.append("Nothing to write: every verdict and sighting is already in the test list.")
        if not applied and changed:
            report.lines.append("**Preview only. Add --apply to write the test list.**")
        return report
    back = [(r, s) for r, s in stands if s.taken_back]
    if back:
        report.section("Taken back by a fault: for a session to look into", Table(
            ["#", "Row", "What went wrong", "In", "When"],
            [[r.id, r.title, s.faults[-1].text, s.faults[-1].made, testpass.day(s.faults[-1].time)] for r, s in back[:top]], total=len(back)))
    against = [(r, s) for r, s in stands if s.faults and not s.way and not s.taken_back]
    if against:
        report.section("A fault stands against these, never accepted yet", Table(
            ["#", "Row", "What went wrong", "In", "When"],
            [[r.id, r.title, s.faults[-1].text, s.faults[-1].made, testpass.day(s.faults[-1].time)] for r, s in against[:top]],
            total=len(against)))
    if evidence.errors:
        report.section("Errors of ours that fit no row: nothing is taken back for them", Table(
            ["Method", "Error", "In", "Notes", "Last"],
            [[e.method, e.text, f"{e.mod} {e.version}".strip(), f"{e.count:,}", testpass.day(e.last)] for e in evidence.errors[:top]],
            total=len(evidence.errors)))
    if evidence.nameless:
        report.section("Evidence no note can fit: it leaves out the name before the words", Table(
            ["#", "Part", "Key", "Asks for", "Notes it misses", "The newest says", "Ask for this instead"],
            [[n.row, n.part or "the row", n.item.key, f"`{n.item.detail}`", f"{n.count:,}", n.example, f"`{n.mend}`"]
             for n in evidence.nameless[:top]], total=len(evidence.nameless)))
    for way, heading in ((testpass_accept.PROOF, "Accepted by proof"), (testpass_accept.OFTEN, "Accepted, seen often: weaker than proof")):
        shelf = [(r, s) for r, s in stands if s.way == way]
        if shelf:
            report.section(heading, Table(
                ["#", "Row", "On", "In", "Left for you"],
                [[r.id, r.title, _steady_words(s.steady), f"{s.mod} {s.version}".strip(), s.left_words() if s.but_for else ""]
                 for r, s in shelf[:top]], total=len(shelf)))
    reread = [r for r, s in stands if s.state == testpass_accept.CHANGED]
    if reread:
        report.section("Claims to read again: the row's words changed", Table(["#", "Row"], [[r.id, r.title] for r in reread[:top]],
                                                                             total=len(reread)))
    if evidence.order:
        report.section("Out of order: a note came without the one that should come before it", Table(
            ["Rule", "Row", "On", "When", "Detail"],
            [[o.rule, o.row, o.kind or o.on, testpass.day(o.time), o.detail] for o in evidence.order[:top]], total=len(evidence.order)))
    for shelf, heading in ((often, "Seen often, awaiting your word"), (once, "Seen working, awaiting your word")):
        if shelf:
            report.section(heading, Table(
                ["#", "Row", "Parts", "Last seen", "How often", "On", "Notes"],
                [[r.id, r.title, _parts_words(evidence.checks.get(r.id)),
                  testpass.day(max(s.last for s in evidence.sightings(r.id))),
                  _steady_words(evidence.steadiness(r.id)),
                  _kinds_words(evidence.checks[r.id].kinds),
                  ", ".join(s.key for s in evidence.sightings(r.id))] for r in shelf[:top]], total=len(shelf)))
    off = [(r, p) for r in waiting if r.id in evidence.checks for p in evidence.checks[r.id].parts if p.state == "off"]
    if off:
        report.section("Seen, but not with the figures the row expects", Table(
            ["#", "Row", "Part", "Last seen with", "Expects"],
            [[r.id, r.title, p.name or "the row", _figures(p.off_last[-1].values), "; ".join(p.expected)] for r, p in off[:top]],
            total=len(off)))
    stale = [(r, p) for r in waiting if r.id in evidence.checks for p in evidence.checks[r.id].parts if p.state == "stale"]
    if stale:
        report.section("Seen only before the row last changed", Table(
            ["#", "Row", "Part", "Last seen on", "The row names"],
            [[r.id, r.title, p.name or "the row", " ".join(p.stale_last),
              ", ".join(f"{m} {_version(v)}" for m, v in sorted(evidence.checks[r.id].versions.items()))]
             for r, p in stale[:top]], total=len(stale)))
    if unwritten:
        report.section("Verdicts not yet in the test list", Table(
            ["#", "Row", "Verdict", "When", "Note"],
            [[r.id, r.title, evidence.verdicts[r.id].verdict, testpass.day(evidence.verdicts[r.id].time), evidence.verdicts[r.id].note]
             for r in unwritten[:top]], total=len(unwritten)))
    shown = {r.line for r in seen}
    shown |= {r.line for r, s in stands if s.way}
    listed = rows if everything else [r for r in waiting if r.line not in shown]
    if listed:
        report.section("Every row" if everything else "Still waiting, nothing seen yet", Table(
            ["#", "Row", "Status", "Section"], [[r.id, r.title, r.status, r.section] for r in listed[:top]], total=len(listed)))
    if evidence.unmapped:
        report.section("Notes no row names", Table(
            ["Key", "Notes", "Last seen", "Last detail", "Your word"],
            [[k, f"{evidence.seen[k].count:,}", testpass.day(evidence.seen[k].last), evidence.seen[k].detail,
              _DECIDED.get(evidence.decisions[k].decision, "") if k in evidence.decisions else ""] for k in evidence.unmapped[:top]],
            total=len(evidence.unmapped)))
    notes = []
    notes.extend(f"Test list: {problem}." for problem in row_problems)
    if map_problems:
        notes.extend(f"Evidence map: {problem}." for problem in map_problems)
    if evidence.unchecked_order:
        notes.append(f"{evidence.unchecked_order:,} notes an order rule names say nothing of what they were seen on (written before "
                     "notes did) and could not be checked.")
    if evidence.unreadable:
        notes.append(f"{evidence.unreadable:,} note, verdict or decision lines could not be read and were skipped.")
    if notes:
        report.section("Left out", Bullets(notes))
    return report


def _held_words(unread, back, fresh):
    """What could not be read, and what apply leaves as it is for it (1.354.1) or for being older than what is remembered (1.355.0)."""
    if not unread:
        return [f"{len(back):,} rows keep a sentence from before the kit remembered what saves show, though no note stands for it now: "
                f"{', '.join(r.id for r in back)}. A fault, or a newer version in the row, takes it back; so does your word."] if back else []
    kept = f" {len(back):,} rows keep a sentence that nothing read stands for: {', '.join(r.id for r in back)}." if back else ""
    waits = f" {len(fresh):,} rows wait to be accepted: {', '.join(r.id for r in fresh)}." if fresh else ""
    return unread + ["**So nothing is taken back and no row is newly accepted this time**: what was not read may be what stands for a row, "
                     f"or against it.{kept}{waits} Run this again once it can be read."]


def _ids(given):
    return [part.strip() for text in given for part in text.split(",") if part.strip()]


def _methods(root, config, environ):
    """{method: the rows whose notes it writes}, for an error to find the rows it came through (1.315.0)."""
    conn = connections.open_graph(root, environ, None, Progress(environ))
    try:
        found = testpass_code.places(root, config, conn)
    finally:
        conn.close()
    rows = {}
    for place in found:
        if place["thing"]:
            rows.setdefault(place["thing"]["name"], set()).update(place["rows"])
    return rows


def _brief(args, root, config, evidence, out, redact):
    """The short list for the owner at a session's end (1.293.0)."""
    ids = _ids(args.rows)
    if args.taken_back:
        lines = testpass_brief.taken_back_lines(evidence)
        report = Report(f"Test rows taken back by a fault: {len(lines):,}")
        report.lines.append("Each was accepted, or would be, until this. It is work for a session, not the owner: find the cause, and a "
                            "newer version has to show the row working afresh (test-pass report).")
        report.section("Rows", Bullets(lines))
        if args.json:
            out.write(envelope_text("test-pass", report, redact, {"taken_back": [
                {"id": r.id, "title": r.title, **_standing_data(evidence.standing[r.line])} for r in evidence.rows
                if r.line in evidence.standing and evidence.standing[r.line].taken_back]}) + "\n")
        elif lines:
            out.write(render_markdown(report, redact) + "\n")
        return EXIT_OK
    if not args.since and not ids:
        print("test-pass brief: give --since REV (the commit the session's work started from) or --rows ID", file=sys.stderr)
        return EXIT_USAGE
    lines = set()
    if args.since:
        try:
            lines = testpass_brief.changed_lines(changes.git(root, "diff", "-U0", args.since, "--", config["doc"]))
        except changes.ChangesError as error:
            print(redact(f"test-pass brief: {error}"), file=sys.stderr)
            return EXIT_USAGE
    seen, unseen, chosen = testpass_brief.pick(evidence, lines, ids, max(1, args.top))
    report = testpass_brief.build(evidence, seen, unseen, chosen, args.since)
    data = testpass_brief.data(evidence, seen, unseen, chosen, args.since)
    out.write((envelope_text("test-pass", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_OK


@dataclass
class Reading:
    """A test list read whole: its evidence, what the saves gave, and the files it was read from."""
    evidence: object
    saved: Saved
    seen: list
    verdicts: Path
    decisions: Path


def read_evidence(root, config, environ=None, settings=None, now=None, args=None):
    """Everything the test list's reports judge by. `args` are the report's own options; None reads it all, as the report does by
    itself (1.394.0, for `known`)."""
    moment = now or datetime.now(timezone.utc)
    option = (lambda name: getattr(args, name, None))
    seen = seen_paths(config, option("seen"), environ, settings)
    verdicts = verdicts_path(root, option("verdicts"), environ, settings)
    decisions = decisions_path(root, option("decisions"), environ, settings)
    given = [testpass.parse_verdict(text, moment.isoformat()) for text in option("verdict") or []]
    if option("saves") is not None and args.saves < 1:
        raise testpass.TestPassError("--saves is how many of the newest saves to read, at least 1")
    saved = saved_notes(config, environ, settings, bool(option("no_saves")), root, option("saves"), moment.astimezone(
        timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    # The saves' notes alone would otherwise stand for every note there is, and each row the game's own log had shown be taken back.
    saved.unread += [f"There is no notes file at {path}." for path in seen if not path.is_file()]
    evidence = testpass.gather(root, seen, [verdicts], config, given, [decisions], saved.all.notes,
                               None if option("fresh") or not seen else testpass_tally.Kept(root, seen[0], environ, settings),
                               lambda: _methods(root, config, environ), saved.unread, saved.all.began)
    return Reading(evidence, saved, seen, verdicts, decisions)


def _known(args, root, config, evidence, environ, moment):
    """(each row's one line, the rows still waiting by product and version): what joining the rows with the versions installed says
    (1.394.0, `known`). Kept for one row's focus when this reading left nothing out."""
    accounts = known_rows.accounts_of(evidence)
    if args.report == "report" and not (args.no_saves or args.verdict or args.seen or args.verdicts):
        known_rows.keep(root, config, accounts, moment, environ, args.settings)
    installed = known_rows.by_name(root, products.installed(root, args.settings, environ))
    return known_rows.lines(accounts, installed, known_rows.iso(moment)), known_rows.waiting(accounts)


def main(argv=None, environ=None, out=None, now=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    root = Path(args.root or ".").resolve()
    if args.report in ("code", "claims"):
        try:
            config = testpass.load_config(root)
            report, data = (code_report(root, config, environ, args.top) if args.report == "code"
                            else claims_report(root, config, _ids(args.rows), args.top))
        except (testpass.TestPassError, connections.ConnectionsError, FileNotFoundError) as error:
            print(redact(str(error)), file=sys.stderr)
            return EXIT_USAGE
        out.write((envelope_text("test-pass", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
        return EXIT_OK
    try:
        config = testpass.load_config(root)
        moment = now or datetime.now(timezone.utc)
        reading = read_evidence(root, config, environ, args.settings, moment, args)
        evidence, saved, seen, verdicts, decisions = (reading.evidence, reading.saved, reading.seen, reading.verdicts, reading.decisions)
        problems = testpass.map_problems(config) + testpass.repeated_evidence(root)
        row_problems = testpass.row_problems(evidence.rows)
    except (testpass.TestPassError, connections.ConnectionsError) as error:
        print(redact(str(error)), file=sys.stderr)
        return EXIT_USAGE
    if args.report == "brief":
        return _brief(args, root, config, evidence, out, redact)
    changed = None
    if args.report == "apply":
        doc = root / config["doc"]
        text = doc.read_text(encoding="utf-8")
        written, changed = testpass.apply_to_text(text, evidence)
        if args.apply and changed:
            with open(doc, "w", encoding="utf-8", newline="") as fh:
                fh.write(written)
    report = build_report(evidence, changed, bool(getattr(args, "apply", False)), args.all, args.top, problems, row_problems)
    held_back, held_new = evidence.held()
    for n, sentence in enumerate(saved.sentences + _held_words(saved.unread, held_back, held_new)):
        report.lines.insert(2 + n, sentence)
    lines, waiting = _known(args, root, config, evidence, environ, moment) if args.json else ({}, {})
    data = {"doc": config["doc"], "seen_files": [str(p) for p in seen], "verdicts_file": str(verdicts),
            "decisions_file": str(decisions), "rows": [{**_row_data(r, evidence), "line": lines[r.id].short() if r.id in lines else None}
                                                       for r in evidence.rows], "waiting": waiting,
            "order_problems": [_order_data(o) for o in evidence.order], "unchecked_order": evidence.unchecked_order,
            "unrowed": _unrowed_data(evidence), "map_problems": problems, "row_problems": row_problems,
            "accepted": accepted_counts(evidence), "spot_check": testpass_spot.data(evidence, moment), "own_errors": [_error_data(e) for e in evidence.errors],
            "nameless_evidence": [_nameless_data(n) for n in evidence.nameless],
            "saves_read": [{"save": name, "notes": count, "ledger": ledger} for name, count, ledger in saved.all.read],
            "remembered": {"notes": saved.all.earlier, "since": saved.all.since},
            "unread": saved.unread, "held": {"back": [r.id for r in held_back], "accepted": [r.id for r in held_new]}}
    out.write((envelope_text("test-pass", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"report": {"question": "Which in-game tests are waiting for me, and which has the game seen working?"},
                        "apply": {"effect": WRITES, "when": "--apply"},
                        "brief": {"question": "Which few rows of a session's work should I give a yes or no?"},
                        "claims": {"question": "Which rows have their claims written and checked, and what is each one's fingerprint?"},
                        "code": {"note": "where the code notes each row's keys; for a program joining rows to code"}}}
