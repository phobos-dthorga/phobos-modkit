"""away: whether the person is at this PC, and what is said to an agent's session that asks them something while they are not (1.370.0;
phobos-companion's docs/session-coordination.md, SC43 to SC49).

    away show      whether they are away, since when and why; what was turned back
    away sleep     "I'm off to sleep": away from now on. Only on their own press
    away here      "I'm here": back. Only on their own press
    away judge     what claude-hooks/while-away.js asks: a hook's input on standard input, its answer on standard output, or nothing

- **Away by the clock**: no key or mouse for the setting's minutes (`awayAfter`; 30 unless told otherwise). The next key ends it.
- **Away by a press** lasts through a bumped mouse: it ends by "I'm here", or by a key more than four hours after the one before.
- **A question or a plan is turned back** with words that say where to write it down. **A request for permission is answered no.** Nothing
  here ever answers yes: there is no such answer in this file.
- **Only how long ago a key was last pressed is read**, from the system's own count. No key is read, and nothing of a question is kept:
  only that there was one, when, in which folder and whose.
- **Where the system cannot tell**, only the press works.
- **Each spell of being away is kept a week** (1.373.0): from when, until when and how it began, so `story` can tell what happened in it.
  The end is the first key anybody looked after: exact while something looks each minute, else no more than "some time after" the last look.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from . import agent_programs, agent_setup, claims, file_lock, paths
from .files import atomic_write
from .manifest import OWNER_PRESS, READS, WRITES
from .report import Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3
AFTER = ("awayAfter", "PHOBOS_AWAY_AFTER")
NEVER = "never"
CHOICES = (("30", "After 30 minutes with no key or mouse"), ("15", "After 15 minutes"), ("60", "After 60 minutes"),
           (NEVER, "Never by the clock: only when I press I'm off to sleep"))
WOKEN_S = 4 * 60 * 60           # a key this long after the one before ends a press
KEPT, KEPT_FOR = 200, timedelta(days=7)
SPELLS_FOR = timedelta(days=8)
SEEN_EVERY_S = 300              # an open spell is written again no more often than this
LOCK_WAIT_S, LOCK_STALE_S = 3.0, 30.0
SAME_ASKING_S = 10             # two hooks that answer one asking stand this close together
PRESS, CLOCK = "press", "clock"
QUESTION, PLAN, PERMISSION = "question", "plan", "permission"
CARDS = {"AskUserQuestion": QUESTION, "ExitPlanMode": PLAN}


# ---------------------------------------------------------------- how long ago a key was pressed

def _idle_windows():
    import ctypes

    class LastInput(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("time", ctypes.c_uint)]
    told = LastInput(ctypes.sizeof(LastInput), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(told)):
        return None
    now = ctypes.windll.kernel32.GetTickCount()
    return ((now - told.time) & 0xFFFFFFFF) / 1000                # both wrap round after 49.7 days


def _idle_mac():
    import ctypes
    graphics = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    since = graphics.CGEventSourceSecondsSinceLastEventType
    since.restype, since.argtypes = ctypes.c_double, (ctypes.c_int32, ctypes.c_uint32)
    return since(1, 0xFFFFFFFF)                                  # the hardware's own state, any kind of input


def _idle_linux(run=subprocess.run, which=shutil.which):
    """From the desktop itself: GNOME's own monitor (Wayland and X11), else xprintidle (X11). Milliseconds, both."""
    for command in (["gdbus", "call", "--session", "--dest", "org.gnome.Mutter.IdleMonitor", "--object-path",
                     "/org/gnome/Mutter/IdleMonitor/Core", "--method", "org.gnome.Mutter.IdleMonitor.GetIdletime"], ["xprintidle"]):
        if which(command[0]):
            done = run(command, capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL)
            told = re.search(r"(\d+)\D*$", done.stdout)
            if done.returncode == 0 and told:
                return int(told[1]) / 1000
    return None


def idle_seconds(platform=sys.platform):
    """Seconds since the last key or movement of the mouse, or None where the system cannot tell."""
    look = {"win32": _idle_windows, "darwin": _idle_mac}.get(platform, _idle_linux)
    try:
        return look()
    except (OSError, AttributeError, ValueError, subprocess.SubprocessError):
        return None


# ---------------------------------------------------------------- the record

def record_file(environ=None):
    """Beside the claims board, on this PC only."""
    return Path(claims.board_file(environ)).with_name("away.json")


