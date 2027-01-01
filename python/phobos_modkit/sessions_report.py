"""sessions: every agent session at work on this PC in one report, as D'thorga Companion's Sessions page draws it (1.371.0;
phobos-companion's docs/session-coordination.md, SC50 to SC59).

    sessions show         who has the PC, who waits, the last runs, every session and what it holds, and whether the person is away
    sessions checkouts    whose each changed file is, in every repository on the games list and every one a session works in
    sessions notices      what is worth saying once: who waits for the person, what they were asked, a landing stopped twice (session_notices.py, 1.388.0)
    sessions family       which session came from which, as a tree with a branch for each design (session_family.py, 1.388.0)
    sessions setup        the lines that let sessions work together on this PC, and which of them are in Claude Code's settings (1.376.0)

It gathers what others keep, and changes nothing: the claims board, the line, the landings, the edit notes, and Claude Code's own small file
for each running session (its name, whether it is busy, and since when).

- **Claude Code's files are not a promise** (SC55): their shape may change with any version. So they are read leniently, they give a name
  and a state of mind only, and nothing is ever decided by them. When none can be read, the names are those typed on the board.
- **Other files beside them hold keys, and are never opened**: only names of the form `<number>.json` are read.
- **No session is ever said to have ended**: it runs, does not run, or cannot be told.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys

from . import agent_programs, agent_setup, away, checkout_state, claims, claims_run, file_lock, games_list, messages, this_pc, work_folders
from .manifest import READS, WRITES
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3
CLAUDE_CODE = "claude-code"
YOU, WORKING, LINE, IDLE, OFF, UNKNOWN = "you", "working", "line", "idle", "off", "unknown"
DOING = {YOU: "waits for you", WORKING: "working", LINE: "in the line", IDLE: "finished its turn", OFF: "not running", UNKNOWN: "cannot tell"}
OWN_FILE = re.compile(r"\d+\.json")
MAX_OWN_FILE = 64 * 1024
AT_ONCE = 4


# ---------------------------------------------------------------- Claude Code's own files

def own_folder(environ=None):
    """Where Claude Code keeps its running sessions' files."""
    return agent_setup.claude_home(environ) / "sessions"


def _mood(status):
    """What its own word for itself means here; an unknown word is no state."""
    status = str(status or "").casefold()
    if status in ("busy", "working"):
        return WORKING
    if status == "idle":
        return IDLE
    return YOU if status.startswith(("wait", "requires", "needs", "blocked")) else None


