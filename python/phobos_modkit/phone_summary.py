"""phone-summary: how the PC and its agent sessions are, in one small reading that may leave the PC (1.384.0; phobos-companion's
docs/companion-squared.md SQ5 to SQ8, slice sq-s2 of phobos-rimworld's list). Game-free.

    phone-summary show        what needs the person, the sessions, the line, the last night and the PC itself
    phone-summary needs       only what needs them, and whether they are at the PC: quick enough to ask every few minutes

- **It is made for somewhere else to read**, so it holds names and numbers and the words of a question, and never a path, a file's content, a
  command or a word of a conversation. Anything that looks like a path is taken out of what is left.
- **It has a size at most.** Each list is cut at a fixed length and says how many more there are; each text is cut with a mark.
- **It names its format, the kit and the time**, so a reader newer or older than it can tell.
- **A question says it can be answered only at the PC** unless its card says otherwise, and no card can yet (SQ22): a mark somebody forgot must never
  let a go through.
- **The count of what needs the person is worked out here and nowhere else**: a session that waits for an answer, an open question, a landing
  that stopped and whose session is not running to mend it.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil
import sys

from . import agent_programs, away, claims, decisions, games_list, night_story, process_memory, sessions_report, this_pc, work_folders
from . import __version__
from .manifest import READS
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3
FORMAT = 1
QUESTIONS, SESSIONS, STOPPED, WAITING, OPTIONS = 20, 30, 10, 12, 8
NAME, WORDS, LONG = 80, 160, 600
CUT = "…"
# A path as either system writes one, and the home folder's short name. Taken out, not shortened: a file's name alone may say too much.
PATH = re.compile(r"""(?<![\w])(?:[A-Za-z]:[\\/]|\\\\|~[\\/]|(?<![\w:/])/(?=[\w.-]+/))[^\s"'`<>|*?)\],;]*""")
A_PATH = "(a path)"


def plain(text, most=WORDS):
    """One line of text that may leave the PC: no path in it, and no longer than this."""
    told = PATH.sub(A_PATH, " ".join(str(text or "").split()))
    return told if len(told) <= most else told[:most - 1].rstrip() + CUT


def _some(found, most):
    """A list no longer than this, with how many more there are."""
    return {"shown": found[:most], "more": max(0, len(found) - most)}


def _questions(environ):
    """(every open question of every repository somebody works in, how many repositories did not read)."""
    found, unread = [], 0
    try:
        folders = work_folders.everywhere(environ)
    except games_list.GamesListError:
        folders, unread = work_folders.standing(environ), 1
    for folder in folders:
        try:
            listed = decisions.listed(folder, environ)
        except (decisions.DecisionError, OSError):
            unread += 1
            continue
        found += [(Path(folder).name, d) for d in listed if d["answer"] is None and not d[decisions.RAISED]]
    return found, unread


def _question(project, card):
    return {"id": card["id"], "project": plain(project, NAME), "question": plain(card["question"], LONG), "asked": card["asked"] or None,
            "options": [{"id": o["id"], "label": plain(o["label"]), "detail": plain(o["detail"], LONG) or None} for o in card["options"][:OPTIONS]],
            "lean": card["lean"], "why": plain(card["why"], LONG) or None, "onlyAtPc": True}


def needing(told, environ):
    """(the sessions that wait for the person, [(project, open question)], the landings nobody will mend but them, how many projects did not read),
    from the sessions' own report. The one reckoning of it: next_work.py shows the same, whole (1.391.0)."""
    questions, unread = _questions(environ)
    waiting = [s for s in told["sessions"] if s["doing"] == sessions_report.YOU]
    # A stopped landing is its session's to mend while that one runs. Once it is gone, nobody will but the person.
    running = {name for s in told["sessions"] if s["state"] == agent_programs.RUNNING for name in map(claims.same_thing, [s["name"], *s["typed"]])}
    return waiting, questions, [x for x in told["landings"] if x["stopped"] and claims.same_thing(x["by"]) not in running], unread


def _needs(told, environ):
    """What needs the person, cut to what may leave the PC."""
    waiting, questions, stopped, unread = needing(told, environ)
    counts = {"sessions": len(waiting), "questions": len(questions), "stopped": len(stopped)}
    return {"count": sum(counts.values()), "counts": counts, "unread": unread,
            "sessions": _some([{"name": plain(s["name"], NAME), "since": s["since"]} for s in waiting], SESSIONS),
            "questions": _some([_question(*q) for q in questions], QUESTIONS),
            "stopped": _some([{"what": plain(x["what"]), "project": plain(x["repository"], NAME), "by": plain(x["by"], NAME), "at": x["at"]}
                              for x in stopped], STOPPED)}


def _line(one):
    holder = one["holder"]
    return {"what": plain(one["what"], NAME),
            "has": {"by": plain(holder["by"], NAME), "minutes": holder["minutes"], "usual": holder["usual"], "stuck": holder["stuck"]} if holder else None,
            "waiting": _some([{"by": plain(w["by"], NAME), "place": w["place"], "minutes": w["minutes"]} for w in one["waiting"]], WAITING)}


