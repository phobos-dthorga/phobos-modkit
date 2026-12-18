"""design-progress: how far along each design project is, slice by slice, and what each slice waits on (1.283.0).

    design-progress list --root REPO [--root REPO ...]   every project's slices: designed, answered, built, seen in play, waits
    design-progress check --root REPO                    refuses a list the reader would refuse, or one that lost an ID HEAD had
    design-progress brief --root REPO [--root REPO ...]  a few lines for a session's start: slices with a go to build, and goes asked

A repository lists each design project in its own file, config/designs/<project>.json (the owner's cards dp-where and dp-format,
18 Dec 2026): the project, then its slices in the order they were planned, each with at most one level of pieces. **Only two things
are typed by hand**: whether a slice is firm or a sketch, and where it was built (a mod and a version). The rest is worked out:
"answered" from the cards that name the slice, "seen in play" from the owner's test-list verdicts. Those two are not worked out yet
(phobos-rimworld's slices dp-s2 and dp-s4); `list` says so on every slice rather than guess. docs/design-progress.md holds the format.

**IDs are never reused.** A dropped slice stays, with its reason; a merged one names the slice it went into. `check` refuses a list
that loses an ID the last commit had, a second slice with an ID already used, two projects with one ID, and a sketch that is marked
built or names a version. It reads what is staged when the commit guard asks, as the gate's other readers do.

It only reads: the repository's list files, and the last commit's copies of them through git.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

from .gate import tree
from .manifest import READS
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
FOLDER = "config/designs"
SCHEMA_VERSION = 1
FIRM, SKETCH, DROPPED, MERGED = "firm", "sketch", "dropped", "merged"
STATES = (FIRM, SKETCH, DROPPED, MERGED)
WAITS = "waits"
PROJECT_ID = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
VERSION = re.compile(r"^\d+\.\d+\.\d+$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_TEXT = 2000
NOT_YET = "not worked out yet"
ANSWERED_LATER = f"{NOT_YET}: comes from the cards that name the slice (slice dp-s2)"
SEEN_LATER = f"{NOT_YET}: comes from the owner's test-list verdicts (slice dp-s4)"


class DesignError(ValueError):
    """What is wrong with a repository's design lists, in words."""


def _text(value, limit=MAX_TEXT):
    return value.strip()[:limit] if isinstance(value, str) else ""


def _words(item, key, where, required=True, limit=MAX_TEXT):
    value = item.get(key)
    if value is None and not required:
        return ""
    if not isinstance(value, str) or not value.strip():
        raise DesignError(f"{where}: {key!r} must be words")
    return _text(value, limit)


def _list_of_words(item, key, where):
    value = item.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise DesignError(f"{where}: {key!r} must be a list of words")
    return [v.strip() for v in value]


def slice_pattern(project_id):
    """A slice ID of this project: the project's ID, any part prefixes, then s and a number (wi-s2, sub-yd-s2)."""
    return re.compile(rf"^{re.escape(project_id)}-(?:[a-z][a-z0-9]*-)*s[1-9][0-9]*$")


def _built(item, where):
    value = item.get("built", [])
    if not isinstance(value, list):
        raise DesignError(f"{where}: 'built' must be a list of {{\"mod\": ..., \"version\": ...}}")
    found = []
    for one in value:
        if not isinstance(one, dict):
            raise DesignError(f"{where}: each 'built' entry must name a mod and a version")
        mod = _words(one, "mod", where, limit=200)
        version = _words(one, "version", where, limit=40)
        if not VERSION.match(version):
            raise DesignError(f"{where}: {mod}'s version {version!r} must be three numbers, as 1.2.3")
        found.append({"mod": mod, "version": version})
    return found


def _go(item, where):
    value = item.get("go", WAITS)
    if value == WAITS:
        return WAITS
    if not isinstance(value, dict):
        raise DesignError(f"{where}: 'go' must be \"waits\", or the owner's go as {{\"date\": ..., \"words\": ...}}")
    date = _words(value, "date", where, limit=10)
    if not DATE.match(date):
        raise DesignError(f"{where}: the go's date {date!r} must be YYYY-MM-DD")
    return {"date": date, "words": _words(value, "words", where)}


