"""sessions family: which session came from which, as D'thorga Companion's Sessions page will draw it (1.388.0; phobos-companion's
docs/what-next.md, CC81 to CC83, slice cc-s26).

Two things say so, and neither is kept here: a handoff names the session that wrote it and the one that took it (design_queue.py); and a session that
began with the very words another one offered, as an editor's own button does it, came from that one (session_records.origins, 1.392.0). The rest is
worked out when asked:

- **A branch is one design**: the project of the handoff a session took, else of the first slice its first words name, else its parent's, else what most
  that came from it are for. With none of those it is under no design, and told so.
- **A session nothing joins to another is counted and not drawn**, unless it runs now.
- **A session started from a handoff has a parent only in this picture.** It goes on when the other ends, and neither has a say over the other.
- **A handoff written by the person has no session behind it**, and one an older kit wrote names none: both are told as they are.
- **A name is the one its agent program gives now, else the one typed as it took or wrote the handoff.**
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from . import agent_programs, design_progress, design_queue, session_records
from .report import Bullets, Report, Table

DAYS = 30


def _key(session):
    return (session.get("program"), session["id"]) if isinstance(session, dict) and session.get("id") else None


def _designs(environ):
    """{a project's ID: its title}, from every design list on the games list. A list that does not read names nothing."""
    found = {}
    for root in design_progress.plan_roots(environ)[0]:
        for file in sorted((Path(root) / design_progress.FOLDER).glob("*.json")):
            try:
                project = json.loads(file.read_text(encoding="utf-8"))["project"]
                found.setdefault(project["id"], project["title"])
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return found


def _branches(people, designs):
    """The tree: a branch for each design, its leaves in the order to draw them, each under the one it came from where that one is for the same design.
    `people` is {ID: {"from", "project", ...}}. Returns (the branches, how many sessions nothing joins and that do not run)."""
    children = {}
    for identity, one in people.items():
        if one["from"] not in people or one["from"] == identity:
            one["from"] = None
        else:
            children.setdefault(one["from"], []).append(identity)
    began = lambda identity: agent_programs.seconds(people[identity]["began"]) or 0
    order = sorted(people, key=lambda i: (began(i), i))                                    # a parent began before its child
    for identity in order:
        one = people[identity]
        if not one["project"] and one["from"]:
            one["project"] = people[one["from"]]["project"]
    for identity in reversed(order):
        said = Counter(p for c in children.get(identity, ()) if (p := people[c]["project"]))
        if not people[identity]["project"] and said:
            people[identity]["project"] = said.most_common(1)[0][0]
    drawn = [i for i in order if people[i]["from"] or i in children or people[i]["runs"]]
    branches, seen = {}, set()

    def walk(identity, depth):
        if identity in seen:
            return
        seen.add(identity)
        one, parent = people[identity], people.get(people[identity]["from"])
        same = parent is not None and parent["project"] == one["project"]
        branches.setdefault(one["project"], []).append({
            "id": identity, "name": one["name"], "doing": one["doing"], "runs": one["runs"], "began": one["began"], "last": one["last"], "how": one["how"],
            "depth": depth, "parent": one["from"] if same else None, "across": parent["name"] if parent is not None and not same else None,
            "folder": Path(one["cwd"]).name if one["cwd"] else None})
        for child in sorted(children.get(identity, ()), key=lambda c: (began(c), c)):
            if people[child]["project"] == one["project"]:
                walk(child, depth + 1)

    for identity in drawn:
        parent = people.get(people[identity]["from"])
        if parent is None or parent["project"] != people[identity]["project"]:
            walk(identity, 0)
    for identity in drawn:                                                                  # two that name each other have no first one
        walk(identity, 0)
    found = [{"project": project, "title": designs.get(project, project) if project else None, "runs": sum(x["runs"] for x in leaves),
              "last": max((x["last"] for x in leaves if x["last"]), key=agent_programs.seconds, default=None), "leaves": leaves} for project, leaves in branches.items()]
    found.sort(key=lambda b: (b["project"] is None, -bool(b["runs"]), -(agent_programs.seconds(b["last"]) or 0)))
    return found, len(people) - len(drawn)


def look(environ=None, now=None, days=DAYS, own=(), shown=None):
    """{"days", "sessions": [{"id", "program", "name", "runs"}], "links": [...], "branches": [...], "alone"}: each link is one handoff, from the session that
    wrote it to the one that took it. Either end is None where no session is known. `own` are the running sessions as sessions_report reads them, and
    `shown` its whole answer, which says what each is doing. `branches` is the tree, and `alone` how many sessions nothing joins to another."""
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
    # A typed name says nothing of an ID another program gave, so the tree joins by ID alone.
    doing = {s["id"]: s["doing"] for s in (shown or {}).get("sessions", ()) if s["id"]}
    designs, people = _designs(environ), {}
    blank = lambda: {"name": None, "cwd": None, "began": None, "last": None, "slices": [], "from": None}
    begun = session_records.origins(since, environ)
    for identity in dict.fromkeys([*begun, *(s["id"] for s in own), *(s["id"] for s in sessions.values())]):
        one = {**blank(), **begun.get(identity, {})}
        known = next((s for s in own if s["id"] == identity), None)
        typed = next((s["name"] for s in sessions.values() if s["id"] == identity), None)
        named = next((p for s in one["slices"] if (p := s.split("-s")[0]) in designs), None)
        people[identity] = {"name": (known or {}).get("name") or one["name"] or typed, "cwd": one["cwd"] or (known or {}).get("cwd"), "began": one["began"],
                            "last": one["last"], "runs": known is not None, "doing": doing.get(identity) or ("unknown" if known else "off"), "project": named,
                            "from": one["from"], "how": "offered" if one["from"] else None}
    for link in links:
        if link["to"] in people:
            one = people[link["to"]]
            one["project"] = link["project"] or one["project"]
            one["began"] = one["began"] or link["taken"]
            if link["from"]:
                one.update({"from": link["from"], "how": "handoff"})
    branches, alone = _branches(people, designs)
    return {"days": days, "sessions": list(sessions.values()), "links": links, "branches": branches, "alone": alone}


def report(data):
    names = {s["id"]: s["name"] for s in data["sessions"]}
    leaves = [leaf for branch in data["branches"] for leaf in branch["leaves"]]
    came = sum(bool(leaf["how"]) for leaf in leaves)
    rep = Report(f"{came} session{'' if came == 1 else 's'} of the last {data['days']} days came from another, on {len(data['branches'])} "
                 f"branch{'' if len(data['branches']) == 1 else 'es'}" if leaves else f"No session of the last {data['days']} days came from another")
    for branch in data["branches"]:
        rep.section(branch["title"] or "Under no design", Table(["Session", "Came from", "Now"], [
            ["\u2003" * leaf["depth"] + (leaf["name"] or "with no name"), leaf["across"] or next((o["name"] for o in branch["leaves"] if o["id"] == leaf["parent"]), None) or "",
             "running" if leaf["runs"] else ""] for leaf in branch["leaves"]]))
    if data["links"]:
        rep.section("Handoffs", Table(["Written by", "Handoff", "Taken by"], [
            [names.get(x["from"]) or x["writtenBy"], x["called"], names.get(x["to"]) or x["takenBy"] or "nobody yet"] for x in data["links"]]))
    rep.section("Limits", Bullets([
        *([f"{data['alone']} more began by themselves, and nothing came from them"] if data["alone"] else []),
        "A session started from words changed after they were offered, or pasted by hand, is not joined to the one that wrote them",
        "A handoff from before kit 1.388.0 names its sessions only as they were typed"]))
    return rep