def _read(path):
    try:
        data = json.loads(file_lock.patiently(path.read_bytes).decode("utf-8-sig"))
    except (OSError, ValueError):
        data = {}                                                # a damaged record is nobody's work: away by the clock goes on without it
    data = data if isinstance(data, dict) else {}
    turned, spells = data.get("turned"), data.get("spells")
    return {"format": 1, "pressed": data.get("pressed"), "lastKey": data.get("lastKey"),
            "spells": [s for s in spells if isinstance(s, dict) and s.get("from")] if isinstance(spells, list) else [],
            "turned": [t for t in turned if isinstance(t, dict) and t.get("at") and t.get("kind")] if isinstance(turned, list) else []}


@contextmanager
def _change(environ, now):
    path = record_file(environ)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with file_lock.held(Path(f"{path}.lock"), LOCK_WAIT_S, LOCK_STALE_S):
            data = _read(path)
            was = json.dumps(data)
            yield data
            if json.dumps(data) != was:
                old = (now - KEPT_FOR).timestamp()
                data["turned"] = [t for t in data["turned"] if (agent_programs.seconds(t["at"]) or 0) > old][-KEPT:]
                old = (now - SPELLS_FOR).timestamp()
                data["spells"] = [s for s in data["spells"] if (agent_programs.seconds(s.get("until") or s.get("seen")) or 0) > old]
                file_lock.patiently(lambda: atomic_write(path, (json.dumps(data, indent=2) + "\n").encode("utf-8")))
    except file_lock.LockBusy:
        raise claims.ClaimError("the record of who is here is busy; try again in a moment") from None


def _stamp(when):
    return when.astimezone(timezone.utc).isoformat(timespec="seconds")


def after_minutes(environ=None):
    """The setting's minutes, or None for never."""
    found = paths.where(*AFTER, None, environ)
    value = found[1] if found and found[1] in dict(CHOICES) else CHOICES[0][0]
    return None if value == NEVER else int(value)


def _spell(data, state, key, now):
    """Brings the last spell up to what a look found. `key` is when the last key was pressed, in seconds, or None."""
    last = data["spells"][-1] if data["spells"] and not data["spells"][-1].get("until") else None
    began = agent_programs.seconds(state["since"]) if state["away"] else None
    if last and state["by"] != PRESS:
        seen = agent_programs.seconds(last.get("seen")) or 0
        if not state["away"] or began > max(seen, agent_programs.seconds(last["from"]) or 0) + 1:
            # They were back: by the key that began this new quiet, or by the newest one.
            back = began if state["away"] else key if key is not None else now.timestamp()
            last["until"] = _stamp(datetime.fromtimestamp(back, timezone.utc))
            last = None
    if state["away"] and last is None:
        data["spells"].append({"from": state["since"], "by": state["by"], "seen": _stamp(now)})
    elif state["away"]:
        if state["by"] == PRESS:
            last["by"] = PRESS
        if now.timestamp() - (agent_programs.seconds(last.get("seen")) or 0) >= SEEN_EVERY_S:
            last["seen"] = _stamp(now)


def look(environ=None, now=None, idle=idle_seconds):
    """As `_look`, and the spell it belongs to is kept: only written when one is open or begins."""
    now = now or datetime.now(timezone.utc)
    state = _look(environ, now, idle)
    spells = _read(record_file(environ))["spells"]
    if state["away"] or (spells and not spells[-1].get("until")):
        key = None if state["idleSeconds"] is None else now.timestamp() - state["idleSeconds"]
        try:
            with _change(environ, now) as data:
                _spell(data, state, key, now)
        except (OSError, claims.ClaimError):
            pass                                                # who is here is known all the same
    return state


def _look(environ, now, idle):
    """Whether they are away now: {"away", "by", "since", "idleSeconds", "afterMinutes"}. While a press stands, the newest key seen is
    written down, which is how the first key of the morning is told from a bumped mouse."""
    quiet = idle()
    minutes = after_minutes(environ)
    found = {"away": False, "by": None, "since": None, "idleSeconds": None if quiet is None else round(quiet), "afterMinutes": minutes}
    key = None if quiet is None else now.timestamp() - quiet
    if _read(record_file(environ))["pressed"]:
        with _change(environ, now) as data:
            known = agent_programs.seconds(data["lastKey"]) or agent_programs.seconds(data["pressed"]) or now.timestamp()
            if key is not None and key - known >= WOKEN_S:
                data["pressed"] = data["lastKey"] = None
            elif key is not None and key - known > 1:
                data["lastKey"] = _stamp(datetime.fromtimestamp(key, timezone.utc))
            if data["pressed"]:
                return {**found, "away": True, "by": PRESS, "since": data["pressed"]}
    if quiet is not None and minutes is not None and quiet >= minutes * 60:
        return {**found, "away": True, "by": CLOCK, "since": _stamp(datetime.fromtimestamp(key, timezone.utc))}
    return found