def _state_fields(item, where, allowed):
    state = item.get("state", FIRM)
    if state not in allowed:
        raise DesignError(f"{where}: state {state!r} must be one of {', '.join(allowed)}")
    out = {"state": state}
    if state == DROPPED:
        out["why"] = _words(item, "why", where)
    elif state == MERGED:
        out["into"] = _words(item, "into", where, limit=80)
    return out


def _piece(item, slice_id, number, where):
    if not isinstance(item, dict):
        raise DesignError(f"{where}: each piece must be an object")
    piece_id = item.get("id")
    if not isinstance(piece_id, str) or not re.match(rf"^{re.escape(slice_id)}\.[1-9][0-9]*$", piece_id):
        raise DesignError(f"{where}: piece {number}'s id {piece_id!r} must be the slice's id, a dot and a number ({slice_id}.1)")
    where = f"{where}, {piece_id}"
    if "pieces" in item:
        raise DesignError(f"{where}: a piece never has pieces of its own (one level only)")
    return {"id": piece_id, "name": _words(item, "name", where, limit=300), **_state_fields(item, where, (FIRM, DROPPED, MERGED)),
            "rows": _list_of_words(item, "rows", where), "built": _built(item, where)}


def _slice(item, project_id, where):
    if not isinstance(item, dict):
        raise DesignError(f"{where}: each slice must be an object")
    slice_id = item.get("id")
    if not isinstance(slice_id, str) or not slice_pattern(project_id).match(slice_id):
        raise DesignError(f"{where}: slice id {slice_id!r} must be the project's id, then -s and a number ({project_id}-s1)")
    where = f"{where}, {slice_id}"
    one = {"id": slice_id, "name": _words(item, "name", where, limit=300), **_state_fields(item, where, STATES),
           "go": _go(item, where), "after": _list_of_words(item, "after", where), "waits": _list_of_words(item, "waits", where),
           "rows": _list_of_words(item, "rows", where), "built": _built(item, where)}
    pieces = item.get("pieces", [])
    if not isinstance(pieces, list):
        raise DesignError(f"{where}: 'pieces' must be a list")
    one["pieces"] = [_piece(p, slice_id, n, where) for n, p in enumerate(pieces, 1)]
    if one["pieces"] and one["built"]:
        raise DesignError(f"{where}: a slice with pieces is built through its pieces; name each piece's versions, not the slice's")
    if one["state"] == SKETCH:
        if one["built"] or any(p["built"] for p in one["pieces"]):
            raise DesignError(f"{where}: a sketch can never be marked built or name a version; firm it first")
        if one["go"] != WAITS:
            raise DesignError(f"{where}: a sketch cannot have a go; firm it first")
    if slice_id in one["after"]:
        raise DesignError(f"{where}: a slice cannot come after itself")
    return one


def parse(text, where):
    """One project's list from a config/designs/<project>.json's text, checked on its own; raises DesignError with the reason."""
    try:
        data = json.loads(text)
    except ValueError as error:
        raise DesignError(f"{where} could not be read: {error}") from None
    if not isinstance(data, dict) or data.get("schemaVersion") != SCHEMA_VERSION:
        raise DesignError(f"{where} must hold schemaVersion {SCHEMA_VERSION}")
    project = data.get("project")
    if not isinstance(project, dict):
        raise DesignError(f"{where} must hold a project")
    project_id = project.get("id")
    if not isinstance(project_id, str) or not PROJECT_ID.match(project_id):
        raise DesignError(f"{where}: the project's id {project_id!r} must be lower-case letters and digits, with hyphens between")
    stem = PurePosixPath(str(where).replace("\\", "/")).stem
    if stem != project_id:
        raise DesignError(f"{where}: the file must be named after its project, {project_id}.json")
    since = project.get("since", {})
    if not isinstance(since, dict) or not all(isinstance(v, str) and VERSION.match(v) for v in since.values()):
        raise DesignError(f"{where}: 'since' must map each mod to the first version checked, as {{\"PhobosFramework\": \"0.786.0\"}}")
    slices = data.get("slices")
    if not isinstance(slices, list):
        raise DesignError(f"{where} must hold a list of slices")
    found = {"id": project_id, "title": _words(project, "title", where, limit=300),
             "records": _list_of_words(project, "records", where), "since": dict(since),
             "slices": [_slice(s, project_id, where) for s in slices], "file": str(where)}
    return found


