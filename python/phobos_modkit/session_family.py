"""sessions family: which session came from which, as D'thorga Companion's Sessions page will draw it (1.388.0; phobos-companion's
docs/what-next.md, CC81 to CC83, slice cc-s26).

One thing alone is kept, and not here: a handoff says which session wrote it and which took it (design_queue.py). The rest is worked out when asked.

- **A session started from a handoff has a parent only in this picture.** It goes on when the other ends, and neither has a say over the other.
- **A handoff written by the person has no session behind it**, and one an older kit wrote names none: both are told as they are.
- **A name is the one its agent program gives now, else the one typed as it took or wrote the handoff.**
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import agent_programs, design_queue
from .report import Bullets, Report, Table

DAYS = 30


def _key(session):
    return (session.get("program"), session["id"]) if isinstance(session, dict) and session.get("id") else None


def look(environ=None, now=None, days=DAYS, own=()):
    """{"days", "sessions": [{"id", "program", "name", "runs"}], "links": [...]}: each link is one handoff, from the session that wrote it to the one that
    took it. Either end is None where no session is known. `own` are the running sessions as sessions_report reads them."""
    since = ((now or datetime.now(timezone.utc)) - timedelta(days=days)).timestamp()
    running = {_key(s): s for s in own}
    sessions, links = {}, []

    def end(session, typed):
        key = _key(session)
        if key is None:
            return None
        known = running.get(key)
        kept = sessions.setdefault(key, {"id": session["id"], "program": session.get("program"), "name": None, "runs": known is not None})
        kept["name"] = (known or {}).get("name") or kept["name"] or typed
        return session["id"]

    for handoff in reversed(design_queue.read_all(design_queue.folder(environ))[0]):       # oldest first, so a parent comes before its child
        taken = handoff["taken"] or {}
        if handoff.get("notNeeded") or max(agent_programs.seconds(handoff["queued"]) or 0, agent_programs.seconds(taken.get("time")) or 0) < since:
            continue
        links.append({"from": end(handoff.get("queuedSession"), handoff["queuedBy"]), "to": end(taken.get("session"), taken.get("by")),
                      "handoff": handoff["id"], "called": design_queue.called(handoff), "repository": handoff["repository"], "project": handoff["project"] or None,
                      "writtenBy": handoff["queuedBy"], "takenBy": taken.get("by"), "written": handoff["queued"], "taken": taken.get("time")})
    return {"days": days, "sessions": list(sessions.values()), "links": links}


def report(data):
    names = {s["id"]: s["name"] for s in data["sessions"]}
    known = [x for x in data["links"] if x["from"] or x["to"]]
    rep = Report(f"{len(data['links'])} handoff{'' if len(data['links']) == 1 else 's'} in {data['days']} days, {len(known)} with a session known by its ID"
                 if data["links"] else f"No handoff in {data['days']} days")
    if data["links"]:
        rep.section("Who came from whom", Table(["Written by", "Handoff", "Taken by"], [
            [names.get(x["from"]) or x["writtenBy"], x["called"], names.get(x["to"]) or x["takenBy"] or "nobody yet"] for x in data["links"]]))
    rep.section("Limits", Bullets(["A handoff from before kit 1.388.0 names its sessions only as they were typed", "A session started from words pasted "
                                   "by hand, or from an agent program's own button, leaves no handoff, so it is not here"]))
    return rep
