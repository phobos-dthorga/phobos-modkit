"""design-progress queue-page and queue-beside: what D'thorga Companion's Sessions page shows of the handoff queue (1.382.0;
phobos-companion's docs/starting-and-speaking.md, CC37 to CC45).

`page` is quick: the handoffs nobody has taken, each with its project's folder and the words a session is given, and the projects one can be
written for. `beside` asks design_plan which of them cannot run side by side, and takes some seconds, so the page asks for it afterwards.
**There is no second rule here**: every clash is `plan`'s own, turned to read from either end.
"""
from __future__ import annotations

from pathlib import Path

from . import claims, design_plan, design_progress, design_queue, games_list, paths, work_folders
from .report import Bullets, Report, Table

WAITS_FOR_IT = "waitsForIt"         # the other end of plan's "after": that one comes after this one
OWN, UNPLANNED, NO_TOUCHES = "own", "unplanned", "noTouches"
UNKNOWN = {OWN: "in somebody's own words, so nobody can tell what it changes", UNPLANNED: "its slice waits on something, or has no go to be built",
           NO_TOUCHES: "its slice names no files"}


def projects(environ=None):
    """[{"name", "root"}]: the repositories on the games list, and those the sessions at work stand in."""
    try:
        found = work_folders.everywhere(environ)
    except games_list.GamesListError:
        found = []                                              # the page still shows what waits; other reports say what is wrong with the list
    return [{"name": Path(f).name, "root": str(f)} for f in found]


def _folder_of(handoff, known):
    """The folder its session is to work in, or None where it is not on this PC."""
    root = handoff.get("root") or next((p["root"] for p in known if p["name"].casefold() == handoff["repository"].casefold()), None)
    return root if root and Path(root).is_dir() else None


def page(where, environ=None):
    known = projects(environ)
    found, unread = design_queue.read_all(where)
    chosen = paths.where(*design_queue.OPENS_IN, None, environ)
    choices = design_queue.OPENS_IN_CHOICES
    return {"folder": str(where), "unread": unread, "projects": known, "opensIn": chosen[1] if chosen and chosen[1] in dict(choices) else choices[0][0],
            "maxName": design_queue.MAX_NAME, "maxWords": design_queue.MAX_WORDS,
            "handoffs": [{**h, "own": design_queue.own(h), "called": design_queue.called(h), "folder": _folder_of(h, known), "opened": h.get("opened"),
                          "give": design_queue.to_give(h), "giveShort": design_queue.to_give_short(h)} for h in found if h["taken"] is None]}


def beside(where, environ=None):
    """{"handoffs": [{"id", "unknown": None or why nobody can tell, "clashes": [{"kind", "with", "handoff", "taken", "words"}], "held": [words]}]}. `with`
    is the other slice, `handoff` its handoff where it is queued, and `taken` who has that one."""
    found = design_queue.read_all(where)[0]
    waiting = [h for h in found if h["taken"] is None]
    queued = {}
    for h in reversed(found):                                   # the newest of a slice's handoffs is the one that counts
        if not design_queue.own(h) and not h.get("notNeeded"):
            queued |= {(h[design_queue.LIST].casefold(), s): h for s in design_queue.slices_of(h)}
    lists = {h[design_queue.LIST].casefold() for h in waiting if not design_queue.own(h)}
    roots = [p["root"] for p in projects(environ) if p["name"].casefold() in lists] if lists else []
    entries, clashes = {}, []
    if roots:
        try:
            meanings = claims.meanings(claims.board_file(environ), claims.known_names(environ))
        except claims.ClaimError:
            meanings = []
        read = [design_progress._each(root, lambda r: design_progress.read_progress(r, environ)) for root in roots]
        plan = design_plan.plan(read, meanings, environ, crossed=False)
        entries = {(e["repository"].casefold(), e["id"]): e for wave in plan["waves"] for e in wave}
        clashes = plan["clashes"]
    key = lambda end: (end["repository"].casefold(), end["id"])

    def one(h):
        if design_queue.own(h):
            return {"id": h["id"], "unknown": OWN, "clashes": [], "held": []}
        mine = [(h[design_queue.LIST].casefold(), s) for s in design_queue.slices_of(h)]
        known, told, held = [entries.get(m) for m in mine], [], []
        for c in clashes:
            if c["kind"] == design_plan.HELD:
                held += [c["words"]] if key(c["slice"]) in mine else []
                continue
            first = key(c["slice"]) in mine
            if c["kind"] == design_plan.MOD or first == (key(c["with"]) in mine):
                continue                                        # nothing of ours, or two slices of this one handoff
            other = c["with"] if first else c["slice"]
            its = queued.get(key(other))
            if its is None and not (first and c["kind"] == design_plan.AFTER):
                continue                                        # nobody has lined that one up, so it runs beside nothing
            told.append({"kind": c["kind"] if first or c["kind"] != design_plan.AFTER else WAITS_FOR_IT, "with": other["id"],
                         "handoff": its["id"] if its else None, "taken": (its["taken"] or {}).get("by") if its else None,
                         "words": c["words"].split(" (with ")[0] if c["kind"] == design_plan.FILES else c["words"]})
        once = list({(t["kind"], t["with"]): t for t in told}.values())
        return {"id": h["id"], "unknown": UNPLANNED if None in known else None if all(e["knowsTouches"] for e in known) else NO_TOUCHES, "clashes": once,
                "held": list(dict.fromkeys(held))}

    return {"handoffs": [one(h) for h in waiting]}


def report(data):
    rep = Report(f"{len(data['handoffs'])} handoff{'' if len(data['handoffs']) == 1 else 's'} wait to be started" if data["handoffs"] else
                 "No handoff waits to be started")
    if data["handoffs"]:
        rep.section("Waiting to start", Table(["Handoff", "What", "Folder", "Written", "Opened"], [
            [h["id"], h["called"], h["folder"] or f"{h['repository']}: not on this PC", h["queued"], (h["opened"] or {}).get("time")] for h in data["handoffs"]]))
    rep.section("Projects one can be written for", Bullets([p["root"] for p in data["projects"]] or ["none is listed, and no session is at work"]))
    if data["unread"]:
        rep.section("Files not read", Bullets([f"{u['file']}: {u['why']}" for u in data["unread"]]))
    return rep


def beside_report(data):
    rep = Report("What cannot run side by side, of the handoffs that wait", ["Reckoned by design-progress plan, from the files each slice names."])
    for h in data["handoffs"]:
        lines = [f"{c['with']}: {'it waits for this one' if c['kind'] == WAITS_FOR_IT else c['words']}" for c in h["clashes"]] + h["held"]
        rep.section(h["id"], Bullets(lines or [UNKNOWN[h["unknown"]] if h["unknown"] else "beside every other"]))
    return rep