def _pc(environ, figures=None):
    """The PC's memory, and the drives that hold the home folder and the work. What a system does not say is left out."""
    memory = None
    try:
        found = figures() if figures else _figures()
        memory = {"freeBytes": found.free_ram, "totalBytes": found.total_ram}
    except (process_memory.MemoryError_, OSError):
        pass
    try:
        folders = work_folders.everywhere(environ)
    except games_list.GamesListError:
        folders = []
    drives = {}
    for folder in [Path.home(), *folders]:
        name = Path(folder).resolve().anchor.rstrip("\\/") or "/"
        if name not in drives and not name.startswith("\\"):
            try:
                use = shutil.disk_usage(folder)
            except OSError:
                continue
            drives[name] = {"name": name, "freeBytes": use.free, "totalBytes": use.total}
    return {**this_pc.record(environ), "memory": memory, "drives": list(drives.values())[:8]}


def _figures():
    with process_memory.Process(os.getpid()) as own:
        return own.figures()


def _header(environ, now):
    return {"format": FORMAT, "kit": __version__, "at": claims._now(now).isoformat(timespec="seconds")}


def _away(told):
    state = told["away"]
    return {"away": bool(state["away"]), "idleSeconds": state["idleSeconds"]}


def needs(environ=None, now=None, idle=away.idle_seconds):
    """How many things need the person, and whether they are at this PC. No name, no words: what a note by e-mail may know."""
    told = sessions_report.show(environ, now, idle=idle)
    found = _needs(told, environ)
    return {**_header(environ, now), "count": found["count"], "counts": found["counts"], "unread": found["unread"], **_away(told), "pc": this_pc.name()}


def show(environ=None, now=None, idle=away.idle_seconds, figures=None):
    """The whole summary, as plain data."""
    told = sessions_report.show(environ, now, idle=idle)
    night = night_story.tell(environ, now, idle=idle)
    return {**_header(environ, now), "needs": _needs(told, environ), **_away(told),
            "sessions": {"counts": told["counts"], **_some([{"name": plain(s["name"], NAME), "program": s["program"], "doing": s["doing"], "since": s["since"],
                                                             "place": s["place"], "holds": len(s["holds"])}
                                                            for s in told["sessions"] if s["doing"] != sessions_report.OFF], SESSIONS)},
            "lines": [_line(one) for one in told["lines"][:4]],
            "night": {"from": night["window"]["from"], "to": night["window"]["to"], "counts": night["counts"]},
            "machine": _pc(environ, figures)}


# ---------------------------------------------------------------- the command

def _gb(count):
    return f"{count / 1024 ** 3:.0f} GB"


def _report(data):
    need = data["needs"]
    report = Report(f"{need['count']} thing{'' if need['count'] == 1 else 's'} need{'s' if need['count'] == 1 else ''} you" if need["count"] else "Nothing needs you")
    report.lines.append(f"{data['machine']['name']}, {'you are away' if data['away'] else 'you are at it'}.")
    if need["unread"]:
        report.lines.append(f"{need['unread']} project{'' if need['unread'] == 1 else 's'} could not be read for questions, so there may be more.")
    if need["questions"]["shown"]:
        report.section("Questions", Table(["Project", "Question", "Asked"], [[q["project"], q["question"], q["asked"] or ""] for q in need["questions"]["shown"]]))
    if need["sessions"]["shown"] or need["stopped"]["shown"]:
        report.section("Waiting", Bullets([*(f"{s['name']} waits for your answer" for s in need["sessions"]["shown"]),
                                           *(f"{x['what']} ({x['project']}, by {x['by']}) stopped before it reached main" for x in need["stopped"]["shown"])]))
    report.section("Sessions", Table(["Session", "Program", "Doing"], [[s["name"], s["program"], s["doing"]] for s in data["sessions"]["shown"]]))
    report.section("The line", Bullets([f"{x['what']}: {x['has']['by'] + ' has it' if x['has'] else 'free'}, {len(x['waiting']['shown']) + x['waiting']['more']} waiting"
                                        for x in data["lines"]]))
    memory, machine = data["machine"]["memory"], data["machine"]
    report.section("The PC", Bullets([*([f"Memory: {_gb(memory['freeBytes'])} free of {_gb(memory['totalBytes'])}"] if memory else []),
                                      *(f"Drive {d['name'].rstrip(':')}: {_gb(d['freeBytes'])} free of {_gb(d['totalBytes'])}" for d in machine["drives"])]))
    return report


def _parser():
    p = argparse.ArgumentParser(prog="phone-summary", description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("show", help="what needs the person, the sessions, the line, the last night and the PC, with no path and no words of a conversation")
    n = sub.add_parser("needs", help="only how many things need the person, and whether they are at this PC")
    for parser in (s, n):
        parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    try:
        if args.report == "show":
            data = show(environ)
            report = _report(data)
        else:
            data = needs(environ)
            report = Report(f"{data['count']} thing{'' if data['count'] == 1 else 's'} need{'s' if data['count'] == 1 else ''} you" if data["count"] else "Nothing needs you")
        code = EXIT_OK
    except (claims.ClaimError, night_story.NoSuchNight) as refused:
        report, data, code = Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)}, EXIT_REFUSED
    out.write((envelope_text("phone-summary", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return code


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"show": {"question": "How are my PC and its sessions, in a reading small enough for a phone?"},
                        "needs": {"question": "How many things need me now?"}}}

if __name__ == "__main__":
    sys.exit(main())
