"""sessions notices: what is worth saying once about the sessions at work (1.388.0; phobos-companion's docs/what-next.md, CC84 to CC91, slice
cc-s27). D'thorga Companion will show them; this only reckons them, and stops nothing.

Each has a `key` that stays the same while its cause does, so a page can say it once and remember "Not now", and `facts`, its figures and names apart
from the sentence, so a page can say it in its own words (1.392.0). **All of it is plain code**: whether a
session has lost its way takes reading, so that is never a notice.

    long          its memory was shortened LONG times or more: hand over what is left
    waits         it waits for an answer, and has for WAITS or longer, while the person is at the PC
    question      its last answer ended with a question to the person, and they never wrote there again
    stoppedTwice  its landing stopped twice running for the same reason
    drive         a drive is getting full, in drive_space's own words
    notStarted    a handoff has waited NOT_STARTED for a session to take it

**A question is told by its last mark alone.** One settled in another session still shows, so its page needs a "Not now"; one asked in the middle of an
answer is missed.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import re

from . import agent_programs, design_queue, drive_space, landing, session_records, sessions_report
from .report import Bullets, Report, Table

LONG, STOPS = 6, 2                                              # LONG: about two sessions a day on the owner's PC, 31 Dec 2026
WAITS, NOT_STARTED, ASKED = timedelta(minutes=20), timedelta(days=1), timedelta(days=7)
KINDS = {"waits": "Waits for you", "question": "Asked you something", "stoppedTwice": "Landing stopped twice", "long": "Has grown long", "drive": "Drive",
         "notStarted": "Never started"}
NUMBERS = re.compile(r"\b[0-9a-f]{7,40}\b|\d+")


def _reason(why):
    """A stop's reason without what differs each time: numbers, times and commits."""
    return NUMBERS.sub("#", " ".join(str(why).split()))[:4000]


def _ago(seconds):
    minutes = max(0, int(seconds // 60))
    count, unit = (minutes, "minute") if minutes < 120 else (minutes // 60, "hour") if minutes < 2880 else (minutes // 1440, "day")
    return f"{count} {unit}{'' if count == 1 else 's'}"


def _unnamed(one):
    return f"A session in {Path(one['cwd']).name}" if one["cwd"] else "A session with no name"


def _landings(environ):
    for one in landing.Landing.all(environ):
        stops = [s for s in one.data.get("stops") or () if isinstance(s, dict)]
        if not one.unfinished or not one.data.get("stopped") or len(stops) < STOPS or len({_reason(s.get("why")) for s in stops[-STOPS:]}) != 1:
            continue
        same = 0
        for stop in reversed(stops):
            if _reason(stop.get("why")) != _reason(stops[-1].get("why")):
                break
            same += 1
        why = " ".join(str(stops[-1].get("why")).split("\n")[0].split())[:300]
        yield {"kind": "stoppedTwice", "key": f"stoppedTwice:{one.data['id']}", "session": (one.data.get("session") or {}).get("id"), "name": one.data["by"],
               "at": stops[-1].get("at"), "facts": {"landing": one.data["id"], "repository": one.data["repository"], "times": same, "why": why},
               "words": f"its landing in {one.data['repository']} stopped {same} times running for the same reason: {why}"}


def look(environ=None, now=None, shown=None, drives=drive_space.drives):
    """{"notices": [{"kind", "key", "session", "name", "at", "facts", "words"}], "counts"}, in the order of KINDS and then the oldest first. `shown` is
    sessions_report.show's answer where the caller has it already."""
    now = now or datetime.now(timezone.utc)
    shown = shown or sessions_report.show(environ, now)
    found, names = [], {s["id"]: s["name"] for s in shown["sessions"] if s["id"]}
    since = lambda when: now.timestamp() - (agent_programs.seconds(when) or now.timestamp())
    for one in shown["sessions"]:
        if one["doing"] == sessions_report.YOU and not shown["away"]["away"] and since(one["since"]) >= WAITS.total_seconds():
            found.append({"kind": "waits", "key": f"waits:{one['id']}:{one['since']}", "session": one["id"], "name": one["name"], "at": one["since"], "facts": {},
                          "words": f"it waits for your answer, for {_ago(since(one['since']))}"})
        if one["id"] and one["state"] == agent_programs.RUNNING:
            times = session_records.shortened(one["id"], environ) or 0
            if times >= LONG:
                found.append({"kind": "long", "key": f"long:{one['id']}", "session": one["id"], "name": one["name"], "at": None, "facts": {"times": times},
                              "words": f"its memory was shortened {times} times: a handoff of what is left would start fresh"})
    at_work = {s["id"] for s in shown["sessions"] if s["doing"] == sessions_report.WORKING}
    for one in session_records.left_standing((now - ASKED).timestamp(), environ):
        if one["id"] not in at_work and since(one["at"]) <= ASKED.total_seconds():
            found.append({"kind": "question", "key": f"question:{one['id']}:{one['at']}", "session": one["id"], "at": one["at"], "facts": {"question": one["question"], "folder": one["cwd"]},
                          "name": names.get(one["id"]) or one["name"] or _unnamed(one), "words": f"{_ago(since(one['at']))} ago: {one['question']}"})
    found += _landings(environ)
    for drive in drives():
        if drive.state != drive_space.FINE:
            found.append({"kind": "drive", "key": f"drive:{drive.id}:{drive.state}", "session": None, "name": drive.name, "at": None, "facts": {"state": drive.state, "free": drive.free},
                          "words": f"{drive_space.STATES[drive.state]}: {drive_space.gigabytes(drive.free)} free"})
    for handoff in design_queue.read_all(design_queue.folder(environ))[0]:
        if handoff.get("prepared"):                         # nobody asked for it, so nobody left it
            continue
        if handoff["taken"] is None and since(handoff["queued"]) >= NOT_STARTED.total_seconds():
            found.append({"kind": "notStarted", "key": f"notStarted:{handoff['id']}", "session": None, "name": design_queue.called(handoff), "at": handoff["queued"],
                          "facts": {"handoff": handoff["id"], "repository": handoff["repository"]},
                          "words": f"this handoff was written {_ago(since(handoff['queued']))} ago, and no session has taken it"})
    order = list(KINDS)
    found.sort(key=lambda n: (order.index(n["kind"]), agent_programs.seconds(n["at"]) or 0, n["name"].casefold(), n["key"]))
    return {"notices": found, "counts": {kind: sum(n["kind"] == kind for n in found) for kind in KINDS}, "at": now.isoformat(timespec="seconds")}


def report(data):
    rep = Report(f"{len(data['notices'])} thing{'' if len(data['notices']) == 1 else 's'} worth saying" if data["notices"] else "Nothing worth saying")
    if data["notices"]:
        rep.section("Notices", Table(["What", "Who", "More"], [[KINDS[n["kind"]], n["name"], n["words"]] for n in data["notices"]]))
    rep.section("Limits", Bullets(["A question is told by the question mark an answer ends with: one settled in another session still shows",
                                   "Claude Code's own records are read, and no other agent program's yet"]))
    return rep
