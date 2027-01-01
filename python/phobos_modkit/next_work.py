"""next-work: what needs the person, what can be started now, and what is held back and why (1.391.0; phobos-companion's docs/what-next.md, CC70 to
CC72, CC100 to CC104, slice cc-s25.2).

    next-work show [--kept]                       the whole answer; --kept sorts the last reading of the lists again, at once
    next-work mark KIND SLICE --repository R      the person's own word about one slice: it is not ready, put it first, it changes these files

**No second rule.** Ready, held back and clashing are design_plan's, what two touches share is design_progress's, who is at work is sessions_report's,
what waits to be started is design_queue's, and what needs the person is phone_summary's. This sorts what they say:

- **Groups**: ready slices of one project that change the same files, and so would wait for each other. Each says which file joined it.
- **Waves**: a group goes in the first wave where nothing changes its files. One that changes what a running session has claimed never goes in the first.
- **The order**: what the person put first, the newest press on top; then the waves, in the lists' order; then handoffs in the person's own words, oldest
  first.
- **A slice that names no files is never called ready**: nobody can tell what it clashes with.

Reading every list takes seconds, and minutes on a busy PC. So the last reading is kept in the kit's cache, and --kept sorts it again with the marks, the
sessions, the claims and the queue as they are now. `changed` says whether a list, a card or an answer was written since.

The person's words are kept in D'thorga Companion's own folder (`next-work.json`; PHOBOS_NEXT_WORK names another file, for tests). Nothing else is written,
and nothing here starts a session.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

from . import __version__, agent_programs, cache, claims, decisions, design_plan, design_progress as dp, design_queue, file_lock, games_list, phone_summary
from . import picks, sessions_report, work_folders
from .files import atomic_write
from .manifest import OWNER_PRESS, READS
from .paths import companion_data
from .progress import Progress
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3
VARIABLE, FILE_NAME = "PHOBOS_NEXT_WORK", "next-work.json"
FORMAT = 1
NOT_READY, READY, FIRST, IN_ORDER, FILES, NO_FILES = "not-ready", "ready", "first", "in-order", "files", "no-files"
KINDS = {NOT_READY: "it is not ready, with the words on standard input", READY: "takes that back", FIRST: "puts it before all others",
         IN_ORDER: "takes that back", FILES: "the files it changes, on standard input, one on each line", NO_FILES: "takes that back"}
MAX_WORDS, MAX_FILES = 2000, 50
WAITS, AFTER, TAKEN, YOURS = "waits", "after", "taken", "yours"
LOCK_WAIT_S, LOCK_STALE_S = 10, 60


class NextWorkError(ValueError):
    """A mark that cannot be kept, or a file of them that does not read, in words."""


def _key(repository, slice_id):
    return f"{repository.casefold()} {slice_id}"


# ---------------------------------------------------------------- the person's own marks

def marks_file(environ=None):
    environ = os.environ if environ is None else environ
    return Path(environ[VARIABLE]) if environ.get(VARIABLE) else companion_data(environ) / FILE_NAME


def read_marks(path):
    """{"repository slice": {"notReady": {words, at}, "first": at, "files": {touches, at}}}; a file that does not read is refused, never written over."""
    try:
        told = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as broken:
        raise NextWorkError(f"{path} does not read ({broken.__class__.__name__}), so nothing is written over it") from None
    if not isinstance(told, dict) or told.get("format") != FORMAT or not isinstance(told.get("slices"), dict):
        raise NextWorkError(f"{path} is not in a form this kit reads")
    return told["slices"]


def _files(words, home, environ):
    """The touches that lines or commas name, each a path with its repository's name before it where it is not <home>."""
    try:
        known = {Path(f).name.casefold(): Path(f).name for f in work_folders.everywhere(environ)}
    except games_list.GamesListError:
        known = {}
    found = []
    for part in (p.strip().strip("`\"'") for line in words.splitlines() for p in line.split(",")):
        if not part:
            continue
        first, _, rest = part.partition(" ")
        named = known.get(first.casefold()) if rest.strip() else None
        try:
            touch = dp._touch({"repository": named, "path": rest.strip()} if named and named.casefold() != home.casefold() else rest if named else part, "it")
        except dp.DesignError:
            raise NextWorkError(f"{part} is not a file or a folder in the repository, such as src/Page.svelte or docs/: no whole path, no .. and no *") from None
        if touch not in found:
            found.append(touch)
    if not found or len(found) > MAX_FILES:
        raise NextWorkError("it needs the files it changes" if not found else f"{len(found)} files, and there is room for {MAX_FILES}: name their folder")
    return found