def _when(milliseconds):
    try:
        return datetime.fromtimestamp(milliseconds / 1000, timezone.utc).isoformat(timespec="seconds")
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def own_files(folder, running=file_lock.running):
    """(what each running session's own file says, whether any file at all could be read)."""
    found, readable = [], False
    try:
        files = sorted(p for p in Path(folder).iterdir() if OWN_FILE.fullmatch(p.name))
    except OSError:
        return found, readable
    for file in files:
        try:
            if file.stat().st_size > MAX_OWN_FILE:
                continue
            # One written over a longer one keeps the old one's end for a moment: what comes first is whole.
            told, _ = json.JSONDecoder().raw_decode(file.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff \r\n"))
        except (OSError, ValueError):
            continue
        if not isinstance(told, dict) or not isinstance(told.get("sessionId"), str) or not isinstance(told.get("pid"), int):
            continue
        readable = True
        began = agent_programs.seconds(_when(told.get("startedAt")))
        if not running(told["pid"], began):
            continue
        words = " ".join(str(told["name"]).split())[:120] if isinstance(told.get("name"), str) else None
        found.append({"program": CLAUDE_CODE, "id": told["sessionId"], "pid": told["pid"], "name": words or None,
                      "folder": Path(told["cwd"]).name if isinstance(told.get("cwd"), str) else None,
                      "cwd": told["cwd"] if isinstance(told.get("cwd"), str) else None,
                      "mood": _mood(told.get("status")), "since": _when(told.get("statusUpdatedAt"))})
    return found, readable


# ---------------------------------------------------------------- every session once

class _Sessions:
    """Every session once: by its ID where one is known, else by the name typed on the board."""

    def __init__(self):
        self.all = []

    def of(self, session, by):
        name = claims.same_thing(by) if by else None
        for one in self.all:
            same = agent_programs.same(one["session"], session)
            if same or (same is None and name and name in one["names"]):
                break
        else:
            one = {"session": None, "names": {}, "holds": [], "places": [], "has": [], "own": None}
            self.all.append(one)
        if session and (one["session"] is None or (agent_programs.seconds(session.get("seen")) or 0)
                        > (agent_programs.seconds(one["session"].get("seen")) or 0)):
            one["session"] = session
        if name:
            one["names"][name] = by
        return one


def _told(one, others, environ, pcs=None):
    """One session as the page shows it."""
    own, place = one["own"], next(iter(one["places"]), None)
    state = agent_programs.RUNNING if own else agent_programs.state(one["session"], others)
    if own and own["mood"] == YOU:
        doing, words = YOU, "waits for your answer"
    elif one["has"]:
        doing, words = WORKING, f"has {one['has'][0]}"
    elif state == agent_programs.NOT_RUNNING:
        doing, words = OFF, "not running" + ("; its place in the line is kept" if place else "")
    elif place and not place["stuck"]:
        doing, words = LINE, "waits its turn" + (", and works meanwhile" if own and own["mood"] == WORKING else "")
    elif own and own["mood"]:
        doing, words = own["mood"], place["why"] if place else {WORKING: "working", IDLE: "finished its turn"}[own["mood"]]
    elif place:
        doing, words = LINE, place["why"]
    elif state == agent_programs.RUNNING:
        doing, words = UNKNOWN, "runs, and says no more of itself"
    else:
        doing, words = UNKNOWN, "typed by hand, or by an older kit" if not one["session"] else "its program gives no process number"
    typed = list(one["names"].values())
    folder = (own or {}).get("folder")
    unnamed = f"A session in {folder}" if folder else "A session with no name"      # Claude Code may leave the name out
    since = own["since"] if own and own["mood"] == doing else (one["session"] or {}).get("seen") if doing == OFF else None
    return {"id": (own or one["session"] or {}).get("id"), "name": (own or {}).get("name") or (typed[-1] if typed else unnamed), "typed": typed,
            "program": agent_programs.name_of(own or one["session"]), "folder": folder, "state": state, "doing": doing,
            "words": words, "since": since, "holds": one["holds"], "place": place["place"] if place else None,
            "pc": (pcs or {}).get(pc, "another PC") if this_pc.elsewhere(pc := (one["session"] or {}).get("pc"), environ) else None,
            "deaf": messages.deaf(own or one["session"], environ, (own or {}).get("cwd"))}      # why no message can be left for it, or None


def _landings(environ):
    from . import landing
    return [{"id": x.data["id"], "by": x.data["by"], "repository": x.data["repository"], "what": x.data["message"].splitlines()[0][:160],
             "stage": x.data["stage"], "stopped": (x.data.get("stopped") or {}).get("why", "").split("\n")[0][:300] or None,
             "at": (x.data.get("stopped") or {}).get("at") or x.data.get("began")} for x in landing.Landing.all(environ) if x.unfinished]


def show(environ=None, now=None, running=file_lock.running, idle=away.idle_seconds):
    """All of the page but the checkouts, as plain data."""
    board = claims.board_file(environ)
    held, trouble = claims.board_or_copy(board)
    lines, runs, damaged = claims._standing(board, held, environ)
    own, readable = own_files(own_folder(environ), running)
    sessions = _Sessions()
    for claim in held:
        one = sessions.of(claim.get("session"), claim["by"])
        (one["has"] if claim.get("run") else one["holds"]).append(claim["what"])
    try:
        entries = {e["id"]: e for e in claims_run.read_line(board)["line"]}
    except (claims_run.LineUnreadable, claims.ClaimError):
        entries = {}
    for waiting in (w for line in lines for w in line["waiting"]):
        sessions.of((entries.get(waiting["id"]) or {}).get("session"), waiting["by"])["places"].append(waiting)
    for run in runs:                                            # a run gives a session its typed name, and makes no session of its own
        known = next((s for s in sessions.all if agent_programs.same(s["session"], run.get("session"))), None)
        if known or any(agent_programs.same(o, run.get("session")) for o in own):
            sessions.of(run.get("session"), run["by"])
    for told in own:
        sessions.of({"program": told["program"], "id": told["id"], "pid": told["pid"]}, None)["own"] = told
    others = claims.sessions_on(held)
    # Named only where it is another one: on the one PC most people have, every row would say the same.
    pcs = {r["pc"]["id"]: r["pc"].get("name") or "another PC" for r in [*held, *runs, *entries.values()] if isinstance(r.get("pc"), dict) and r["pc"].get("id")}
    found = [_told(one, others, environ, pcs) for one in sessions.all]
    order = list(DOING)
    found.sort(key=lambda s: (order.index(s["doing"]), s["name"].casefold()))
    state = away.look(environ, now, idle)
    return {"lines": lines, "runs": [{k: v for k, v in r.items() if k != "session"} for r in runs], "sessions": found,
            "counts": {doing: sum(s["doing"] == doing for s in found) for doing in DOING},
            "claims": [{**c, "state": claims.state_of(c, held)} for c in claims._aged(held, claims._now(now))], "oldHours": claims.OLD_HOURS,
            "landings": _landings(environ), "namesOnlyAsTyped": not readable,
            "away": {**state, "hook": away.hook_set_up(environ), "canTell": state["idleSeconds"] is not None, "turned": away.turned_back(environ)},
            "trouble": {"why": trouble.why, "asOf": trouble.copied, "copy": trouble.copy is not None} if trouble else None,
            "lineTrouble": damaged, "pc": this_pc.record(environ), "at": claims._now(now).isoformat(timespec="seconds")}


# ---------------------------------------------------------------- the checkouts

def _checkout(folder, board):
    try:
        told = checkout_state.look(folder, board)
    except (claims.ClaimError, OSError) as refused:
        return {"repository": Path(folder).name, "root": str(folder), "refusal": str(refused)}
    here, trees = told["worktrees"][0], told["worktrees"][1:]
    return {"repository": told["repository"], "root": told["root"], "main": told["main"], "behind": here["behind"], "ahead": here["ahead"],
            "files": [{k: f[k] for k in ("path", "change", "whose", "who", "lastEdit", "changedLater")} for f in told["files"]],
            "worktrees": [t for t in trees if t["behind"] or t["ahead"] or t["unfinished"]]}


def checkouts(folders, board):
    """The state of each repository's checkout, those with something to say first."""
    with ThreadPoolExecutor(AT_ONCE) as pool:
        found = list(pool.map(lambda folder: _checkout(folder, board), folders))
    return sorted(found, key=lambda c: (-len(c.get("files", ())), not (c.get("behind") or c.get("ahead")), c["repository"].casefold()))


# ---------------------------------------------------------------- the command

COUNTED = {YOU: ("waits for you", "wait for you"), WORKING: ("is working", "are working"), LINE: ("is in the line", "are in the line"),
           IDLE: ("has finished its turn", "have finished their turn"), OFF: ("is not running", "are not running"),
           UNKNOWN: ("cannot be told", "cannot be told")}


def _counted(counts):
    """How every session stands, in a sentence, for a PC where nobody uses the line."""
    all_, said = sum(counts.values()), [f"{n} {COUNTED[doing][n != 1]}" for doing, n in counts.items() if n]
    return f"{all_} session{'' if all_ == 1 else 's'}: {', '.join(said)}"


def _show(environ):
    data = show(environ)
    line = data["lines"][0] if data["lines"] else None
    holder, waiting = (line["holder"], line["waiting"]) if line else (None, [])
    report = Report(_counted(data["counts"]) if data["sessions"] and not (holder or waiting or data["runs"]) else
                    (f"{holder['by']} has {line['what']}" if holder else "The PC is free")
                    + (f"; {len(waiting)} wait{'s' if len(waiting) == 1 else ''}" if waiting else "; nobody waits"))
    for trouble in filter(None, (data["trouble"] and f"The claims board {data['trouble']['why']}.", data["lineTrouble"])):
        report.lines.append(f"**{trouble}**")
    if data["away"]["away"]:
        report.lines.append(f"The owner is away: {away.why(data['away'])}.")
    if data["namesOnlyAsTyped"]:
        report.lines.append("Names only as typed: no session's own file could be read. Claude Code's are read, and no other agent program's yet.")
    if waiting:
        report.section("Who goes next", Table(["Place", "Who", "Why"], [[w["place"], w["by"], w["why"]] for w in waiting]))
    if data["sessions"]:
        report.section("Every session", Table(["Who", "Now", "More", "Holds"], [
            [s["name"], DOING[s["doing"]], s["words"] + (f"; on {s['pc']}" if s["pc"] else ""), len(s["holds"])] for s in data["sessions"]]))
    if data["landings"]:
        report.section("Landings not done", Table(["Who", "What", "What stopped it"], [
            [x["by"], x["what"], x["stopped"] or "nothing: it goes on"] for x in data["landings"]]))
    return report, data


def _checkouts(args, environ):
    folders = args.root or work_folders.everywhere(environ)
    found = checkouts([Path(f) for f in folders], claims.board_file(environ))
    trees = [(c["repository"], t) for c in found for t in c.get("worktrees", ()) if t["unfinished"]]
    report = Report(f"{sum(bool(c.get('files')) for c in found)} of {len(found)} checkouts hold unfinished files"
                    + (f", and {len(trees)} worktree{'' if len(trees) == 1 else 's'} beside them" if trees else ""))
    report.section("Checkouts", Table(["Repository", "Behind", "One session's", "Nobody's", "Two sessions'"], [
        [c["repository"], c.get("behind"), *(sum(f["whose"] == whose for f in c.get("files", ()))
                                             for whose in (checkout_state.ONE, checkout_state.NOBODY, checkout_state.TWO))] for c in found]))
    if trees:
        report.section("Worktrees with unfinished files", Table(["Repository", "Worktree", "Files", "Last edit noted"], [
            [name, Path(t["folder"]).name, t["unfinished"], (t["lastEdit"] or {}).get("by")] for name, t in trees]))
    return report, {"checkouts": found}


def _setup(environ):
    try:
        folders = work_folders.everywhere(environ)
    except games_list.GamesListError:
        folders = []                                    # the lines are right without it, and every other report says what is wrong with the list
    data = agent_setup.look(environ, [f for f in folders if (f / "config" / "decisions.json").is_file()])
    missing = [p for p in data["parts"] if not p["set"]]
    report = Report("Every part is set up" if not missing else f"{len(missing)} of {len(data['parts'])} parts are not set up")
    if data["off"]:
        report.lines.append(f"**{agent_setup.OFF_WORDS}.**")
    report.section("The parts", Table(["What it does", "In Claude Code's settings"], [
        [p["words"], {True: "yes", False: "no", None: "that file does not read"}[p["set"]]] for p in data["parts"]]))
    if os.environ.get(agent_setup.SERVED):              # what goes through the reports server has ~ for the home folder, and a line with that in it never runs
        report.section("The lines to add", Bullets(["They hold this PC's own paths, so they are not given here: copy them on D'thorga Companion's Sessions "
                                                    "page, or run sessions setup in a terminal"]))
        return report, {**data, "lines": None, "told": None, "begins": None, "plugin": {**data["plugin"], "command": None, "python": None}}
    ours = data["plugin"]
    if ours["on"] and not ours["works"]:
        report.lines.append(f"**{ours['name']} is on and does nothing**: " + ("the file it was told is not there." if ours["python"] else
                            "it was never told where D'thorga Companion's Python is."))
    if ours["twice"]:
        report.lines.append(f"**Both ways are on, so {len(ours['twice'])} of the parts run twice.** Take our lines out of {data['file']}, or the plugin out with: "
                            f"{ours['remove']}")
    if missing and ours["command"]:
        report.section("One command", Bullets(["It has Claude Code install all the parts as a plugin, and nothing is copied by hand. Start a new session afterwards",
                                               *(["It is for PowerShell"] if sys.platform == "win32" else [])]))
        report.sections[-1].blocks.append("```text\n" + ours["command"] + "\n```")
    if missing:
        report.section("The lines to add" if not ours["command"] else "Or the lines to add", Bullets([
            "They hold this PC's own paths, as they must",
            f"They go in {data['file']}. Where it holds hooks already, join these to them, event by event; or ask a session of yours to do it",
            "A session started afterwards works by them"]))
        report.sections[-1].blocks.append("```json\n" + data["lines"] + "\n```")
    report.section("What a session must be told", Bullets([
        "No setting makes a session take a claim or wait its turn: its instructions do",
        f"These words go in {data['toldFile']}, where every session of yours reads them; or in one repository's own CLAUDE.md, but not one others "
        "read, since they hold this PC's paths"]))
    report.sections[-1].blocks.append("```markdown\n" + data["told"] + "```")
    return report, data


def _write_plugin(folder):
    from . import agent_plugin
    changed = agent_plugin.write(folder)
    return (Report(f"{agent_plugin.SHOWN} {agent_plugin.VERSION}: {len(changed) or 'no'} file{'' if len(changed) == 1 else 's'} written", blocks=[Bullets(changed)] if changed else []),
            {"changed": changed, "version": agent_plugin.VERSION})


def _parser():
    p = argparse.ArgumentParser(prog="sessions", description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("show", help="who has the PC and who waits, the last runs, every session and what it holds, and whether the person is away")
    c = sub.add_parser("checkouts", help="whose each changed file is, in every repository on the games list and every one a session works in")
    c.add_argument("--root", action="append", metavar="FOLDER", help="only this checkout (repeatable)")
    n = sub.add_parser("notices", help="what is worth saying once: a session that waits, a question left unanswered, one grown long, a landing stopped "
                                        "twice for one reason, a drive getting full, a handoff never started")
    f = sub.add_parser("family", help="which session came from which, by the handoffs and the offered words between them, as a tree with a branch for each design")
    f.add_argument("--days", type=int, default=30, metavar="N", help="how far back (default: 30)")
    u = sub.add_parser("setup", help="the lines that let sessions work together on this PC, and which of them are in Claude Code's settings")
    g = sub.add_parser("plugin", help="writes the plugin that holds those lines, and the marketplace that offers it, for its own repository")
    g.add_argument("--out", required=True, metavar="FOLDER", help="the checkout of that repository")
    for parser in (s, c, n, f, u, g):
        parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def _notices(args, environ):
    from . import session_notices
    data = session_notices.look(environ)
    return session_notices.report(data), data


def _family(args, environ):
    from . import session_family
    data = session_family.look(environ, days=args.days, own=own_files(own_folder(environ))[0], shown=show(environ))
    return session_family.report(data), data


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact or args.report == "setup" else home_redactor()      # a hook is run as it is written: ~ is no folder to it
    try:
        report, data = {"show": lambda: _show(environ), "checkouts": lambda: _checkouts(args, environ), "notices": lambda: _notices(args, environ),
                        "family": lambda: _family(args, environ), "setup": lambda: _setup(environ), "plugin": lambda: _write_plugin(args.out)}[args.report]()
        code = EXIT_OK
    except (claims.ClaimError, games_list.GamesListError) as refused:
        report, data, code = Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)}, EXIT_REFUSED
    out.write((envelope_text("sessions", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return code


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"show": {"question": "Which agent sessions are at work, who waits, and does one wait for me?"},
                        "checkouts": {"question": "Whose is each unfinished file in my repositories?"},
                        "notices": {"question": "Is there anything about my agent sessions I should know now?", "offered": False},
                        "family": {"question": "Which agent session came from which?"},
                        "plugin": {"effect": WRITES, "note": "writes the plugin's own files in the folder named, and nothing else", "offered": False},
                        "setup": {"question": "What must I add to Claude Code's settings so that my sessions work together?"}}}

if __name__ == "__main__":
    sys.exit(main())