def ids(projects):
    """Every slice and piece ID the projects hold, with the project each is in."""
    found = {}
    for project in projects:
        for one in project["slices"]:
            found[one["id"]] = project["id"]
            for piece in one["pieces"]:
                found[piece["id"]] = project["id"]
    return found


def cross_check(projects):
    """What is wrong across a repository's lists together: two projects with one ID, an ID used twice, and an `after` or `into`
    naming a slice no list holds. Raises DesignError."""
    seen_projects, seen = {}, {}
    for project in projects:
        if project["id"] in seen_projects:
            raise DesignError(f"two projects are called {project['id']!r}: {seen_projects[project['id']]} and {project['file']}")
        seen_projects[project["id"]] = project["file"]
        for one in project["slices"]:
            for each in [one, *one["pieces"]]:
                if each["id"] in seen:
                    raise DesignError(f"{project['file']}: {each['id']} is used twice; an ID is never reused")
                seen[each["id"]] = project["id"]
    for project in projects:
        for one in project["slices"]:
            for each in [one, *one["pieces"]]:
                for named in each.get("after", []) + ([each["into"]] if each.get("into") else []):
                    if named not in seen:
                        raise DesignError(f"{project['file']}: {each['id']} names {named}, which no list holds")
                if each.get("into") == each["id"]:
                    raise DesignError(f"{project['file']}: {each['id']} cannot be merged into itself")


def read(files):
    """Every project in a tree (gate.tree's Disk or Staged), checked alone and together; raises DesignError."""
    names = sorted(files.glob(f"{FOLDER}/*.json"))
    projects = [parse(files.read_text(name), name) for name in names]
    cross_check(projects)
    return projects


def load(root, environ=None):
    """A repository's projects as they stand on disk; [] without config/designs. Raises DesignError for a list that is wrong."""
    folder = Path(root) / FOLDER
    if not folder.is_dir():
        return []
    projects = [parse(path.read_text(encoding="utf-8"), f"{FOLDER}/{path.name}") for path in sorted(folder.glob("*.json"))]
    cross_check(projects)
    return projects


def _git(root, *args):
    try:
        done = subprocess.run(["git", "-C", str(root), "-c", "core.quotepath=false", *args], capture_output=True, check=False)
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def at_head(root):
    """{ID: project} for every slice and piece the last commit's lists held; None when there is no last commit to read."""
    listing = _git(root, "ls-tree", "-z", "--name-only", "HEAD", f"{FOLDER}/")
    if listing is None:
        return None
    found = {}
    for name in sorted(n for n in listing.decode("utf-8", "replace").split("\0") if n.endswith(".json")):
        blob = _git(root, "show", f"HEAD:{name}")
        if blob is None:
            continue
        try:
            found.update(ids([parse(blob.decode("utf-8"), name)]))
        except (DesignError, UnicodeDecodeError):
            data = _loose_ids(blob)
            found.update(data)
    return found


def _loose_ids(blob):
    """The IDs a last commit's list held even when that list does not read cleanly today (an older form), so a loss still shows."""
    try:
        data = json.loads(blob.decode("utf-8", "replace"))
    except ValueError:
        return {}
    project = str((data.get("project") or {}).get("id") or "") if isinstance(data, dict) else ""
    found = {}
    for one in data.get("slices") or [] if isinstance(data, dict) else []:
        if isinstance(one, dict) and isinstance(one.get("id"), str):
            found[one["id"]] = project
            for piece in one.get("pieces") or []:
                if isinstance(piece, dict) and isinstance(piece.get("id"), str):
                    found[piece["id"]] = project
    return found