def mark(kind, repository, slice_id, words="", environ=None, now=None):
    """Keeps one word of the person's about one slice. Returns the slice's marks as they now stand."""
    if not dp.REPOSITORY.match(repository) or not dp.SLICE_ID.match(slice_id):
        raise NextWorkError(f"{repository} {slice_id} is not a repository and a slice's ID")
    words, at, path = words.replace("\r\n", "\n").strip(), claims._now(now).isoformat(timespec="seconds"), marks_file(environ)
    if kind == NOT_READY and not 0 < len(words) <= MAX_WORDS:
        raise NextWorkError("say what it waits for" if not words else f"that is {len(words)} letters, and there is room for {MAX_WORDS}")
    found = {"touches": _files(words, repository, environ), "at": at} if kind == FILES else None
    try:
        with file_lock.held(Path(f"{path}.lock"), LOCK_WAIT_S, LOCK_STALE_S):
            marks = read_marks(path)
            one = dict(marks.get(_key(repository, slice_id)) or {})
            if kind in (READY, IN_ORDER, NO_FILES):
                one.pop({READY: "notReady", IN_ORDER: "first", NO_FILES: "files"}[kind], None)
            else:
                one.update({NOT_READY: {"notReady": {"words": words, "at": at}}, FIRST: {"first": at}, FILES: {"files": found}}[kind])
            marks = {k: v for k, v in {**marks, _key(repository, slice_id): one}.items() if v}
            atomic_write(path, (json.dumps({"format": FORMAT, "slices": marks}, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    except file_lock.LockBusy:
        raise NextWorkError("another window is writing these at this moment: try again") from None
    return one


# ---------------------------------------------------------------- the lists, read once and kept

def _stamps(roots, environ):
    """What every file the plan is read from looks like now: a list, a card, a pick, and the person's answers to them."""
    found = {}
    for root in map(Path, roots):
        for file in (*sorted((root / dp.FOLDER).glob("*.json")), root / decisions.CONFIG, root / picks.CONFIG, decisions.answers_file(root, environ),
                     picks.answers_file(root, environ)):
            try:
                info = file.stat()
            except OSError:
                continue
            found[str(file)] = [info.st_size, info.st_mtime_ns]
    return found


def read_plan(roots, environ=None, now=None, say=None):
    """The design plan of these repositories, with what sorting it again needs and no more."""
    say, stamps, read = say or Progress(environ), _stamps(roots, environ), []
    for n, root in enumerate(roots):
        say("Reading the design lists", n, len(roots), Path(root).name)
        read.append(dp._each(root, lambda r: dp.read_progress(r, environ)))
    plan = design_plan.plan(read, (), environ, crossed=False, raw=True)
    gos = {(r["repository"], s["id"]): s["go"] for r in read for p in r["projects"] for s in p["slices"] if isinstance(s["go"], dict)}
    base = lambda e: {k: e[k] for k in ("repository", "project", "projectTitle", "id", "name")}
    return {"format": FORMAT, "kit": __version__, "at": claims._now(now).isoformat(timespec="seconds"), "roots": [str(r) for r in roots], "stamps": stamps,
            "repositories": [{"repository": r["repository"], "refusal": r.get("refusal")} for r in read],
            "slices": [{**base(e), "go": gos.get((e["repository"], e["id"])), "touches": e["touchesRaw"], "waitingPieces": e["waitingPieces"]} for e in plan["ready"]],
            "after": [{**base(e), "after": e["after"]} for wave in plan["waves"] for e in wave if not e["ready"]],
            "heldBack": [{**base(h), "waitsOn": h["waitsOn"]} for h in plan["heldBack"]], "waitingForGo": len(plan["waitingForGo"])}


def _kept_file(environ):
    return cache.folder("next-work", environ=environ) / cache.shared_name("plan", FORMAT, ".json")


def kept_plan(roots, environ=None):
    """The last reading of these same repositories, or None."""
    try:
        told = json.loads(_kept_file(environ).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return told if isinstance(told, dict) and told.get("format") == FORMAT and told.get("roots") == [str(r) for r in roots] else None


# ---------------------------------------------------------------- the sorting: plain rules over plain data

def shared_file(a, b):
    """The file or folder two sets of touches share, each {"repository", ...}, as a list writes it, or None. The narrower of the two is named."""
    for x in a["touches"]:
        for y in b["touches"]:
            if dp.touches_overlap(x, y, a["repository"], b["repository"]):
                return dp.touch_words(x if len(x["path"]) >= len(y["path"]) else y, a["repository"])
    return None


def _joined(ready):
    """The groups: the slices of one project joined by a file they share, however many steps apart, each in the lists' order."""
    groups = []
    for one in ready:
        mine = [g for g in groups if (g[0]["repository"], g[0]["project"]) == (one["repository"], one["project"]) and any(shared_file(one, o) for o in g)]
        joined = [s for g in mine for s in g] + [one]
        at = groups.index(mine[0]) if mine else len(groups)
        groups = [g for g in groups if g not in mine]
        groups.insert(at, sorted(joined, key=lambda s: s["place"]))
    return groups


def _why_joined(group):
    """The files that hold a group together, each once: for every slice after the first, one it shares with another before or after it."""
    found = []
    for n, one in enumerate(group[1:], 1):
        found.append(next(filter(None, (shared_file(one, o) for o in [*group[:n], *group[n + 1:]])), None))
    return list(dict.fromkeys(filter(None, found)))


def _handoffs(queue):
    """The newest handoff of each slice that somebody still needs."""
    found = {}
    for h in sorted(queue, key=lambda h: h["queued"]):
        if not design_queue.own(h) and not h.get("notNeeded"):
            found[_key(h[design_queue.LIST], h["slice"])] = h
    return found


def _who(taken, sessions):
    """(the name of the session that took a handoff, how it stands)."""
    wanted, name = (taken.get("session") or {}).get("id"), claims.same_thing(taken["by"])
    one = next((s for s in sessions if (wanted and s["id"] == wanted) or (not wanted and name in map(claims.same_thing, [s["name"], *s["typed"]]))), None)
    return (one["name"], one["state"]) if one else (taken["by"], agent_programs.UNKNOWN)


def arrange(plan, marks, shown, queue, groups=True):
    """{"groups", "own", "heldBack", "unknown"} from the kept <plan>, the person's <marks>, the sessions' report and the queue. Without <groups>, every
    slice stands alone."""
    handoffs, ready, unknown = _handoffs(queue), [], []
    base = lambda e: {k: e[k] for k in ("repository", "project", "projectTitle", "id", "name")}
    held = [{**base(h), "kind": WAITS, "why": f"waits on {'; '.join(h['waitsOn'])}"} for h in plan["heldBack"]]
    held += [{**base(h), "kind": AFTER, "why": f"comes after {', '.join(h['after'])}, not built yet"} for h in plan["after"]]
    for place, one in enumerate(plan["slices"]):
        mine, handoff = marks.get(_key(one["repository"], one["id"])) or {}, handoffs.get(_key(one["repository"], one["id"]))
        named = (mine.get("files") or {}).get("touches", [])
        told = {**base(one), "go": one["go"], "waitingPieces": one["waitingPieces"], "touches": [*one["touches"], *(t for t in named if t not in one["touches"])],
                "first": mine.get("first"), "filesYours": bool(named), "place": place, "queued": None, "taken": None}
        if handoff and handoff["taken"]:
            name, state = _who(handoff["taken"], shown["sessions"])
            told["taken"] = {"by": name, "at": handoff["taken"]["time"], "state": state}
        elif handoff:
            told["queued"] = {"id": handoff["id"], "by": handoff["queuedBy"], "at": handoff["queued"], "opened": (handoff.get("opened") or {}).get("time")}
        if mine.get("notReady"):
            held.append({**base(one), "kind": YOURS, "why": mine["notReady"]["words"], "at": mine["notReady"]["at"]})
        elif told["taken"] and told["taken"]["state"] == agent_programs.RUNNING:
            held.append({**base(one), "kind": TAKEN, "why": f"{told['taken']['by']} took it, and still runs", "at": told["taken"]["at"]})
        else:
            (ready if told["touches"] else unknown).append(told)
    sets = _joined(ready) if groups else [[one] for one in ready]
    names = {s["id"]: s["name"] for s in shown["sessions"] if s["id"]}
    board = [{**c, "name": names.get((c.get("session") or {}).get("id"), c["by"])} for c in shown["claims"] if not c.get("run")]
    found = []
    for group in sets:
        group = sorted(group, key=lambda s: (s["first"] is None, s["place"]))
        touches = {"repository": group[0]["repository"], "touches": [t for s in group for t in s["touches"]]}
        claimed = [(c, t) for c in board if (t := design_plan.claimed_touch(c["what"], touches["touches"], touches["repository"]))]
        claimed = [{"kind": "session", "name": c["name"], "file": c["what"], "state": c["state"], "hours": c.get("hours")} for c, _ in claimed]
        found.append({"group": group, **touches, "first": max(filter(None, (s["first"] for s in group)), default=None), "place": min(s["place"] for s in group),
                      "running": [c for c in claimed if c["state"] == agent_programs.RUNNING], "alsoHeld": [c for c in claimed if c["state"] != agent_programs.RUNNING]})
    found.sort(key=lambda g: g["place"])
    found.sort(key=lambda g: g["first"] or "", reverse=True)
    waves = []
    for g in found:
        g["wave"] = 1 if g["running"] else 0
        while g["wave"] < len(waves) and any(shared_file(g, o) for o in waves[g["wave"]]):
            g["wave"] += 1
        while len(waves) <= g["wave"]:
            waves.append([])
        waves[g["wave"]].append(g)
    found.sort(key=lambda g: g["wave"] if not g["first"] else -1)
    shown_slice = lambda s: {**{k: s[k] for k in ("repository", "id", "name", "go", "waitingPieces", "filesYours", "queued", "taken")}, "first": bool(s["first"]),
                             "files": [dp.touch_words(t, s["repository"]) for t in s["touches"]]}
    label = lambda g: {"kind": "group", "name": g["group"][0]["name"], "id": g["group"][0]["id"]}
    return {"groups": [{"id": "+".join(s["id"] for s in g["group"]), **{k: g["group"][0][k] for k in ("repository", "project", "projectTitle")}, "wave": g["wave"] + 1,
                        "first": bool(g["first"]), "slices": [shown_slice(s) for s in g["group"]], "joinedBy": _why_joined(g["group"]), "alsoHeld": g["alsoHeld"],
                        "comesAfter": [*g["running"], *({**label(o), "file": f} for o in found if o["wave"] < g["wave"] and (f := shared_file(g, o)))]} for g in found],
            "own": sorted(({"id": h["id"], "name": h["name"], "repository": h["repository"], "by": h["queuedBy"], "at": h["queued"],
                            "opened": (h.get("opened") or {}).get("time")} for h in queue if design_queue.own(h) and h["taken"] is None), key=lambda h: h["at"]),
            "heldBack": held, "unknown": [{**shown_slice(s), "project": s["project"], "projectTitle": s["projectTitle"]} for s in unknown]}


# ---------------------------------------------------------------- what needs the person

def needs(shown, environ=None):
    """{"items", "count", "unread"}, the longest wait first. A repository's open cards are one item: how many, the oldest, and when it was asked."""
    waiting, questions, stopped, unread = phone_summary.needing(shown, environ)
    items = [{"kind": "session", "since": s["since"], "session": s} for s in waiting]
    items += [{"kind": "landing", "since": x["at"], "what": x["what"], "why": x["stopped"], "by": x["by"], "repository": x["repository"]} for x in stopped]
    cards = {}
    for repository, card in questions:
        cards.setdefault(repository, []).append(card)
    for repository, all_ in cards.items():
        all_.sort(key=lambda c: c["asked"] or "9999")
        items.append({"kind": "cards", "since": all_[0]["asked"] or None, "repository": repository, "cards": len(all_), "question": all_[0]["question"], "id": all_[0]["id"]})
    items.sort(key=lambda i: agent_programs.seconds(i["since"]) or float("inf"))
    return {"items": items, "count": len(waiting) + len(questions) + len(stopped), "unread": unread}


def show(roots=None, kept=False, groups=True, environ=None, now=None, shown=None, say=None):
    """The whole answer as plain data. <kept> never reads the lists: with no reading kept, `planAt` is None and there is nothing to start."""
    roots = [str(Path(r).resolve()) for r in roots or dp.plan_roots(environ)[0]]
    plan = kept_plan(roots, environ) if kept else None
    if plan is None and not kept:
        plan = read_plan(roots, environ, now, say)
        atomic_write(_kept_file(environ), json.dumps(plan, ensure_ascii=False).encode("utf-8"))
    shown = shown or sessions_report.show(environ, now)
    queue = design_queue.read_all(design_queue.folder(environ))[0]
    found = arrange(plan or {"slices": [], "after": [], "heldBack": []}, read_marks(marks_file(environ)), shown, queue, groups)
    return {"at": claims._now(now).isoformat(timespec="seconds"), "planAt": plan["at"] if plan else None, "changed": plan is None or plan["stamps"] != _stamps(roots, environ),
            "lists": len(roots), "refused": [r for r in (plan or {}).get("repositories", []) if r["refusal"]], "waitingForGo": plan["waitingForGo"] if plan else 0,
            "needs": needs(shown, environ), **found}


# ---------------------------------------------------------------- the command

def _need_words(item):
    if item["kind"] == "session":
        return f"{item['session']['name']} waits for your answer"
    if item["kind"] == "landing":
        return f"{item['what']} ({item['repository']}, by {item['by']}) stopped before it reached main: {item['why']}"
    return f"{item['repository']} has {item['cards']} open question{'' if item['cards'] == 1 else 's'}; the oldest: {item['question']}"


def _row(group):
    by = {}
    for c in group["comesAfter"]:
        by.setdefault(c.get("id") or c["name"], []).append(c["file"])
    after = "; ".join(f"{who} ({', '.join(files)})" for who, files in by.items())
    return [", ".join(s["id"] for s in group["slices"]), group["projectTitle"], "; ".join(s["name"] for s in group["slices"]), ", ".join(group["joinedBy"]), after]


def _report(data):
    now, later = ([g for g in data["groups"] if (g["wave"] == 1) is side] for side in (True, False))
    rep = Report(f"{len(now)} group{'' if len(now) == 1 else 's'} can start side by side now" if now else "Nothing with a go can start now")
    if data["planAt"] is None:
        rep.lines.append("The design lists were not read yet: ask without --kept.")
    elif data["changed"]:
        rep.lines.append(f"The lists were read at {data['planAt']}, and something in them changed since.")
    for one in data["refused"]:
        rep.lines.append(f"**{one['repository']}'s design lists are refused**: {one['refusal']}")
    if data["needs"]["items"]:
        rep.section("Needs you", Bullets([_need_words(i) for i in data["needs"]["items"]]))
    for title, groups in (("Side by side now", now), ("One after another", later)):
        if groups:
            rep.section(title, Table(["Slices", "Project", "What they build", "Together because they change", "Comes after"], [_row(g) for g in groups]))
    if data["own"]:
        rep.section("In somebody's own words", Bullets([f"{h['name']}, for {h['repository']}" for h in data["own"]]))
    if data["unknown"]:
        rep.section("Looks ready, but names no files, so no clash can be seen", Bullets([f"{s['repository']} {s['id']}: {s['name']}" for s in data["unknown"]]))
    if data["heldBack"]:
        rep.section("Held back", Bullets([f"{h['repository']} {h['id']}: {'you said: ' if h['kind'] == YOURS else ''}{h['why']}" for h in data["heldBack"]]))
    if data["waitingForGo"]:
        rep.section("Limits", Bullets([f"{data['waitingForGo']} more wait for a go: design-progress plan names them"]))
    return rep


def _parser():
    p = argparse.ArgumentParser(prog="next-work", description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("show", help="what needs the person, which slices can start side by side now, which come one after another, and what is held back and why")
    s.add_argument("--root", action="append", default=[], metavar="FOLDER", help="a repository (repeatable; default: every one on the games list that has design lists)")
    s.add_argument("--kept", action="store_true", help="sort the last reading of the lists again, which takes a second; `changed` says whether they were written since")
    s.add_argument("--no-groups", action="store_true", help="every slice by itself")
    m = sub.add_parser("mark", help="the person's own word about one slice, and nothing else is written. " + "; ".join(f"{k}: {v}" for k, v in KINDS.items()))
    m.add_argument("kind", choices=list(KINDS), help="which word")
    m.add_argument("id", help="the slice's ID")
    m.add_argument("--repository", required=True, metavar="NAME", help="the repository whose list holds it")
    for parser in (s, m):
        parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, out=None, environ=None, stdin=None):
    out, environ = out or sys.stdout, os.environ if environ is None else environ
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact, code = keep if args.no_redact else home_redactor(), EXIT_OK
    try:
        if args.report == "show":
            data = show(args.root, args.kept, not args.no_groups, environ)
            report = _report(data)
        else:
            words = (stdin or sys.stdin.buffer).read().decode("utf-8-sig") if args.kind in (NOT_READY, FILES) else ""
            data = {"ok": True, "marks": mark(args.kind, args.repository, args.id, words, environ)}
            report = Report(f"Kept: {args.repository} {args.id}, {args.kind.replace('-', ' ')}")
    except (NextWorkError, claims.ClaimError, UnicodeDecodeError) as refused:
        report, data, code = Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)}, EXIT_REFUSED
    out.write((envelope_text("next-work", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return code


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"show": {"question": "What needs me, what can be started now, and why is the rest held back?"},
                        "mark": {"effect": OWNER_PRESS, "note": "writes the person's own word about one slice in D'thorga Companion's folder (next-work.json)"}}}


if __name__ == "__main__":
    sys.exit(main())