def press(asleep, environ=None, now=None):
    now = now or datetime.now(timezone.utc)
    with _change(environ, now) as data:
        data["pressed"] = data["lastKey"] = _stamp(now) if asleep else None
        last = data["spells"][-1] if data["spells"] and not data["spells"][-1].get("until") else None
        if asleep and not last:
            data["spells"].append({"from": _stamp(now), "by": PRESS, "seen": _stamp(now)})
        elif last:
            last.update({"by": PRESS} if asleep else {"until": _stamp(now)})


def spells(environ=None):
    """Every spell of being away that is kept, oldest first: {"from", "by", "seen", "until" once it ended}."""
    return _read(record_file(environ))["spells"]


# ---------------------------------------------------------------- what a session is told

def _local(when):
    at = datetime.fromtimestamp(agent_programs.seconds(when)).astimezone()
    return f"{at.hour % 12 or 12}:{at:%M} {'am' if at.hour < 12 else 'pm'}"


def why(state):
    if state["by"] == PRESS:
        return f"asleep, by their own press at {_local(state['since'])}"
    return f"no key or mouse on this PC since {_local(state['since'])}"


REST = ("Then go on with everything that does not depend on it, and never guess the answer. If all of your work depends on it, end your turn "
        "and say so.")
EXAMPLE = ('{"schemaVersion": 1, "decisions": [{"id": "save-format", "question": "Which format should a save take?", "context": "What it is about", '
           '"options": [{"id": "json", "label": "JSON", "detail": "Easy to read"}, {"id": "binary", "label": "Binary", "detail": "Smaller"}], '
           '"lean": "json", "why": "Your reason", "from": "the record or file it is about", "asked": "2026-12-30"}]}')
WORDS = {
    QUESTION: "so nobody can answer a card now. Write the question in this repository's config/decisions.json in its place: every option you "
              "were going to offer, your lean and why, beside those already there. A file with one question looks like this: " + EXAMPLE
              + " Ids are lower-case letters, digits and hyphens, and one that was used before is never used again. They answer it on the "
              "Decisions page. " + REST,
    PLAN: "so nobody can approve a plan now. Keep the plan in its file, name that file in your last words, and end your turn. They read it "
          "when they are back.",
    PERMISSION: "so nobody can give this permission now, and it is never given for them. Do the work in a way that needs no permission, or leave "
                "this step out; do not try the same step in another shape. Where the work truly needs it, write down what and why in this "
                "repository's config/decisions.json for when they are back. " + REST}


