"""What is known about a fault in the game's log (1.394.0): when it was first noted and what changed just before, which version of our mod
was running, whose it is, what last changed that code, and whether it is known already (JS12 to JS17). Game-free: the log, the Workshop's
times and the temporary patches come from the game's adapter.
"""
from __future__ import annotations

from pathlib import Path

from . import changes, connections, feeds, products
from . import cache as derived
from .connections import lineage
from .known import (BY_NAME, BY_TIME, EXACT, LOOK, WARN, Statement, cant_tell, choose_line, iso, listed, moment, plural)
from .known_rows import _at, method_name
from .mod_runs import NEW_SHOWN

NEW, SINCE, UNKNOWN = "fault-new", "fault-since", "fault-start-unknown"
LINE_ORDER = (NEW, SINCE, UNKNOWN)
INSTALLS = ("installed", "went-back")
LIST_CHANGES = ("mod-list-change", "mod-list-unsubscribe", "mod-list-fetch-again")


def first_noted(runs, signature):
    """The earliest kept run whose new errors hold this one, or None."""
    return next((r for r in runs if any(e.get("id") == signature for e in r.get("new", []))), None)


def changed_before(facts, start, end):
    """(what was installed between two times, each product's last, newest first; how many times the mod list changed)."""
    within = [f for f in facts if (when := moment(f.get("time"))) is not None and start < when <= end]
    last = {}
    for fact in within:
        if fact["kind"] in INSTALLS and fact.get("product"):
            last.pop(fact["product"], None)
            last[fact["product"]] = fact
    return list(last.values())[::-1], sum(f["kind"] in LIST_CHANGES for f in within)


def _window(run):
    start = moment(run.get("previous_ended") or run.get("previous_started"))
    end = moment(run.get("started"))
    return (start, end) if start and end else None


def _after(facts, run):
    """{product, version, more} of what was installed just before a run; empty strings with nothing."""
    window = _window(run)
    done, _ = changed_before(facts, *window) if window else ([], 0)
    return {"product": done[0]["product"] if done else "", "version": done[0].get("version", "") if done else "", "more": max(0, len(done) - 1)}


def started(group, log, runs, facts, read):
    """JS12: when the error was first noted, with what was installed just before (JS13) in the same breath."""
    source = "the game's kept runs"
    if not group["error"]:
        return cant_tell("JS12", UNKNOWN, "only errors are followed from run to run, not warnings", source, read)
    run = first_noted(runs, group["id"])
    new_here = group["id"] in (log.get("new") or [])
    if run is None and not new_here:
        why = (f"no kept run noted it as new. It is older than the first of them ({runs[0]['started'][:10]}), or came in a run with more new "
               f"errors than the {NEW_SHOWN} kept, or in one that could not be compared") if runs else "no finished run has been kept yet"
        return cant_tell("JS12", UNKNOWN, why, source, read)
    if run is None or run["started"] == log["started"]:
        here = run or {"started": log["started"], "previous_ended": log.get("previousEnded", "")}
        values = {"run": here["started"], **_after(facts, here)}
        after = (f", after {values['product']} {values['version']}" + (f" and {plural(values['more'], 'other')}" if values["more"] else "")
                 + " was installed") if values["product"] else ""
        return Statement("JS12", NEW, f"First noted in this run{after}.", values, BY_TIME if after else EXACT, source, read, [], WARN)
    again = sum(any(e.get("id") == group["id"] for e in r.get("new", [])) for r in runs)
    return Statement("JS12", SINCE, f"Noted since {run['started'][:10]}" + (f", new again in {again - 1:,} later runs." if again > 1 else "."),
                     {"run": run["started"], "again": again - 1}, EXACT, source, read, [])