def check(root, environ=None):
    """The gate's reading: (projects, the tree read, IDs lost since HEAD or None when there is no HEAD). Raises DesignError for a
    list that is wrong, and for one that lost an ID the last commit held."""
    files = tree.at(root, environ)
    projects = read(files)
    before = at_head(root)
    if before is not None:
        now = ids(projects)
        lost = sorted(i for i in before if i not in now)
        if lost:
            raise DesignError(f"{', '.join(lost)} {'was' if len(lost) == 1 else 'were'} in the last commit's lists and "
                              "are gone; an ID is never removed: mark the slice dropped, with why, or merged, with into")
    return projects, files.kind, before is not None


def built_step(one):
    """Whether a slice is built: its own versions named, or, with pieces, every piece not dropped or merged has its versions."""
    if one["state"] != FIRM:
        return False
    live = [p for p in one["pieces"] if p["state"] == FIRM]
    return all(p["built"] for p in live) if live else bool(one["built"])


def progress(projects):
    """Each project with each slice's four steps and what it waits on, as far as dp-s1 works them out."""
    built = {s["id"] for p in projects for s in p["slices"] if built_step(s)}
    out = []
    for project in projects:
        rows = []
        for one in project["slices"]:
            waits = []
            if one["state"] == FIRM and not built_step(one):
                if one["go"] == WAITS:
                    waits.append("a go")
                waits += [f"slice {a}" for a in one["after"] if a not in built]
            if one["state"] in (FIRM, SKETCH):
                waits += one["waits"]
            pieces_built = sum(1 for p in one["pieces"] if p["state"] == FIRM and p["built"])
            pieces_live = sum(1 for p in one["pieces"] if p["state"] == FIRM)
            rows.append({**one, "steps": {"designed": one["state"] == FIRM, "answered": None, "built": built_step(one),
                                          "seenInPlay": None},
                         "notYet": {"answered": ANSWERED_LATER, "seenInPlay": SEEN_LATER},
                         "piecesBuilt": pieces_built, "piecesLive": pieces_live, "waitsOn": waits})
        out.append({**project, "slices": rows})
    return out


def _each(root, read_one):
    entry = {"repository": Path(root).resolve().name, "root": str(Path(root).resolve())}
    try:
        entry["projects"] = read_one(root)
    except DesignError as refused:
        entry["projects"], entry["refusal"] = [], str(refused)
    return entry


def _step(value):
    return "yes" if value else ""


def _waits(one):
    return "; ".join(one["waitsOn"])


def list_report(repositories):
    count = sum(len(p["slices"]) for r in repositories for p in r["projects"])
    rep = Report(f"Design progress: {count} slice(s)")
    rep.lines.append("Designed and built are read from the lists; answered and seen in play are not worked out yet "
                     "(slices dp-s2 and dp-s4 of the design-progress record), so those columns stay empty rather than guess.")
    for repository in repositories:
        if repository.get("refusal"):
            rep.section(f"{repository['repository']}: its design lists are refused", Bullets([
                repository["refusal"], "None of its projects can be shown until the list is put right"]))
        for project in repository["projects"]:
            firm = [s for s in project["slices"] if s["state"] == FIRM]
            sketches = [s for s in project["slices"] if s["state"] == SKETCH]
            gone = [s for s in project["slices"] if s["state"] in (DROPPED, MERGED)]
            done = sum(1 for s in firm if s["steps"]["built"])
            rep.section(f"{repository['repository']}: {project['id']}, {project['title']}", Bullets([
                f"{len(firm)} firm slice(s), {done} built; {len(sketches)} sketch(es); {len(gone)} dropped or merged",
                *(f"record: {r}" for r in project["records"])]))
            if firm:
                rep.section(f"{project['id']}: firm slices", Table(
                    ["Slice", "What it builds", "Designed", "Answered", "Built", "Seen in play", "Waits on"],
                    [[s["id"], s["name"] + (f" ({s['piecesBuilt']} of {s['piecesLive']} pieces built)" if s["pieces"] else ""),
                      _step(True), "", _step(s["steps"]["built"]), "", _waits(s)] for s in firm]))
            if sketches:
                rep.section(f"{project['id']}: sketches", Bullets([f"{s['id']}: {s['name']}" + (f" (waits on {_waits(s)})"
                                                                                                 if s["waitsOn"] else "")
                                                                   for s in sketches]))
            if gone:
                rep.section(f"{project['id']}: dropped and merged", Bullets([
                    f"{s['id']}: {s['name']}, " + (f"dropped: {s['why']}" if s["state"] == DROPPED else f"merged into {s['into']}")
                    for s in gone]))
    return rep