def judge(data, environ=None, now=None, idle=idle_seconds):
    """A hook's answer for one of its events, as Claude Code reads it, or None to let things go their usual way. None too for a program whose
    hooks are not known: what its silence means is its own (agent_programs.py), and no answer of ours is written for it."""
    program = agent_programs.asking(data, environ)
    if program is None:
        return None
    event, tool = data.get("hook_event_name"), str(data.get("tool_name") or "")
    kind = CARDS.get(tool) or (PERMISSION if event == "PermissionRequest" else None)
    if event not in ("PreToolUse", "PermissionRequest") or kind is None:
        return None
    now = now or datetime.now(timezone.utc)
    state = look(environ, now, idle)
    if not state["away"]:
        return None
    session = agent_programs.current(environ) or {"program": program["id"], "id": data[program["hookSession"]][:agent_programs.MAX_ID]}
    asked = hashlib.sha256(json.dumps([data.get("tool_use_id"), data.get("tool_input")], sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]
    with _change(environ, now) as record:
        # The same hook may stand in the settings and come with the plugin: both then answer, and it was turned back once (CC65).
        if not any(t.get("asked") == asked and agent_programs.same(t.get("session"), session) and
                   abs(now.timestamp() - (agent_programs.seconds(t["at"]) or 0)) < SAME_ASKING_S for t in record["turned"][-20:]):
            record["turned"].append({"at": _stamp(now), "kind": kind, "tool": tool[:80], "folder": str(data.get("cwd") or "")[:300], "session": session,
                                     "asked": asked})
    said = f"The owner is away ({why(state)}), {WORDS[kind]}"
    if event == "PreToolUse":
        return {"hookSpecificOutput": {"hookEventName": event, "permissionDecision": "deny", "permissionDecisionReason": said}}
    return {"hookSpecificOutput": {"hookEventName": event, "decision": {"behavior": "deny", "message": said}}}


# ---------------------------------------------------------------- the command

def turned(environ=None):
    """What was turned back in the last week as it was kept, oldest first."""
    return _read(record_file(environ))["turned"]


def turned_back(environ=None):
    """What was turned back in the last week, newest first, each with its session's name and the repository's folder."""
    from . import checkout_state, claims_run
    board = claims.board_file(environ)
    held, _ = claims.board_or_copy(board)
    try:
        line = claims_run.read_line(board)
    except claims_run.LineUnreadable:
        line = claims_run._fresh()
    names = checkout_state.Names(held, line)
    return [{**t, "by": names.of(t.get("session") or {}), "repository": Path(str(t.get("folder") or "")).name}
            for t in reversed(turned(environ))]


def hook_set_up(environ=None):
    """Whether Claude Code's own settings hold the hooks, without which nothing is turned back; None when they are there and cannot be read."""
    return agent_setup.set_up(agent_setup.AWAY, environ)


def _show(environ, now, idle):
    state, turned = {**look(environ, now, idle), "hook": hook_set_up(environ)}, turned_back(environ)
    report = Report(f"Away: {why(state)}" if state["away"] else "At this PC")
    if state["idleSeconds"] is None:
        report.lines.append("This system does not say when a key was last pressed, so only \"I'm off to sleep\" makes them away.")
    elif state["afterMinutes"] is None:
        report.lines.append("Never away by the clock, as the setting says: only by \"I'm off to sleep\".")
    else:
        report.lines.append(f"Away by the clock after {state['afterMinutes']} minutes with no key or mouse; the last was "
                            f"{state['idleSeconds'] // 60} minutes ago.")
    if state["hook"] is False:
        report.lines.append("**Nothing is turned back yet**: " + (agent_setup.OFF_WORDS + "." if agent_setup.turned_off(environ) else
                            "Claude Code's settings do not hold the lines for it. `sessions setup` prints them."))
    elif state["hook"] is None:
        report.lines.append("Whether anything is turned back could not be told: Claude Code's settings file does not read.")
    if turned:
        report.section("Turned back in the last week", Table(["When", "What", "Session", "Where"], [
            [_local(t["at"]) + ", " + claims._ago(t["at"], now), t["kind"], t["by"], t["repository"]] for t in turned]))
    return report, {**state, "canTell": state["idleSeconds"] is not None, "turned": turned}


def _parser():
    p = argparse.ArgumentParser(prog="away", description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    for name, words in (("show", "whether the person is at this PC, and which questions and permissions were turned back while they were not"),
                        ("sleep", "they are off to sleep: away from now on, until they say otherwise or the first key of the morning"),
                        ("here", "they are here"),
                        ("judge", "what claude-hooks/while-away.js asks: the hook's input on standard input, its answer on standard output")):
        parser = sub.add_parser(name, help=words)
        if name != "judge":
            parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
            parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, out=None, environ=None, now=None, idle=idle_seconds):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        # a hook that ends with 2 blocks what it was asked about, and a fault of ours must never do that
        return (1 if (argv or sys.argv[1:])[:1] == ["judge"] else EXIT_USAGE) if stop.code else EXIT_OK
    try:
        if args.report == "judge":
            answer = judge(json.loads(sys.stdin.buffer.read().decode("utf-8")), environ, now, idle)
            if answer:
                out.write(json.dumps(answer))
            return EXIT_OK
        if args.report in ("sleep", "here"):
            press(args.report == "sleep", environ, now)
        report, data = _show(environ, now, idle)
        code = EXIT_OK
    except (claims.ClaimError, ValueError) as refused:
        report, data, code = Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)}, EXIT_REFUSED
    redact = keep if getattr(args, "no_redact", True) else home_redactor()
    out.write((envelope_text("away", report, redact, data) if getattr(args, "json", False) else render_markdown(report, redact)) + "\n")
    return code


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"show": {"question": "Am I counted as away, and what was turned back while I was?"},
                        "sleep": {"effect": OWNER_PRESS, "note": "questions and permission requests of agents' sessions are turned back from now on"},
                        "here": {"effect": OWNER_PRESS, "note": "questions and permission requests reach the person again"},
                        "judge": {"effect": WRITES, "note": "notes that a question or permission was turned back: when, whose and in which folder"}}}

if __name__ == "__main__":
    sys.exit(main())