def before(group, log, runs, facts, adapter, environ, settings, read):
    """JS13: what changed between the run that first noted it and the one before."""
    source = "the history of installs, the mod list and Steam's record"
    run = first_noted(runs, group["id"]) or ({"started": log["started"], "previous_ended": log.get("previousEnded", "")}
                                             if group["id"] in (log.get("new") or []) else None)
    window = _window(run) if run else None
    if window is None:
        return cant_tell("JS13", "fault-before-unknown", "it is not known when it started", source, read)
    done, lists = changed_before(facts, *window)
    arrived = adapter.arrived(*window, environ, settings) if hasattr(adapter, "arrived") else None
    names = [f"{f['product']} {f.get('version', '')}".strip() for f in done]
    values = {"installs": len(done), "lists": lists, "workshop": -1 if arrived is None else len(arrived), "names": listed(names),
              "updates": listed([a["name"] for a in arrived or []])}
    parts = [f"installed {values['names']}"] * bool(done) + [f"the mod list changed {plural(lists, 'time')}"] * bool(lists) \
        + [f"{plural(values['workshop'], 'Workshop update')} published ({values['updates']})"] * bool(arrived)
    unread = "" if arrived is not None else " Workshop updates could not be read."
    if not parts:
        return Statement("JS13", "fault-before-nothing", f"Nothing we keep changed between that run and the one before.{unread}", values, BY_TIME,
                         source, read)
    to = [{"kind": "version", "product": f["product"], "version": f.get("version", ""), "changelog": f.get("changelog", "")} for f in done[:3]]
    return Statement("JS13", "fault-before", f"Just before: {'; '.join(parts)}. What came first is not always the cause.{unread}", values, BY_TIME,
                     source, read, to, LOOK)


def version_running(group, log, ours, read):
    """JS14: the version of each of our mods the fault names, from the log's own line. None when it names none of ours."""
    mine = [p for p in ours if any(name in mod for mod in group["mods"] for name in p.names)]
    if not mine:
        return None
    source = "the log's own line"
    said = [(p.name, log["versions"][n]) for p in mine for n in p.names if n in log["versions"]]
    if not said:
        return cant_tell("JS14", "fault-version-unknown", f"{mine[0].name} does not write its version into the log", source, log["read"])
    return Statement("JS14", "fault-version", f"{said[0][0]} {said[0][1]} was running.", {"product": said[0][0], "version": said[0][1]}, EXACT,
                     source, log["read"], [{"kind": "version", "product": said[0][0], "version": said[0][1]}])


def whose(group, adapter, read):
    """JS15: the mods the log's clues name, and how sure each kind of clue is."""
    source, exact = "the log's clues", getattr(adapter, "EXACT_CLUES", frozenset())
    named = [c for c in group["clues"] if c["mod"]]
    if not named:
        return cant_tell("JS15", "fault-mod-unknown", "nothing in it names a mod", source, read)
    clue = next((c for c in named if c["kind"] in exact), named[0])
    sure = EXACT if clue["kind"] in exact and " or " not in clue["mod"] else BY_NAME
    others = [m for m in group["mods"] if m != clue["mod"]]
    return Statement("JS15", "fault-mod", f"Names {clue['mod']}" + (f", and {listed(others)}" if others else "")
                     + ". Named is not the same as at fault.", {"mod": clue["mod"], "others": len(others), "clue": clue["value"]}, sure, source,
                     read, [{"kind": "mod", "id": clue["mod"]}])


def our_code(group, roots, environ, settings, read):
    """JS16: the first method of ours in the error's stack, and the commit that last changed it with what it wrote in a changelog."""
    source = "the error's stack, the code map and git"
    if not group["methods"]:
        return cant_tell("JS16", "fault-code-unknown", "the message carries no stack", source, read)
    names = list(dict.fromkeys(method_name(m) for m in group["methods"]))
    for root in roots:
        try:
            conn = connections.open_graph(root, environ, settings)
        except connections.ConnectionsError:
            continue
        try:
            node = next((n for n in (connections.node(conn, f"cs:{name}") for name in names) if n and not n["external"] and n["line"]), None)
        finally:
            conn.close()
        if node is None:
            continue
        code = {"kind": "code", "id": node["id"], "file": node["file"], "line": node["line"], "repository": Path(root).name}
        commits = lineage.commits_touching(root, node["file"], node["line"], node["end"] or node["line"], 1)
        if not commits:
            return Statement("JS16", "fault-our-code", f"Its stack goes through our {node['name']}.", {"thing": node["name"]}, EXACT, source, read,
                             [code], LOOK)
        commit, when, subject = commits[0]
        wrote = lineage.entries_written(root, commit)
        values = {"thing": node["name"], "last": iso(_at(when)), "subject": subject, "product": wrote[0]["product"] if wrote else ""}
        return Statement("JS16", "fault-code-changed", f"Its stack goes through our {node['name']}, last changed {values['last'][:10]}: {subject}",
                         values, EXACT, source, read, [code, {"kind": "commit", "id": commit[:12], "repository": Path(root).name}], LOOK)
    return Statement("JS16", "fault-not-our-code", "No method of ours is in its stack.", {"count": len(names)}, EXACT, source, read)