def to_brief(projects):
    """What a session starting work should hear: firm slices with a go and nothing else in their way, not yet built; and firm
    slices waiting only on the owner's go."""
    ready, asked = [], []
    for project in projects:
        for one in project["slices"]:
            if one["state"] != FIRM or one["steps"]["built"]:
                continue
            if not one["waitsOn"]:
                ready.append(f"{one['id']}: {one['name']} (go {one['go']['date']}: \"{one['go']['words']}\")")
            elif one["waitsOn"] == ["a go"]:
                asked.append(f"{one['id']}: {one['name']}")
    return {"ready": ready, "waitingForGo": asked}


def _parser():
    p = argparse.ArgumentParser(prog="design-progress", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("list", help="every project's slices: designed and built, what each waits on, sketches and dropped ones apart")
    s.add_argument("--root", action="append", default=[], help="a repository (repeatable; default: the current folder)")
    c = sub.add_parser("check", help="the gate's reading: exit 1, with the reason, for a list that is wrong or lost an ID HEAD had")
    c.add_argument("--root", required=True, help="the repository")
    b = sub.add_parser("brief", help="a few lines for a session's start: slices with a go still to build, and slices waiting for a "
                                     "go; nothing when none")
    b.add_argument("--root", action="append", default=[], help="a repository (repeatable; default: the current folder)")
    for parser in (s, c, b):
        parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()

    def write(report, data):
        out.write((envelope_text("design-progress", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")

    if args.report == "check":
        try:
            projects, kind, compared = check(args.root, environ)
        except (DesignError, tree.TreeError, OSError, UnicodeDecodeError) as refused:
            write(Report(f"Refused: {refused}", ["Put the design list right before committing: docs/design-progress.md in "
                                                 "phobos-modkit has the format."]), {"ok": False, "refusal": str(refused)})
            return EXIT_FAILED
        where = "as staged" if kind == tree.STAGED else "in the working tree"
        count = len(ids(projects))
        lines = [] if compared else ["No last commit to compare with, so lost IDs were not looked for."]
        write(Report(f"Design lists: {len(projects)} project(s), {count} slice and piece ID(s) read {where}", lines),
              {"ok": True, "projects": len(projects), "ids": count, "tree": kind, "comparedWithHead": compared})
        return EXIT_OK
    repositories = [_each(root, lambda r: progress(load(r, environ))) for root in args.root or ["."]]
    if args.report == "brief":
        briefs = [{**{k: v for k, v in r.items() if k != "projects"}, **to_brief(r["projects"])} for r in repositories]
        count = sum(len(b["ready"]) + len(b["waitingForGo"]) for b in briefs)
        refused = [b for b in briefs if b.get("refusal")]
        if args.json:
            write(Report(f"Design progress: {count} slice(s) to mention"), {"count": count, "repositories": briefs})
        elif count or refused:
            rep = Report("Design progress: slices with a go, and slices waiting for one")
            for b in briefs:
                if b["ready"]:
                    rep.section(f"{b['repository']}: a go given, not built yet", Bullets(b["ready"]))
                if b["waitingForGo"]:
                    rep.section(f"{b['repository']}: waiting only for the owner's go", Bullets(b["waitingForGo"]))
                if b.get("refusal"):
                    rep.section(f"{b['repository']}: its design lists are refused", Bullets([b["refusal"]]))
            write(rep, None)
        return EXIT_OK
    write(list_report(repositories), {"repositories": repositories})
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"list": {"question": "How far along is each design project, slice by slice, and what does each wait on?"},
                        "check": {"question": "Would the kit read this repository's design lists, and did they lose an ID?"},
                        "brief": {"question": "Which slices have a go to build, and which wait for one, as a session starts?"}}}


if __name__ == "__main__":
    sys.exit(main())