def already_known(group, roots, adapter, environ, settings, read):
    """JS17: a temporary patch of ours on a method in its stack, or a known problem that names its mods."""
    source, members = "our temporary patches and the known problems feed", {".".join(method_name(m).split(".")[-2:]) for m in group["methods"]}
    types = {m.rpartition(".")[0] for m in members}
    for root in roots if hasattr(adapter, "temporary_patches") else ():
        for patch in adapter.temporary_patches(root):
            for member in patch["members"]:
                if member in members or (member.endswith(".*") and member[:-2] in types):
                    return Statement("JS17", "fault-patched", f"We patch {member} for a fault of {patch['mod']} ({patch['patch']}, row {patch['row']}).",
                                     {"member": member, "patch": patch["patch"], "mod": patch["mod"], "row": str(patch["row"])}, BY_NAME, source,
                                     read, [{"kind": "mod", "id": patch["mod"]}], LOOK)
    for origin, content in feeds.kept_contents(derived.folder(feeds.CACHE_FOLDER, None, environ, settings), "known-problems"):
        for problem in content["problems"]:
            if {m["name"] for m in problem["mods"]} & set(group["mods"]) and not problem.get("fixed"):
                return Statement("JS17", "fault-known", f"A known problem names its mod: {problem['what']}",
                                 {"what": problem["what"], "do": problem["do"], "from": origin}, BY_NAME, source, read, [], LOOK)
    return Statement("JS17", "fault-not-known", "No temporary patch of ours or known problem matches it. Whether a report is posted is not kept "
                     "where this can read it.", {}, BY_NAME, source, read)


def lines(log, runs, facts, read):
    """{signature id: Statement} for every error of the log; a warning has no line."""
    found = {}
    for group in log["groups"]:
        if group["error"]:
            line = started(group, log, runs, facts, read)
            line.line = True
            found[group["id"]] = line
    return found


def _name_places(found, roots, facts, adapter, environ, settings):
    """Says where each link's thing lives: the repository of a product of ours, or another author's mod by its package ID."""
    homes = {name: (Path(root).name, p) for root in roots for p in products.load_or_none(root) for name in p.names}
    installed = {f.get("product"): f["repository"] for f in facts if f.get("repository")}
    leads = [to for statement in found for to in statement.to]
    packages = ({mod["name"]: identity for identity, mod in adapter.mods_by_id(environ, settings).items()}
                if hasattr(adapter, "mods_by_id") and any(to["kind"] == "mod" and to["id"] not in homes for to in leads) else {})
    for to in leads:
        name = to.get("product") or to.get("id")
        if to["kind"] == "version" and "repository" not in to:
            repository, product = homes.get(name, (installed.get(name), None))
            to.update({"repository": repository} if repository else {})
            if product is not None and not to.get("changelog"):
                to["changelog"] = product.changelog
        elif to["kind"] == "mod" and name in homes:
            to.update({"repository": homes[name][0], "folder": homes[name][1].folder})
        elif to["kind"] == "mod" and name in packages:
            to["package"] = packages[name]


def focus(group, log, runs, facts, roots, adapter, environ=None, settings=None, read=""):
    ours = [p for root in roots for p in products.load_or_none(root)]
    found = [started(group, log, runs, facts, read), before(group, log, runs, facts, adapter, environ, settings, read),
             version_running(group, log, ours, read), whose(group, adapter, log["read"]), our_code(group, roots, environ, settings, iso()),
             already_known(group, roots, adapter, environ, settings, iso())]
    found = [s for s in found if s is not None]
    _name_places(found, roots, facts, adapter, environ, settings)
    choose_line(found, LINE_ORDER)
    return found
