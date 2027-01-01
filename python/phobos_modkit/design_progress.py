"""design-progress: how far along each design project is, slice by slice, and what each slice waits on (1.283.0).

    design-progress list --root REPO [--root REPO ...]   every project's slices: designed, answered, built, seen in play, waits
    design-progress check --root REPO                    the gate's step: refuses a list that is wrong, lost an ID HEAD had, or
                                                         disagrees with the changelogs (1.284.0)
    design-progress brief --root REPO [--root REPO ...]  a few lines for a session's start: slices with a go to build, and goes asked
    design-progress handoff ID [--root REPO ...]         one slice's ready prompt for a session, or a planning one with no go (1.288.0)
    design-progress plan [--root REPO ...]               ready slices, the waves they can be built in, and their clashes, across
                                                         every repository on the games list with lists (1.289.0)
    design-progress queue-add ID --root REPO [--by NAME] saves a slice's handoff in the queue (1.295.0, design_queue.py)
    design-progress queue-list [--all] [--root REPO ...] the queued handoffs not taken yet (--all: taken ones too)
    design-progress queue-take ID --by NAME [--force]    marks a queued handoff taken, by its id or its slice's ID
    design-progress queue-brief --root DIR [--session-start]  the untaken handoffs, for a session's start; nothing when none
    design-progress queue-write --root FOLDER --name NAME    saves one in somebody's own words, from standard input (1.382.0)
    design-progress queue-page, queue-beside    what D'thorga Companion's Sessions page shows of the queue (handoff_page.py)

A repository lists each design project in its own file, config/designs/<project>.json (the owner's cards dp-where and dp-format,
18 Dec 2026): the project, then its slices in the order they were planned, each with at most one level of pieces. **Only two things
are typed by hand**: whether a slice is firm or a sketch, and where it was built (a mod and a version). The rest is worked out:
"answered" from the cards that name the slice (1.284.0), "seen in play" from the owner's test-list verdicts on the rows its `tests`
name (1.286.0, phobos-rimworld's slice dp-s4, the owner's card dp-seen): every named row passed, with a count until then. A row may
be in another repository's test list (1.310.0, slice dp-s6). The rows and verdicts are read by the test-pass code, never a second
copy (DP9). docs/design-progress.md holds the format.

**IDs are never reused.** A dropped slice stays, with its reason; a merged one names the slice it went into. `check` refuses a list
that loses an ID the last commit had, a second slice with an ID already used, two projects with one ID, and a sketch that is marked
built or names a version. It reads what is staged when the commit guard asks, as the gate's other readers do.

**The gate holds the lists to the changelogs** (1.284.0, phobos-rimworld's slice dp-s2, DP7): every repository with config/designs
gets a "design progress" step. A version a list marks built must name the slice ("slice wi-s2.3"); a slice a changelog names must be
marked built at that version, or be written "toward slice wi-s2"; a mod names slices only in a version's opening paragraph. A built
entry may name another repository (the owner's card dp-other-repository, "Name the repository"): its changelog is read from a
submodule or the games list, and a repository on neither is noted, never refused.

**A handoff** (1.288.0, phobos-rimworld's slice ho-s1, HO1 and HO2) is one slice's prompt for a session, in six parts: what to
build, where it stands, its cards and picks, what to read first, what to claim and what finishing means. It reads what `list` reads,
through the same reader, and the repository's AGENTS.md and shared rules for what to read. With no go it is a planning handoff; a go
with other waits open hands off with those waits in bold first (the owner's card ho-blocked). **A slice built wholly in another
repository is handed to a session there** (1.312.0, slice ho-s7, HO10), with that repository's rules, gate, changelog and release
rule, and the list marked built here in a second commit.

**The git cross-check** (1.291.0, phobos-rimworld's slice ho-s3, HO5) is design_crosscheck's; the handoff carries one slice's
part of it as `crossCheck`.

**What a slice touches** (1.289.0, phobos-rimworld's slice ho-s2, HO3 and HO4): an optional `touches` on a slice or a piece, its
paths, "record: PATH" for a shared system, or {"repository": ..., "path": ...}. The mods it raises follow from the products'
folders. The handoff reads the rules files and claims from it, and `plan` (design_plan.py) the waves and clashes.

It only reads: the repository's list files, its AGENTS.md and shared rules, cards, picks, test list, the owner's test verdicts and
changelogs, another repository's changelog, products and test list where a list names it, and the last
commit's copies of the lists through git.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

from . import games_list
from .gate import tree
from .manifest import OWNER_PRESS, READS, WRITES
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
REPOSITORY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$")
COMMIT = re.compile(r"^[0-9a-fA-F]{7,40}$")  # a built mark naming a commit (1.292.0)
# A slice named in a changelog (1.284.0): "slice wi-s2.3", or "toward slice wi-s2" for work that leaves it unfinished.
NAMED = re.compile(r"(?<![\w-])((?i:toward)\s+)?(?i:slice)\s+([a-z][a-z0-9]*(?:-[a-z0-9]+)*?-s[1-9][0-9]*(?:\.(?:0|[1-9][0-9]*))?)\b")
SLICE_ID = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*-s[1-9][0-9]*(?:\.(?:0|[1-9][0-9]*))?$")
HEADING = re.compile(r"^##\s+\[?(\d+\.\d+\.\d+)\]?")
MAX_TEXT = 2000
NOT_YET = "not worked out yet"
ANSWERED_NO_CARDS = f"{NOT_YET}: the repository's cards could not be read"
# Why a firm slice's "seen in play" is null (1.286.0): it names no test rows, or the test list could not be read.
SEEN_NO_ROWS = f"{NOT_YET}: the slice names no test rows (its `tests`)"
SEEN_ALL_CLOSED = "every test row it names is closed"
SEEN_UNREAD = f"{NOT_YET}: the repository's test list could not be read"
PASSED = "passed"
ACCEPTED = "accepted"        # by proof or as seen often, without the owner's word: counted beside seen in play, never in it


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


def _once(found):
    """Each entry once, in the order written (1.360.1): a list is written by hand, and a record named twice left D'thorga Companion's
    Designs page unable to draw."""
    return [one for n, one in enumerate(found) if one not in found[:n]]


def _list_of_words(item, key, where):
    value = item.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise DesignError(f"{where}: {key!r} must be a list of words")
    return _once([v.strip() for v in value])


def _tests(item, where):
    """The test rows a slice or piece names: "12" in this repository's test list, kept as written, or {"repository": ..., "row":
    "12"} in another's (1.310.0, phobos-rimworld's slice dp-s6, the owner's card sp-seen-on-screen)."""
    value = item.get("tests", [])
    if not isinstance(value, list):
        raise DesignError(f"{where}: 'tests' must be a list of test rows")
    found = []
    for one in value:
        if isinstance(one, str) and one.strip():
            found.append(one.strip())
            continue
        if not isinstance(one, dict) or set(one) != {"repository", "row"}:
            raise DesignError(f"{where}: each 'tests' entry must be a row's number in words, as \"12\", or "
                              "{\"repository\": ..., \"row\": \"12\"} for a row in another repository's test list")
        repository = _words(one, "repository", where, limit=200)
        if not REPOSITORY.match(repository):
            raise DesignError(f"{where}: the repository {repository!r} must be a folder's name, as phobos-companion")
        found.append({"repository": repository, "row": _words(one, "row", where, limit=80)})
    return found


def _in_repository(test):
    """(the other repository a named test row is in, or None for the list's own, the row's number)."""
    return (test["repository"], test["row"]) if isinstance(test, dict) else (None, test)


def test_words(test):
    """A named test row in words: its number, with its repository first when it is in another's list."""
    repository, row = _in_repository(test)
    return f"{repository} {row}" if repository else row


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
        if "commit" in one:
            # 1.292.0, the owner's card ho-s5-built-where ("Let a slice be built by its commit"): a slice whose work changed
            # no product's files (design lists, records) names its commit, with no mod and no version.
            if set(one) - {"commit", "repository"}:
                raise DesignError(f"{where}: a 'built' entry naming a commit has only 'commit' and, if need be, 'repository'")
            commit = _words(one, "commit", where, limit=40)
            if not COMMIT.match(commit):
                raise DesignError(f"{where}: the commit {commit!r} must be 7 to 40 hexadecimal digits, as git names it")
            entry = {"commit": commit.lower()}
            if "repository" in one:
                repository = _words(one, "repository", where, limit=200)
                if not REPOSITORY.match(repository):
                    raise DesignError(f"{where}: the repository {repository!r} must be a folder's name, as phobos-modkit")
                entry["repository"] = repository
            found.append(entry)
            continue
        mod = _words(one, "mod", where, limit=200)
        version = _words(one, "version", where, limit=40)
        if not VERSION.match(version):
            raise DesignError(f"{where}: {mod}'s version {version!r} must be three numbers, as 1.2.3")
        entry = {"mod": mod, "version": version}
        if "repository" in one:
            # 1.284.0, the owner's card dp-other-repository: a slice built in another repository names it.
            repository = _words(one, "repository", where, limit=200)
            if not REPOSITORY.match(repository):
                raise DesignError(f"{where}: the repository {repository!r} must be a folder's name, as phobos-modkit")
            entry["repository"] = repository
        found.append(entry)
    return _once(found)


# ---------------------------------------------------------------- what a slice touches (1.289.0, phobos-rimworld's slice ho-s2, HO3)

RECORD = "record:"
MAX_PATH = 300
_DRIVE = re.compile(r"^[A-Za-z]:")


def _touch_path(value, where):
    """A path a slice touches, tidied: forward slashes, no "./" in front; refused when it leaves its repository or is a pattern."""
    path = value.strip().replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    parts = path.rstrip("/").split("/")
    if (not path or len(path) > MAX_PATH or path.startswith("/") or _DRIVE.match(path) or any(p in ("", ".", "..") for p in parts)
            or any(c in path for c in "*?[")):
        raise DesignError(f"{where}: touches {value!r} must be a file or folder in its repository, as src/Mod/Hold/ (no pattern, "
                          "no .., never a path outside it)")
    return path


def _touch(value, where):
    """One entry of `touches` (HO3): a path in the list's repository; "record: PATH", a shared system named by its record; or
    {"repository": ..., "path": ...} for another repository, whose path may be a record too."""
    repository = None
    if isinstance(value, dict):
        repository = _words(value, "repository", where, limit=200)
        if not REPOSITORY.match(repository):
            raise DesignError(f"{where}: the repository {repository!r} must be a folder's name, as phobos-companion")
        unknown = set(value) - {"repository", "path"}
        if unknown:
            raise DesignError(f"{where}: a touches entry has only repository and path, not {', '.join(sorted(unknown))}")
        value = _words(value, "path", where, limit=MAX_PATH + len(RECORD) + 2)
    if not isinstance(value, str) or not value.strip():
        raise DesignError(f"{where}: each touches entry must be a path, \"record: PATH\", or {{\"repository\": ..., \"path\": ...}}")
    text = value.strip()
    record = text.casefold().startswith(RECORD)
    path = _touch_path(text[len(RECORD):] if record else text, where)
    return {"repository": repository, "path": path, "record": record}


def _touches(item, where):
    value = item.get("touches", [])
    if not isinstance(value, list):
        raise DesignError(f"{where}: 'touches' must be a list of paths")
    found = []
    for one in value:
        touch = _touch(one, where)
        if touch not in found:
            found.append(touch)
    return found


def slice_touches(one, left=False):
    """What a slice touches: its own `touches` and its firm pieces', each once, in order. [] when none names any. With <left>, what
    is left to build: a piece already built is passed over (1.389.0)."""
    found = list(one.get("touches") or [])
    for piece in one.get("pieces", []):
        if piece["state"] == FIRM and not (left and piece["built"]):
            found += [t for t in piece.get("touches") or [] if t not in found]
    return found


def touch_words(touch, home=None):
    """A touch as a list writes it: the path, "record: PATH", and its repository first when it is not <home>."""
    words = f"{RECORD} {touch['path']}" if touch["record"] else touch["path"]
    return f"{touch['repository']} {words}" if touch.get("repository") and touch["repository"] != home else words


def _inside(part, whole):
    """Whether path <whole> is <part> or inside it, case ignored (Windows, where the owner works, ignores it too)."""
    a, b = part.casefold().rstrip("/"), whole.casefold().rstrip("/")
    return a == b or b.startswith(a + "/")


def paths_overlap(a, b):
    """Whether two repository paths overlap: the same, or one inside the other (HO3)."""
    return _inside(a, b) or _inside(b, a)


def touches_overlap(a, b, home_a=None, home_b=None):
    """Whether two touches clash as files do (HO4): in one repository (None meaning their list's, <home_a> and <home_b>), both
    records or both paths, and the same or one inside the other. A record names a shared system, so only the same record clashes
    with it."""
    if (a.get("repository") or home_a) != (b.get("repository") or home_b) or a["record"] != b["record"]:
        return False
    return a["path"].casefold() == b["path"].casefold() if a["record"] else paths_overlap(a["path"], b["path"])


def _areas(product):
    """Where a product's files are, as folder prefixes: its changelog's folder, for one with a folder of its own, and each of its
    `paths` up to its first wildcard."""
    found = []
    if product.folder and "/" in product.changelog:
        found.append(product.changelog.rsplit("/", 1)[0] + "/")
    found += [re.split(r"[*?\[]", pattern, maxsplit=1)[0] for pattern in product.paths]
    return found


def touched_products(products_found, path):
    """The products a path touches (HO3): those that own it (products.owns: their folder or `paths`), and those whose files lie
    inside it when it is a folder. A path no product owns, in a repository with one live product, is that product's: a tool's
    repository is one product. Ended products are left out."""
    from . import products as products_mod
    live = [p for p in products_found if not p.merged_into]
    plain = path.rstrip("/")
    hit = [p for p in live if products_mod.owns(p, plain) or products_mod.owns(p, plain + "/")
           or any(area.casefold().startswith(plain.casefold() + "/") for area in _areas(p))]
    return hit or (live if len(live) == 1 else [])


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
    if not isinstance(piece_id, str) or not re.match(rf"^{re.escape(slice_id)}\.(?:0|[1-9][0-9]*)$", piece_id):
        raise DesignError(f"{where}: piece {number}'s id {piece_id!r} must be the slice's id, a dot and a number ({slice_id}.1)")
    where = f"{where}, {piece_id}"
    if "pieces" in item:
        raise DesignError(f"{where}: a piece never has pieces of its own (one level only)")
    return {"id": piece_id, "name": _words(item, "name", where, limit=300), **_state_fields(item, where, (FIRM, DROPPED, MERGED)),
            # None says nothing of a go, so the slice's own covers it.
            "go": _go(item, where) if "go" in item else None, "after": _list_of_words(item, "after", where),
            "waits": _list_of_words(item, "waits", where),
            "rows": _list_of_words(item, "rows", where), "tests": _tests(item, where),
            "built": _built(item, where), "touches": _touches(item, where)}


def _slice(item, project_id, where):
    if not isinstance(item, dict):
        raise DesignError(f"{where}: each slice must be an object")
    slice_id = item.get("id")
    if not isinstance(slice_id, str) or not slice_pattern(project_id).match(slice_id):
        raise DesignError(f"{where}: slice id {slice_id!r} must be the project's id, then -s and a number ({project_id}-s1)")
    where = f"{where}, {slice_id}"
    one = {"id": slice_id, "name": _words(item, "name", where, limit=300), **_state_fields(item, where, STATES),
           "go": _go(item, where), "after": _list_of_words(item, "after", where), "waits": _list_of_words(item, "waits", where),
           "rows": _list_of_words(item, "rows", where), "tests": _tests(item, where),
           "built": _built(item, where), "touches": _touches(item, where)}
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


class Unheld(DesignError):
    """The lists and the changelogs disagree (1.284.0): every problem, each in words."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__(f"{len(self.problems)} disagreement(s) between the design lists and the changelogs: {self.problems[0]}")


def check(root, environ=None):
    """The gate's reading: (projects, the tree read, whether HEAD was compared, what holding them to the changelogs noted). Raises
    DesignError for a list that is wrong or lost an ID the last commit held, and Unheld when the lists and changelogs disagree."""
    files = tree.at(root, environ)
    projects = read(files)
    before = at_head(root)
    if before is not None:
        now = ids(projects)
        lost = sorted(i for i in before if i not in now)
        if lost:
            raise DesignError(f"{', '.join(lost)} {'was' if len(lost) == 1 else 'were'} in the last commit's lists and "
                              "are gone; an ID is never removed: mark the slice dropped, with why, or merged, with into")
    wants = []
    problems, notes = hold(root, projects, files, environ, wants)
    if problems:
        from . import claims_run
        for what, why in dict.fromkeys(wants):                      # the run around this gate waits for that work by itself (1.372.0)
            claims_run.needs(what, why, environ)
        raise Unheld(problems)
    return projects, files.kind, before is not None, notes + unsliced_cards(root, projects, environ) + unknown_tests(root, projects,
                                                                                                                  environ)


def unknown_tests(root, projects, environ=None):
    """Notes, never refusals (1.286.0): a test row a slice or piece names that its test list does not hold, so it can never pass;
    and, since 1.310.0, another repository's list that could not be read. Nothing when no slice names a row, or when the
    repository's own test list cannot be read (the list's report says why)."""
    named = [(o["id"], *_in_repository(t)) for p in projects for s in p["slices"] for o in (s, *s["pieces"]) for t in o["tests"]]
    if not named:
        return []
    others = other_test_rows(root, projects, environ)
    lists = {None: test_rows(root, environ), **others}
    notes = [f"{who} names test row {row!r}, which {repository + chr(39) + 's' if repository else 'the'} test list does not hold, so "
             "it can never be seen in play"
             for who, repository, row in named if lists[repository][0] is not None and row not in lists[repository][0]]
    for repository in sorted(others):
        if others[repository][0] is None:
            slices = ", ".join(dict.fromkeys(who for who, where, _ in named if where == repository))
            notes.append(f"{slices}: test rows in {repository}, not counted: {others[repository][1]}")
    return notes


# ---------------------------------------------------------------- the lists against the changelogs (1.284.0, slice dp-s2)

def _version_key(version):
    return tuple(int(part) for part in version.split("."))


def changelog_versions(text):
    """{version: {"opening": its opening paragraph, "items": each item}} of a changelog's numbered versions, each as one line of
    words. The opening is everything before the version's first section or item; Unreleased has no version a list could name."""
    found, state = {}, {"version": None, "opening": [], "items": [], "body": False}

    def finish():
        if state["version"] is not None and state["version"] not in found:
            found[state["version"]] = {"opening": " ".join(state["opening"]), "items": [" ".join(i) for i in state["items"]]}

    for line in text.lstrip("\ufeff").splitlines():
        stripped = line.strip()
        if line.startswith("## "):
            finish()
            match = HEADING.match(stripped)
            state.update(version=match.group(1) if match else None, opening=[], items=[], body=False)
        elif line.startswith("### "):
            state["body"] = True
        elif line.startswith(("- ", "* ")):
            state["body"] = True
            state["items"].append([stripped[2:]])
        elif not stripped:
            continue
        elif not state["body"]:
            state["opening"].append(stripped)
        elif state["items"] and line.startswith((" ", "\t")):
            state["items"][-1].append(stripped)
        else:
            state["items"].append([stripped])
    finish()
    return found


def _submodule_folders(root):
    try:
        text = (Path(root) / ".gitmodules").read_text(encoding="utf-8")
    except OSError:
        return []
    return [Path(root) / m.group(1).strip() for m in re.finditer(r"^\s*path\s*=\s*(.+?)\s*$", text, re.M)]


def find_repository(root, name, environ=None):
    """Where another repository a list names is on this PC (1.284.0, the owner's card dp-other-repository): a submodule of this
    one first, as it is pinned, then the owner's games list. None when it is in neither."""
    for folder in _submodule_folders(root):
        if folder.name == name and folder.is_dir() and any(folder.iterdir()):
            return folder.resolve()
    return _listed_repository(name, environ)


def _listed_repository(name, environ=None):
    """A repository's own checkout, as the owner's games list names it, or None."""
    try:
        listed = games_list.entries(games_list.games_file(environ=environ))
    except games_list.GamesListError:
        listed = []
    for entry in listed:
        if entry.folder.name == name and entry.folder.is_dir():
            return entry.folder.resolve()
    return None


def _owner(slice_id, project_ids):
    """The project a slice ID named in a changelog belongs to, of these; None for another repository's or a word that only looks
    like one."""
    base = slice_id.split(".")[0]
    return next((p for p in project_ids if slice_pattern(p).match(base)), None)


def _commit_mark_problems(folder, known, commit):
    """What is wrong with a built mark naming a commit (1.292.0, the owner's card ho-s5-built-where): the commit must be in the
    repository's history, and must have changed no product's files, since work that did names that product's version instead."""
    from . import changes
    from . import products
    try:
        changes.git(folder, "rev-parse", "--verify", "--quiet", f"{commit}^{{commit}}")
        shown = changes.commit_paths(folder, commit)
    except changes.ChangesError:
        return [f"marked built by commit {commit}, which {Path(folder).name}'s git history does not hold"]
    paths = [c["path"] for c in shown["paths"]] + [c["oldPath"] for c in shown["paths"] if c.get("oldPath")]
    if not paths:
        return [f"marked built by commit {commit}, which changed no files (a merge commit is never a slice's build)"]
    owned = sorted({f"{path} ({p.name})" for path in paths for p in known if products.owns(p, path)})
    if owned:
        return [f"marked built by commit {commit}, which changed a product's files: mark it by that product's version, whose "
                f"changelog names the slice ({', '.join(owned[:4])}{', ...' if len(owned) > 4 else ''})"]
    return []


def _committed_versions(folder, changelog):
    """What another repository's changelog says as committed, here or on its main as last fetched, never its unfinished words (1.372.0: a
    session's half-done entry stopped every gate of the repository beside it). None where git holds no such file."""
    found = None
    for ref in ("HEAD", "@{upstream}"):
        try:
            text = subprocess.run(["git", "-C", str(folder), "show", f"{ref}:{changelog}"], capture_output=True, stdin=subprocess.DEVNULL,
                                  timeout=60)
        except (OSError, subprocess.SubprocessError):
            return found
        if text.returncode == 0:
            found = {**changelog_versions(text.stdout.decode("utf-8", "replace")), **(found or {})}
    return found


def hold(root, projects, files, environ=None, wants=None):
    """(problems, notes) of holding a repository's lists to the changelogs (DP7). Each version a list marks built must name the
    slice or piece; each slice ID a changelog names must be marked built at that version, unless it says "toward slice ID"; and a
    mod names slices only in a version's opening paragraph, since its items are players' news. A mod's changelog is read from the
    project's `since` version where it names the mod, in full otherwise, and a version a list marks built that is older than
    that `since` is taken on the list's word, with a note (1.287.0, phobos-rimworld's slice dp-s5: a converted record's builds came
    before the list). Another repository's is read when a built entry or `since`
    names it and it is on this PC, as it is committed; when it is not, that is a note, never a problem, and so is a slice it names that
    this list does not mark built: another repository's commit never stops this one's gate. `wants` takes (work, why) for each problem
    that somebody's landing puts right, in the words of a claim."""
    from . import products
    root = Path(root).resolve()
    problems, notes = [], []
    wants = [] if wants is None else wants
    own = products.load_or_none(root)
    others, texts = {}, {}

    def repository(name):
        if not name or name == root.name:
            return root, own
        if name not in others:
            folder = find_repository(root, name, environ)
            others[name] = (folder, products.load_or_none(folder) if folder else [])
        return others[name]

    def versions_of(folder, product):
        key = (str(folder), product.changelog)
        if key not in texts:
            if folder == root and files.kind == tree.STAGED:
                text = files.read_text(product.changelog) if files.is_file(product.changelog) else None
            else:
                committed = _committed_versions(folder, product.changelog) if folder != root else None
                if committed is not None:
                    texts[key] = committed
                    return committed
                path = Path(folder) / product.changelog
                text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else None
            texts[key] = None if text is None else changelog_versions(text)
        return texts[key]

    def readable(version, product):
        return version["opening"] if product.kind == "mod" else " ".join([version["opening"], *version["items"]])

    project_ids = sorted((p["id"] for p in projects), key=len, reverse=True)
    all_ids = ids(projects)
    since, referenced, built_at = {}, {}, set()
    trusted = {}  # (1.287.0) per project file: how many built marks are older than its since, so taken on the list's word
    for project in projects:
        pid, file = project["id"], project["file"]
        entries = [e for s in project["slices"] for e in [s, *s["pieces"]]]
        named = sorted({b["repository"] for e in entries for b in e["built"] if b.get("repository")} - {root.name})
        since[pid], referenced[pid] = {}, set()
        for mod, version in project["since"].items():
            hit, missing = None, []
            for name in [None, *named]:
                folder, known = repository(name)
                if folder is None:
                    missing.append(name)
                    continue
                found = products.find(known, mod)
                if len(found) == 1:
                    hit = (folder, found[0])
                    break
            if hit:
                since[pid][(str(hit[0]), hit[1].id)] = version
                referenced[pid].add((hit[0], hit[1]))
            elif missing:
                notes.append(f"{file}: since names {mod}, perhaps in {', '.join(missing)}, which is not on this PC (a submodule or "
                             "the games list)")
            else:
                problems.append(f"{file}: since names {mod}, which no product here" + (f" or in {', '.join(named)}" if named else "")
                                + " is known by (config/products.json)")
        for each in entries:
            for b in each["built"]:
                where = f"{file}, {each['id']}"
                folder, known = repository(b.get("repository"))
                if "commit" in b:
                    if folder is None:
                        notes.append(f"{where}: built in {b['repository']} commit {b['commit']}, which is not on this PC (a "
                                     "submodule or the games list), so not held to it")
                    else:
                        problems.extend(f"{where}: {p}" for p in _commit_mark_problems(folder, known, b["commit"]))
                    continue
                if folder is None:
                    notes.append(f"{where}: built in {b['repository']} {b['version']}, which is not on this PC (a submodule or the "
                                 "games list), so not held to its changelog")
                    continue
                found = products.find(known, b["mod"])
                if len(found) != 1:
                    problems.append(f"{where}: names {b['mod']}, which {'no product' if not found else 'more than one product'} of "
                                    f"{folder.name} is known by (config/products.json)")
                    continue
                product = found[0]
                if folder != root:
                    referenced[pid].add((folder, product))
                versions = versions_of(folder, product)
                label = f"{product.name} {b['version']}"
                if versions is None:
                    problems.append(f"{where}: {product.name}'s changelog {product.changelog} is not in {folder.name}")
                    continue
                if b["version"] not in versions:
                    problems.append(f"{where}: marked built in {label}, which its changelog has no version for")
                    wants.append((label, f"{each['id']} is marked built in it"))
                    continue
                built_at.add((each["id"], str(folder), product.id, b["version"]))
                built_at.add((each["id"].split(".")[0], str(folder), product.id, b["version"]))
                start = since[pid].get((str(folder), product.id))
                if start and _version_key(b["version"]) < _version_key(start):
                    # Written before the list was: its prose is not read (DP11), so the mark is the list's word.
                    trusted[file] = trusted.get(file, 0) + 1
                    continue
                if each["id"] not in {m.group(2) for m in NAMED.finditer(readable(versions[b["version"]], product))}:
                    place = "opening paragraph" if product.kind == "mod" else "entries"
                    problems.append(f"{where}: marked built in {label}, whose changelog does not name it: write \"slice {each['id']}\" "
                                    f"in that version's {place}")
                    wants.append((label, f"its changelog does not name slice {each['id']}"))
    sources = [(root, p) for p in own if not p.merged_into]
    sources += sorted({(f, p) for refs in referenced.values() for f, p in refs if f != root}, key=lambda fp: (str(fp[0]), fp[1].id))
    for folder, product in sources:
        versions = versions_of(folder, product) or {}
        for version, words in versions.items():
            label = f"{product.name} {version}"
            for part, text in [("opening", words["opening"]), *(("item", t) for t in words["items"])]:
                for match in NAMED.finditer(text):
                    toward, slice_id = bool(match.group(1)), match.group(2)
                    pid = _owner(slice_id, project_ids)
                    if pid is None or (folder != root and (folder, product) not in referenced[pid]):
                        continue
                    start = since[pid].get((str(folder), product.id))
                    if start and _version_key(version) < _version_key(start):
                        continue
                    if slice_id not in all_ids:
                        problems.append(f"{label} names slice {slice_id}, which no list holds")
                    elif part == "item" and product.kind == "mod":
                        problems.append(f"{label} names slice {slice_id} in an item: a mod's items are players' news, so name it "
                                        "in the version's opening paragraph")
                    elif not toward and folder != root and (slice_id, str(folder), product.id, version) not in built_at:
                        notes.append(f"{label}, in {folder.name}, names slice {slice_id}, which its list here does not show as built yet")
                    elif not toward and (slice_id, str(folder), product.id, version) not in built_at:
                        wants.append((f"{root.name} {next(p['file'] for p in projects if p['id'] == pid)}", f"{label} names slice {slice_id}"))
                        problems.append(f"{label} names slice {slice_id}, which its list does not show as built there: add "
                                        f"{{\"mod\": \"{product.name}\", \"version\": \"{version}\"}} to its built, or write "
                                        f"\"toward slice {slice_id}\"")
    for file, count in sorted(trusted.items()):
        notes.append(f"{file}: {count} built mark{'s' if count != 1 else ''} older than its since, taken on the list's word "
                     "(those changelogs were written before the list)")
    return list(dict.fromkeys(problems)), list(dict.fromkeys(notes))


# ---------------------------------------------------------------- slices on cards and picks (1.284.0, DP6)

def parse_slices(value):
    """A card's or a pick's `slices`, tidied: [] when it has none, None when it is not a list of slice IDs."""
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) and SLICE_ID.match(v) for v in value):
        return None
    return list(dict.fromkeys(value))


def known_ids(root, environ=None):
    """Every slice and piece ID a repository's lists hold, as the tree a check reads them; None when the lists themselves are
    refused (their own step says why)."""
    try:
        if (environ if environ is not None else os.environ).get(tree.ENV) == tree.STAGED:
            return set(ids(read(tree.at(root, environ))))
        return set(ids(load(root, environ)))
    except (DesignError, tree.TreeError, OSError, UnicodeDecodeError):
        return None


def unknown_slices(root, named, environ=None):
    """For the decisions and picks checks: a line for each (card, slice ID) whose slice no list of the repository holds."""
    if not named:
        return []
    held = known_ids(root, environ)
    if held is None:
        return []
    return [f"{card}'s slice {slice_id} is in no design list ({FOLDER}): name a slice a list holds, or add the slice first"
            for card, slice_id in named if slice_id not in held]


def unsliced_cards(root, projects, environ=None):
    """Notes, never refusals (DP6): cards asked from a listed project's record that name no slice."""
    from . import decisions
    records = {r for p in projects for r in p["records"]}
    try:
        text, _ = tree.one_text(root, decisions.CONFIG.as_posix(), environ)
        cards = decisions.parse_config(text) if text is not None else []
    except (decisions.DecisionError, tree.TreeError, OSError, UnicodeDecodeError):
        return []
    found = [c["id"] for c in cards if c["from"] in records and not c["slices"]]
    return [f"cards from a listed project's record that name no slice: {', '.join(found)}"] if found else []


def cards_and_picks(root, environ=None):
    """(the repository's cards with any answer, its picks with any answer), each None when its file is refused."""
    from . import decisions, picks
    try:
        cards = decisions.listed(root, environ)
    except decisions.DecisionError:
        cards = None
    try:
        found = picks.listed(root, environ)[1]
    except picks.PickError:
        found = None
    return cards, found


def _accepted_or(row, mark):
    """A row's status, or ACCEPTED for one its test list says is accepted without the owner's word: never a pass (1.334.0)."""
    return ACCEPTED if row.status in ("open", "seen") and row.cells and mark.search(row.cells[-1]) else row.status


def test_rows(root, environ=None, verdicts_file=None):
    """(each test-list row's standing by its ID, None) or (None, the reason it could not be read), for "seen in play" (1.286.0,
    phobos-rimworld's slice dp-s4). Read by the test-pass code, never a second copy (DP9): the list `config/test-evidence.json`
    names, each row's own last cell (passed, partial, failed, seen or open), and the owner's latest verdict from D'thorga
    Companion's file for the repository, which stands over the cell, as in test-pass, until `apply` writes it in. <verdicts_file>
    names that file, for another repository's rows."""
    from . import testpass, testpass_cli
    try:
        config = testpass.load_config(root)
        rows = testpass.parse_rows((Path(root) / config["doc"]).read_text(encoding="utf-8"))
        verdicts, _ = testpass.read_verdicts([verdicts_file or testpass_cli.verdicts_path(root, None, environ)])
    except (testpass.TestPassError, OSError, UnicodeDecodeError) as refused:
        return None, f"{SEEN_UNREAD}: {refused}"
    standing = {row.id: _accepted_or(row, testpass.ACCEPTED_MARK) for row in rows}
    standing.update({row: v.verdict for row, v in verdicts.items() if row in standing})
    return standing, None


def other_test_rows(root, projects, environ=None):
    """{repository: (standing, reason)} as test_rows gives it, for each other repository whose test rows the lists name (1.310.0,
    phobos-rimworld's slice dp-s6). It is found as a built entry's repository is (find_repository); one not on this PC has no
    standing, and says so. Its verdicts are always the file named after it: a path the person set for the verdicts names one
    repository's file, whose row numbers mean nothing in another's list."""
    from . import testpass_cli
    names = {_in_repository(t)[0] for p in projects for s in p["slices"] for o in (s, *s["pieces"]) for t in o["tests"]}
    found = {}
    for name in sorted(names - {None}):
        if name == Path(root).resolve().name:
            found[name] = test_rows(root, environ)
            continue
        folder = find_repository(root, name, environ)
        found[name] = ((None, f"{NOT_YET}: {name} is not on this PC (a submodule or the games list)") if folder is None
                       else test_rows(folder, environ, testpass_cli.companion_verdicts(name, environ)))
    return found


def read_progress(root, environ=None):
    """A repository's projects as `progress` gives them, with everything it reads: its lists, cards, picks and test rows, and the
    other test lists its slices name (1.310.0). Every report reads through this."""
    projects = load(root, environ)
    return progress(projects, *cards_and_picks(root, environ), *test_rows(root, environ), other_test_rows(root, projects, environ))


def named_tests(one):
    """The test rows a slice names, its own then its firm pieces', each once, in order."""
    found = list(one["tests"])
    for piece in one["pieces"]:
        if piece["state"] == FIRM:
            found += [t for t in piece["tests"] if t not in found]
    return [t for n, t in enumerate(found) if t not in found[:n]]


def seen_step(one, standing, unread=None, others=None):
    """(seenInPlay, the count, the reason when null) for a slice (the owner's card dp-seen): true when every test row it names has a
    passed verdict, false while any has not, null for a slice that is not firm, names no rows, or none of whose rows' test lists
    was read. A row its list closed (1.334.0) is not counted. The count gives how many of the named rows passed, partly passed and failed, how many
    are accepted without the owner's word (`accepted`, 1.334.0: never a pass), which their test list does not hold
    (`missing`), and which could not be looked up (`unread`, 1.310.0: another repository's, not on this PC). <others> is
    other_test_rows' answer."""
    if one["state"] != FIRM:
        return None, None, None
    named = named_tests(one)
    if not named:
        return None, None, SEEN_NO_ROWS
    lists = {None: (standing, unread or SEEN_UNREAD), **(others or {})}
    got, missing, unlooked, reasons, closed = [], [], [], [], 0
    for test in named:
        repository, row = _in_repository(test)
        rows, why = lists.get(repository, (None, f"{NOT_YET}: {repository}'s test list was not read"))
        if rows is None:
            unlooked.append(test_words(test))
            reasons.append(why)
        elif rows.get(row) == "closed":
            closed += 1
        elif row in rows:
            got.append(rows[row])
        else:
            missing.append(test_words(test))
    if len(unlooked) == len(named):
        return None, None, "; ".join(dict.fromkeys(reasons))
    if closed == len(named):
        return None, None, SEEN_ALL_CLOSED
    count = {"named": len(named) - closed, "passed": got.count(PASSED), "partial": got.count("partial"), "failed": got.count("failed"),
             "accepted": got.count(ACCEPTED), "missing": missing, "unread": unlooked}
    return count["passed"] == count["named"], count, None


def built_step(one):
    """Whether a slice is built: its own versions named, or, with pieces, every piece not dropped or merged has its versions."""
    if one["state"] != FIRM:
        return False
    live = [p for p in one["pieces"] if p["state"] == FIRM]
    return all(p["built"] for p in live) if live else bool(one["built"])


def piece_waits(one, built):
    """What each piece left to build waits on by itself (1.389.0), {piece ID: [words]}: its own `waits`, a go it says it has not, and
    each slice or piece it comes after that is not in <built>. A piece after another of its own slice waits only while that one
    does, since one session builds them in order."""
    left = {p["id"]: p for p in one["pieces"] if p["state"] == FIRM and not p["built"]}
    found = {}
    for piece_id, piece in left.items():
        found[piece_id] = ["a go"] if piece["go"] == WAITS else []
        found[piece_id] += [f"slice {a}" for a in piece["after"] if a not in built and a not in left] + piece["waits"]
    changed = True
    while changed:
        changed = False
        for piece_id, piece in left.items():
            for after in piece["after"]:
                words = f"piece {after}"
                if found.get(after) and words not in found[piece_id]:
                    found[piece_id].append(words)
                    changed = True
    return found


def built_ids(projects):
    """Every slice and piece that is built, by ID."""
    return {s["id"] for p in projects for s in p["slices"] if built_step(s)} | {
        piece["id"] for p in projects for s in p["slices"] for piece in s["pieces"] if piece["built"]}


def _naming(items, one):
    """The cards or picks whose `slices` name this slice or one of its pieces."""
    wanted = {one["id"], *(p["id"] for p in one["pieces"])}
    return [item for item in items or [] if wanted & set(item.get("slices") or [])]


def progress(projects, cards=None, picks=None, standing=None, unread=None, others=None):
    """Each project with each slice's four steps and what it waits on. "Answered" (1.284.0) is worked out from the cards: no card
    in the repository's config/decisions.json names the slice or a piece of it. With cards None (not read, or refused) it stays
    None, with the reason under notYet. "Seen in play" (1.286.0) is worked out from <standing>, each test row's standing as
    test_rows gives it, with the count under `seen`; with standing None it stays None, with <unread> or a reason under notYet.
    <others> holds the same for each other repository whose rows a slice names (1.310.0, other_test_rows)."""
    built = built_ids(projects)
    out = []
    for project in projects:
        rows = []
        for one in project["slices"]:
            waits = []
            if one["state"] == FIRM and not built_step(one):
                if one["go"] == WAITS:
                    waits.append(_wait(GO, owner=True))
                waits += [_wait(SLICE, a) for a in one["after"] if a not in built]
            blocking = _naming(cards, one)
            if one["state"] in (FIRM, SKETCH):
                waits += [_wait(WORDS, words=w) for w in one["waits"]]
                waits += [_wait(CARD, c["id"], done=bool(c.get("answer")), owner=not c.get("answer")) for c in blocking]
                waits += [_wait(PICK, p["id"], done=bool(p.get("answer")), owner=not p.get("answer")) for p in _naming(picks, one)]
            # A slice is judged on what is left of it (1.389.0): it waits when every piece not built does.
            of_pieces = piece_waits(one, built) if one["state"] == FIRM else {}
            if of_pieces and all(of_pieces.values()):
                waits += [_wait(PIECE, piece_id, owner="a go" in words and one["go"] != WAITS,
                                words=f"piece {piece_id}: {'; '.join(words)}") for piece_id, words in of_pieces.items()]
            pieces_built = sum(1 for p in one["pieces"] if p["state"] == FIRM and p["built"])
            pieces_live = sum(1 for p in one["pieces"] if p["state"] == FIRM)
            answered = None if cards is None or one["state"] != FIRM else not blocking
            seen, count, why_not = seen_step(one, standing, unread, others)
            not_yet = {**({"seenInPlay": why_not} if why_not else {}),
                       **({"answered": ANSWERED_NO_CARDS} if cards is None else {})}
            rows.append({**one, "pieces": [{**p, "waitsOn": of_pieces.get(p["id"], [])} for p in one["pieces"]], "steps": {"designed": one["state"] == FIRM, "answered": answered, "built": built_step(one),
                                          "seenInPlay": seen},
                         "seen": count, "notYet": not_yet, "cards": [c["id"] for c in blocking],
                         "piecesBuilt": pieces_built, "piecesLive": pieces_live,
                         "waitsOn": [w["words"] for w in waits], "waitsFor": waits,
                         "needsYou": one["state"] == FIRM and not built_step(one) and any(w["owner"] for w in waits)})
        out.append({**project, "slices": rows})
    return out


# What a slice waits on, for a page to link (1.285.0, phobos-rimworld's slice dp-s3, DP10): its kind, the ID it names, whether
# that card is answered or that pick picked, whether it waits on the owner (a go, an unanswered card, an unpicked pick), and the
# words `waitsOn` has always given. Another slice and a list's own words wait on no one in particular. A piece (1.389.0) is one of
# the slice's own, told only when every piece left to build waits.
GO, SLICE, CARD, PICK, WORDS, PIECE = "go", "slice", "card", "pick", "words", "piece"
_DONE_WORDS = {CARD: " (answered, to act on)", PICK: " (picked, to apply)"}


def _wait(kind, item_id=None, done=False, owner=False, words=None):
    if words is None:
        words = "a go" if kind == GO else f"{kind} {item_id}" + (_DONE_WORDS.get(kind, "") if done else "")
    return {"kind": kind, "id": item_id, "done": done, "owner": owner, "words": words}


def last_changed(root, projects):
    """Each project with `lastChanged`, the date (YYYY-MM-DD) of the last commit that changed its list file, for a page to put the
    most recently worked on first (1.285.0, DP10); None outside git, or for a list never committed."""
    out = []
    for project in projects:
        found = _git(root, "log", "-1", "--format=%cs", "--", project["file"]) if project.get("file") else None
        date = found.decode("utf-8", "replace").strip() if found else ""
        out.append({**project, "lastChanged": date if DATE.match(date) else None})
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


def _seen(one):
    """"yes" when every named row passed, "2 of 3 passed" until then, empty when it is not worked out."""
    count = one.get("seen")
    if one["steps"]["seenInPlay"] or not count:
        return _step(one["steps"]["seenInPlay"])
    return f"{count['passed']} of {count['named']} passed" + (f", {count['accepted']} accepted" if count.get("accepted") else "") + (f" ({len(count['unread'])} not looked up)" if count["unread"] else "")


def _waits(one):
    return "; ".join(one["waitsOn"])


def list_report(repositories):
    count = sum(len(p["slices"]) for r in repositories for p in r["projects"])
    rep = Report(f"Design progress: {count} slice(s)")
    rep.lines.append("Designed and built are read from the lists, answered from the cards that name each slice, and seen in play "
                     "from the owner's verdicts on the test rows each slice names: \"yes\" once every one passed, a count until then, "
                     "empty for a slice that names none.")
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
                      _step(True), _step(s["steps"]["answered"]), _step(s["steps"]["built"]), _seen(s), _waits(s)] for s in firm]))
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


# ---------------------------------------------------------------- the handoff (1.288.0, phobos-rimworld's slice ho-s1, HO1 and HO2)

# What a handoff does for a slice (HO2, the owner's card ho-blocked): build it; warn and hand off, a go given but other waits open;
# plan it, with no go (a sketch has none); or nothing, as it is built.
BUILD, WARN, PLAN, BUILT = "build", "warn", "plan", "built"
# The rows of the shared rules' "Before some kinds of work" table every slice's work needs: it is a behaviour, it gets a changelog
# entry, and players read about it (HO1, part 4). By file, so a reworded row is still found.
SHARED_NEEDED = ("designs.md", "changelogs.md", "words.md")
SHARED_RULES = "rules/every-session.md"
_RULES_LINK = re.compile(r"\[`?([^\]`]*AGENTS\.md)`?\]\(([^)\s]*AGENTS\.md)\)")
_LABEL = re.compile(r"^\*\*(.+?)\*\*")
_TABLE_ROW = re.compile(r"^\|\s*(.+?)\s*\|\s*\[[^\]]*\]\(([^)\s]+\.md)\)\s*\|\s*$")
_GATE = re.compile(r"gate is `([^`]+)`")
_TAG_EACH = re.compile(r"\bTag each (?:version|release)\b.*?(?=\*\*|\.\s|\.?$)")
_RELEASE_DOCUMENT = re.compile(r"[\w./-]*\breleas(?:e|es|ing)\.md\b")
NO_TOUCHES = ("The slice names no `touches` (what it changes), so these are every rules file the root AGENTS.md names; read the "
              "one for each folder the work goes into")
NO_TOUCHES_MODS = ("The slice names no `touches`, so which mods it raises is not known: these are the mods the project has raised "
                   "before or reads in `since`, each with its newest changelog version")
TOUCHES_MODS = "The mods its `touches` fall in, each with its newest changelog version"


def _bullets(text):
    """A Markdown file's bullet items, each joined into one line, with what follows each on indented lines."""
    found, open_ = [], False
    for line in text.splitlines():
        if line.startswith("- "):
            found.append(line[2:].strip())
            open_ = True
        elif open_ and line.startswith("  ") and line.strip():
            found[-1] += " " + line.strip()
        else:
            open_ = False
    return found


def rules_files(root, records=()):
    """The rules kept beside their work, from the root AGENTS.md's bullets that link a folder's AGENTS.md (HO1, part 4): each with
    its path, its label, what the bullet says, and whether a record is in its folder. [] without a root AGENTS.md. A slice's
    `touches` pick out the ones it needs (rules_for)."""
    try:
        text = (Path(root) / "AGENTS.md").read_text(encoding="utf-8")
    except OSError:
        return []
    found, seen = [], set()
    for item in _bullets(text):
        link = _RULES_LINK.search(item)
        if not link or link.group(2) in seen or "/" not in link.group(2).strip("./"):
            continue
        path = link.group(2).lstrip("./")
        seen.add(link.group(2))
        label = _LABEL.match(item)
        folder = path.rsplit("/", 1)[0] + "/"
        found.append({"path": path, "label": label.group(1).rstrip(":") if label else path,
                      "covers": _text(item[link.end():].lstrip(". "), 400),
                      "holdsRecord": any(r.replace("\\", "/").startswith(folder) for r in records)})
    return found


def built_elsewhere(touches, home):
    """The one other repository every one of these touches lies in (HO10), or None: some lie at home, in two others, or there are
    none."""
    names = {t.get("repository") or home for t in touches}
    return names.pop() if len(names) == 1 and home not in names else None


def release_rule(folder):
    """How a repository's AGENTS.md says a version is released (HO10): {"words": its sentence beginning "Tag each", "document": the
    release document the same bullet names, or None}. None when it has no such sentence."""
    try:
        text = (Path(folder) / "AGENTS.md").read_text(encoding="utf-8")
    except OSError:
        return None
    for item in _bullets(text):
        told = _TAG_EACH.search(item)
        if told:
            document = _RELEASE_DOCUMENT.search(item)
            return {"words": told.group(0).strip(), "document": document.group(0) if document else None}
    return None


def _elsewhere(root, name, touches, environ=None):
    """What a handoff says of the other repository a slice is built wholly in (HO10): its gate, the changelogs its touches raise
    and its release rule, read from its own checkout on the games list, where the session works and the newest versions are, else
    from where find_repository finds it (a submodule, at its pin). `pin` is the submodule here that a new version moves.
    (the data, its folder or None when it is not on this PC, the products raised as a claim names them)."""
    from . import products
    root = Path(root).resolve()
    folder = _listed_repository(name, environ) or find_repository(root, name, environ)
    if folder is None:
        return {"repository": name, "onThisPc": False, "gate": None, "changelogs": [], "release": None, "pin": None}, None, []
    live = products.load_or_none(folder) or []
    raised = [p for t in touches if not t["record"] for p in touched_products(live, t["path"])]
    # A program beside its plugins owns no paths of its own: what no product owns is the one whose changelog is the repository's.
    raised = raised or [p for p in live if p.changelog == "CHANGELOG.md" and not p.merged_into]
    raised = list({p.id: p for p in raised}.values())
    changelogs = list(dict.fromkeys(p.changelog for p in raised))
    pin = next((f.relative_to(root).as_posix() for f in (s.resolve() for s in _submodule_folders(root))
                if f.name == name and f.is_relative_to(root)), None)
    return {"repository": name, "onThisPc": True, "gate": gate_of(folder), "changelogs": changelogs or ["CHANGELOG.md"],
            "release": release_rule(folder), "pin": pin}, folder, [
                {"id": p.id, "mod": p.name, "repository": name, "latest": _latest(folder, p)} for p in raised]


def rules_for(found, touches):
    """The rules files of <found> (rules_files) that a slice's own-repository path touches fall in, or that hold its record (HO1,
    part 4, with HO3): a rules file covers its folder, so a touch inside it, or a folder holding it, needs it."""
    paths = [t["path"] for t in touches if not t["record"] and not t.get("repository")]
    return [r for r in found if r["holdsRecord"] or any(paths_overlap(r["path"].rsplit("/", 1)[0] + "/", p) for p in paths)]


def touched_mods(root, touches, environ=None, folders=None):
    """(the mods a slice's path touches fall in, each once with its newest changelog version; the repositories named that are not
    on this PC) (HO3). Another repository is found in <folders> ({name: folder}) first, then as find_repository finds it."""
    from . import products
    root = Path(root).resolve()
    found, seen, cache, missing = [], set(), {}, []
    for touch in touches:
        if touch["record"]:
            continue
        name = touch.get("repository")
        folder = root if not name or name == root.name else (folders or {}).get(name) or find_repository(root, name, environ)
        if folder is None:
            if name not in missing:
                missing.append(name)
            continue
        folder = Path(folder).resolve()
        if str(folder) not in cache:
            cache[str(folder)] = products.load_or_none(folder) or []
        for product in touched_products(cache[str(folder)], touch["path"]):
            if (str(folder), product.id) in seen:
                continue
            seen.add((str(folder), product.id))
            found.append({"id": product.id, "mod": product.name, "repository": folder.name if folder != root else None,
                          "latest": _latest(folder, product)})
    return found, missing


def shared_rules(root):
    """(the shared rules file's path in the repository, the rows of its "Before" table a slice's work needs): the repository's own
    rules/ (the kit), else a submodule's (a pinned kit). (None, []) when neither holds it."""
    for folder in [Path(root), *_submodule_folders(root)]:
        path = folder / SHARED_RULES
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        base = path.parent.relative_to(Path(root)).as_posix()
        rows = []
        for line in text.splitlines():
            row = _TABLE_ROW.match(line.strip())
            if row and row.group(2) in SHARED_NEEDED:
                rows.append({"path": f"{base}/{row.group(2)}".lstrip("./"), "before": _text(row.group(1), 400)})
        return path.relative_to(Path(root)).as_posix(), rows
    return None, []


def gate_of(root):
    """The repository's gate as its AGENTS.md names it ("gate is `...`"), or None."""
    try:
        found = _GATE.search((Path(root) / "AGENTS.md").read_text(encoding="utf-8"))
    except OSError:
        return None
    return found.group(1) if found else None


def _latest(folder, product):
    try:
        text = (Path(folder) / product.changelog).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    versions = list(changelog_versions(text))
    return max(versions, key=_version_key) if versions else None


def project_mods(root, project, environ=None):
    """The mods a project has raised before, or reads from in `since`, each with its newest changelog version (HO1, part 5): until
    `touches` (ho-s2) says what a slice raises, the best guide to which versions a session may need to claim."""
    from . import products
    root = Path(root).resolve()
    wanted = [(None, m) for m in project["since"]]
    wanted += [(b.get("repository"), b["mod"]) for s in project["slices"] for e in (s, *s["pieces"]) for b in e["built"]
               if "mod" in b]
    found, seen = [], set()
    for repository, mod in wanted:
        folder = root if not repository or repository == root.name else find_repository(root, repository, environ)
        hit = products.find(products.load_or_none(folder), mod) if folder else []
        key = (str(folder), hit[0].id if len(hit) == 1 else mod)
        if key in seen:
            continue
        seen.add(key)
        name = hit[0].name if len(hit) == 1 else mod
        found.append({"mod": name, "repository": (folder.name if folder else repository) if folder != root else None,
                      "latest": _latest(folder, hit[0]) if len(hit) == 1 else None})
    return found


def _answer_words(card):
    answer = card.get("answer") or {}
    label = next((o["label"] for o in card.get("options", []) if o["id"] == answer.get("option")), answer.get("option"))
    return f"{label}" + (f": \"{answer['words']}\"" if answer.get("words") else "")


def _built_words(one):
    versions = [b for e in (one, *one["pieces"]) for b in e["built"]]
    return ", ".join((f"commit {b['commit'][:12]}" if "commit" in b else f"{b['mod']} {b['version']}")
                     + (f" ({b['repository']})" if b.get("repository") else "") for b in versions)


def _find(repositories, wanted):
    """(the repository, its project, the slice, the piece asked for or None) holding a slice or piece ID; None when none does."""
    for repository in repositories:
        for project in repository["projects"]:
            for one in project["slices"]:
                if one["id"] == wanted:
                    return repository, project, one, None
                piece = next((p for p in one["pieces"] if p["id"] == wanted), None)
                if piece:
                    return repository, project, one, piece
    return None


def handoff(repositories, wanted, environ=None):
    """One slice's handoff (HO1) as data: what to build, where it stands, its cards and picks, what to read first, what to claim and
    what finishing means, from <repositories> as `progress` gives them (the same reader `list` uses, never a second copy). Its mode
    follows the owner's card ho-blocked (HO2): no go is a planning handoff; a go with other waits open hands off with a warning, the
    waits not cleared under `stops`. **A slice to build whose touches all lie in one other repository is handed to a session there**
    (HO10): `repository` is then that one and `builtIn` what it asks for, while `listRepository` is always the list's, where the
    slice is marked built. A piece asked for by its ID is handed off alone when its own touches do so and the slice's do not. A
    planning handoff stays here, where the record and the cards are. Raises DesignError for an ID no list holds, and a dropped or merged slice."""
    found = _find(repositories, wanted)
    if found is None:
        refused = [f"{r['repository']}: {r['refusal']}" for r in repositories if r.get("refusal")]
        raise DesignError(f"no design list holds {wanted}" + (f" (refused: {'; '.join(refused)})" if refused else ""))
    repository, project, one, piece = found
    root = repository["root"]
    if one["state"] in (DROPPED, MERGED):
        raise DesignError(f"{one['id']} is {one['state']}" + (f": {one['why']}" if one.get("why") else f" into {one.get('into')}")
                          + ", so there is nothing to hand off")
    every = {s["id"]: s for p in repository["projects"] for s in p["slices"]}
    every |= {p["id"]: {**p, "steps": {"built": bool(p["built"])}, "pieces": []} for s in list(every.values()) for p in s["pieces"]}
    waits = one["waitsFor"]
    if one["steps"]["built"]:
        mode = BUILT
    elif one["state"] == SKETCH or one["go"] == WAITS:
        mode = PLAN
    elif any(not w["done"] for w in waits):
        mode = WARN
    else:
        mode = BUILD
    stops = [w["words"] for w in waits if not w["done"]] if mode == WARN else []
    if mode == BUILD and piece and piece.get("waitsOn"):
        mode, stops = WARN, [f"piece {piece['id']}: {'; '.join(piece['waitsOn'])}"]
    cards, picks_ = cards_and_picks(root, environ)
    named_cards, named_picks = _naming(cards, one), _naming(picks_, one)
    records = project["records"]
    list_file = project["file"].replace("\\", "/")
    touches = slice_touches(one)
    home = repository["repository"]
    handed, built_in, there, raised = one, None, None, []
    if mode in (BUILD, WARN):
        away = built_elsewhere(touches, home)
        if not away and piece and not piece["built"]:
            away = built_elsewhere(piece.get("touches") or [], home)
            if away:
                handed, touches = piece, piece["touches"]
        if away:
            built_in, there, raised = _elsewhere(root, away, touches, environ)
    # The rules a session reads are its own repository's.
    rules_file, shared = shared_rules(there or root)
    every_rule = rules_files(there or root, [] if there else records)
    if touches:
        mods, missing = (raised, []) if there else touched_mods(root, touches, environ)
        rules = rules_for(every_rule, [{**t, "repository": None} for t in touches] if there else touches)
        touch_files = list(dict.fromkeys(t["path"] for t in touches if (t.get("repository") or home) == home))
        other_files = list(dict.fromkeys(f"{t['repository']} {t['path']}" for t in touches
                                         if (t.get("repository") or home) != home))
        read_limit = None
        mods_limit = TOUCHES_MODS + (f"; not on this PC, so not read: {', '.join(missing)}" if missing else "")
    else:
        mods, rules, touch_files, other_files = project_mods(root, project, environ), every_rule, [], []
        read_limit, mods_limit = NO_TOUCHES, NO_TOUCHES_MODS
    return {
        "mode": mode, "stops": stops, "repository": built_in["repository"] if there else home, "listRepository": home,
        "builtIn": built_in,
        "slice": {"id": one["id"], "handed": {"id": handed["id"], "name": handed["name"]}, "name": one["name"], "state": one["state"], "rows": one["rows"], "tests": one["tests"],
                  "piece": {"id": piece["id"], "name": piece["name"], "rows": piece["rows"]} if piece else None,
                  "pieces": [{"id": p["id"], "name": p["name"], "state": p["state"], "built": p["built"], "rows": p["rows"],
                              "waitsOn": p.get("waitsOn", [])}
                             for p in one["pieces"]],
                  "built": [b for e in (one, *one["pieces"]) for b in e["built"]]},
        "project": {"id": project["id"], "title": project["title"], "file": list_file, "records": records},
        "standing": {"go": one["go"] if one["go"] != WAITS else None, "waitsFor": waits,
                     "after": [{"id": a, "built": bool(every.get(a) and every[a]["steps"]["built"]),
                                "versions": [b for e in (every[a], *every[a]["pieces"]) for b in e["built"]] if a in every else []}
                               for a in one["after"]]},
        "cards": {"open": [{"id": c["id"], "question": c["question"]} for c in named_cards if not c.get("answer")],
                  "toActOn": [{"id": c["id"], "question": c["question"], "answer": _answer_words(c)}
                              for c in named_cards if c.get("answer")],
                  "picksOpen": [{"id": p["id"], "title": p["title"]} for p in named_picks if not p.get("answer")],
                  "picksToApply": [{"id": p["id"], "title": p["title"], "picked": (p.get("answer") or {}).get("pick")}
                                   for p in named_picks if p.get("answer")],
                  "unread": cards is None},
        "readFirst": {"records": [{"path": r, "rows": one["rows"]} for r in records], "rulesFiles": rules,
                      "sharedRules": shared, "sharedRulesFile": rules_file,
                      "touches": [{**t, "words": touch_words(t, home)} for t in touches] if touches else None,
                      "limit": read_limit},
        "claims": {"files": [list_file] + (records if mode == PLAN else [f for f in touch_files if f not in records + [list_file]]),
                   "otherFiles": [] if mode == PLAN else other_files,
                   "mods": [] if mode == PLAN else mods, "limit": mods_limit},
        "finishing": (_finishing_elsewhere(handed["id"], list_file, home, gate_of(root), built_in) if there
                      else _finishing(mode, handed["id"], list_file, gate_of(root))),
        "crossCheck": _cross_check(repositories, home, one["id"], environ),
    }


def _cross_check(repositories, home, slice_id, environ=None):
    """One slice's part of the git cross-check (HO5, design_crosscheck): what it changed and missed once built, the built slices
    whose files its touches overlap while planned, and the limits."""
    from . import design_crosscheck as crosscheck
    data = crosscheck.cross_check(repositories, environ)
    return {"built": crosscheck.find(data, home, slice_id, "built"), "planned": crosscheck.find(data, home, slice_id, "planned"),
            "limits": data["limits"]}


def _cross_words(cross, single=True):
    """The handoff's lines for the cross-check: a built slice's missed files and notes; a planned one's overlaps, or that it names
    no touches."""
    from . import design_crosscheck as crosscheck
    lines = []
    if cross["built"]:
        lines += [w for w in [crosscheck.missed_words(cross["built"], single)] if w]
        lines += [f"Cross-check note: {n}" for n in cross["built"]["notes"]]
    if cross["planned"]:
        lines += [f"What built {o['slice']['id']} changed that its touches overlap, read first: "
                  + crosscheck.files_words(o["files"], single) for o in cross["planned"]["overlaps"]]
        if not cross["planned"]["knowsTouches"]:
            lines += crosscheck.overlap_words(cross["planned"], single)
    return lines


def _gate_words(gate, whose="the repository"):
    words = f"`{gate} && git commit ...`" if gate else f"the gate {whose}'s AGENTS.md names, with the commit chained on it"
    return f"{words} (on the owner's PC through `claims run \"PC heavy run\" --by SESSION -- ...`, which waits its turn)"


_SETTINGS_TOLD = ("Tell the owner of every setting added, removed or given a new default: the mod, its label, what it does, its "
                  "default and where to find it")


def _finishing_elsewhere(slice_id, list_file, home, home_gate, built_in):
    """What finishing means for a slice built wholly in another repository (HO10): that repository's changelog, gate and release,
    then the list marked built in the list's own repository, a second and small commit with that one's gate."""
    name, release = built_in["repository"], built_in["release"]
    steps = [f"Name it as `slice {slice_id}` ({home}'s) in the opening paragraph of the version that builds it, never an item, in "
             f"{name}'s " + " or ".join(built_in["changelogs"]),
             f"In {name}, run {_gate_words(built_in['gate'], name)}, then push"]
    if release:
        steps.append(f"Release it as {name}'s AGENTS.md says: \"{release['words']}\""
                     + (f", by {release['document']}" if release["document"] else "")
                     + ". Where it makes GitHub releases, publish this one yourself once every check on GitHub has passed (the "
                     "shared rule), and tell the owner which version is out")
    else:
        steps.append(f"{name}'s AGENTS.md names no tag or release for a version, so there is none to make")
    pin = f", move the pin of {built_in['pin']} to that version" if built_in["pin"] else ""
    return steps + [
        f"Then a second, small commit in {home}, straight after{pin}: mark {slice_id} built in {list_file} (`built`: the repository "
        f"{name}, the product and its version), run {_gate_words(home_gate, home)}, and push. Have it ready first: once {home}'s "
        "gate reads a changelog that names the slice, it refuses every commit there until the list says built",
        _SETTINGS_TOLD, "Release every claim once committed"]


def _finishing(mode, slice_id, list_file, gate):
    gate_words = _gate_words(gate)
    if mode == PLAN:
        return [f"Plan {slice_id}, never build it: the owner has not given its go",
                "Write what it builds into its record's rows, and each question still open as a card in config/decisions.json, "
                f"naming {slice_id} in its `slices`, with your lean and why",
                f"Firm it in {list_file} if it is a sketch, and give it its `rows`, `after` and `waits`; mark nothing built",
                f"Run {gate_words}, then push, and ask the owner for the go",
                "Release every claim once committed"]
    return [f"Mark {slice_id} built in {list_file} (`built`: the mod and its version) in the commit that builds it",
            f"Name it as `slice {slice_id}` in that version's changelog, in a mod's opening paragraph, never an item",
            f"Run {gate_words}, then push",
            _SETTINGS_TOLD,
            "Release every claim once committed"]


_MODE_WORDS = {BUILD: "Hand off", WARN: "Hand off, with waits not cleared", PLAN: "Hand off to plan", BUILT: "Already built"}


def handoff_report(data):
    """The handoff as a prompt to paste into a session: its six parts in HO1's order, through the kit's report."""
    one, project, home, built_in = data["slice"], data["project"], data["listRepository"], data["builtIn"]
    handed, away = one["handed"], data["repository"] != data["listRepository"]
    there = f"{home} " if away else ""   # before a path that is in the list's repository, not the session's
    rep = Report(f"{_MODE_WORDS[data['mode']]}: {handed['id']}, {handed['name']}")
    if data["mode"] == BUILT:
        rep.lines.append(f"{one['id']} is built ({_built_words({**one, 'pieces': []}) or 'by its pieces'}), so there is nothing "
                         "to hand off.")
        cross = _cross_words(data["crossCheck"])
        rep.section("What its commits changed, against its touches", Bullets(
            cross or ["Its touches named every file its commits changed"]))
        return rep
    rep.lines.append(f"A handoff for a session in {data['repository']}, from {there}{project['file']}. Everything below is "
                     "read from the lists, cards, picks and files; nothing here is a judgement.")
    if away:
        rep.lines.append(f"**It is built wholly in {data['repository']}: work in that repository's own checkout"
                         + (f", never in {home}'s submodule {built_in['pin']}" if built_in["pin"] else "")
                         + f".** Its list, record and cards are in {home}, where it is marked built.")
    elif built_in:
        rep.lines.append(f"**It is built wholly in {built_in['repository']}, which is not on this PC** (neither a submodule of "
                         f"{home} nor on the games list), so its gate, changelog and release rule could not be read: only {home}'s "
                         "gate is named below.")
    if data["mode"] == PLAN:
        rep.lines.append(f"**{one['id']} has no go from the owner. Plan it and write its cards; never build it.**")
    elif data["mode"] == WARN:
        rep.lines.append(f"**Not cleared: {'; '.join(data['stops'])}. Begin the work, and stop at the point that needs it.**")
    rows = ", ".join(one["rows"]) or "none named"
    build = [f"{one['id']}: {one['name']}", f"Project {project['id']}: {project['title']}"]
    build += [f"Record {there}{r['path']}, rows {rows}" for r in data["readFirst"]["records"]]
    if handed["id"] != one["id"]:
        build.append(f"Build its piece {handed['id']} alone, {handed['name']}: the slice's other pieces are not all built in "
                     f"{built_in['repository']}")
    elif one["piece"]:
        build.append(f"Asked for its piece {one['piece']['id']}, {one['piece']['name']}: the handoff is for the whole slice")
    build += [f"Piece {p['id']}: {p['name']}" + (f" (built: {_built_words({'built': p['built'], 'pieces': []})})"
                                                  if p["built"] else f" ({p['state']})" if p["state"] != FIRM
                                                  else f" (not yet: it waits on {'; '.join(p['waitsOn'])})" if p["waitsOn"] else "")
              for p in one["pieces"]]
    if data["readFirst"]["touches"]:
        build.append("Touches: " + ", ".join(f"`{t['words']}`" for t in data["readFirst"]["touches"]))
    rep.section("1. What to build", Bullets(build))
    standing = data["standing"]
    stands = [f"Go: {standing['go']['date']}, \"{standing['go']['words']}\"" if standing["go"] else "Go: not given"]
    stands += [f"After {a['id']}: " + ("built, " + _built_words({"built": a["versions"], "pieces": []}) if a["built"]
                                        else "not built") for a in standing["after"]]
    stands += [f"Waits on {w['words']}: " + ("cleared by the owner, for a session to act on" if w["done"] else "not cleared")
               for w in standing["waitsFor"] if w["kind"] not in (GO, SLICE)]
    rep.section("2. Where it stands", Bullets(stands))
    cards = data["cards"]
    told = [f"Act on first: card {c['id']}, \"{c['question']}\"; the owner's answer: {c['answer']}" for c in cards["toActOn"]]
    told += [f"Open: card {c['id']}, \"{c['question']}\"" for c in cards["open"]]
    told += [f"Apply first: pick {p['id']}, {p['title']}, picked {p['picked']}" for p in cards["picksToApply"]]
    told += [f"Open: pick {p['id']}, {p['title']}" for p in cards["picksOpen"]]
    if cards["unread"]:
        told.append("The repository's cards could not be read, so none are shown")
    if told and away:
        told.append(f"They are in {home}'s config/, so acting on one is part of the commit there")
    rep.section("3. The cards for it", Bullets(told or ["No card or pick names it"]))
    first = data["readFirst"]
    reading = [f"{there}{r['path']}, rows {rows}" for r in first["records"]]
    if away:
        reading.append("AGENTS.md, this repository's own rules")
    if first["sharedRulesFile"]:
        reading.append(f"{first['sharedRulesFile']}, as every session does")
    reading += [f"{r['path']}: before {r['before'][0].lower() + r['before'][1:]}" for r in first["sharedRules"]]
    reading += [f"{r['path']} ({r['label']})" + (", where its record is" if r["holdsRecord"] else "")
                for r in first["rulesFiles"]]
    reading += [f"{t['path']}, the record of a shared system it touches" for t in first["touches"] or []
                if t["record"] and not t.get("repository") and t["path"] not in [r["path"] for r in first["records"]]]
    reading += [f"{t['repository']}'s AGENTS.md, as it touches {t['path']} there" for t in first["touches"] or []
                if t.get("repository") and t["repository"] != data["repository"]]
    reading += _cross_words(data["crossCheck"])
    rep.section("4. What to read first", Bullets(list(dict.fromkeys(reading))), *([Bullets([first["limit"]])] if first["limit"]
                                                                                   else []))
    claims = data["claims"]
    claiming = [f"`claims take \"{home} {f}\" --by SESSION`" for f in claims["files"]]
    claiming += [f"`claims take \"{f}\" --by SESSION`" for f in claims.get("otherFiles", [])]
    claiming += [f"The next version of {m['mod']}" + (f" in {m['repository']}" if m["repository"] else "")
                 + (f", after {m['latest']}" if m["latest"] else "") + ", if the slice raises it" for m in claims["mods"]]
    rep.section("5. What to claim", Bullets(claiming), *([Bullets([claims["limit"]])] if claims["mods"] else []))
    rep.section("6. What finishing means", Bullets(data["finishing"]))
    return rep


def _parser():
    p = argparse.ArgumentParser(prog="design-progress", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("list", help="every project's slices: designed and built, what each waits on, sketches and dropped ones apart")
    s.add_argument("--root", action="append", default=[], help="a repository (repeatable; default: the current folder)")
    c = sub.add_parser("check", help="the gate's step: exit 1, with the reason, for a list that is wrong, lost an ID HEAD had, or "
                                     "disagrees with the changelogs")
    c.add_argument("--root", required=True, help="the repository")
    b = sub.add_parser("brief", help="a few lines for a session's start: slices with a go still to build, and slices waiting for a "
                                     "go; nothing when none")
    b.add_argument("--root", action="append", default=[], help="a repository (repeatable; default: the current folder)")
    h = sub.add_parser("handoff", help="one slice's ready prompt for a session: what to build, where it stands, its cards, what to "
                                       "read first, what to claim and what finishing means; a planning handoff with no go")
    h.add_argument("id", help="the slice's ID (a piece's ID hands off its slice)")
    h.add_argument("--root", action="append", default=[], help="a repository to look in (repeatable; default: the current folder)")
    pl = sub.add_parser("plan", help="the slices ready to build, the waves they can be built in side by side, and where two would "
                                     "clash: one after the other, the same mod, the same files, or held now on the claims board")
    pl.add_argument("--root", action="append", default=[], help="a repository (repeatable; default: every repository on the games "
                                                                "list that has design lists, else the current folder)")
    qa = sub.add_parser("queue-add", help="saves one handoff in the queue in D'thorga Companion's folder, for a session to take: one slice's, or "
                                          "several slices' together; refused for a built slice, or one queued already and not taken")
    qa.add_argument("ids", nargs="+", metavar="ID", help="the slice's ID (a piece's ID queues its slice); several are built by one session, in this order")
    qa.add_argument("--name", help="what the handoff is called (default: its first slice's name)")
    qa.add_argument("--root", action="append", default=[], help="a repository to look in (repeatable; default: the current folder)")
    qa.add_argument("--by", help="who queued it (default: D'thorga Companion)")
    qa.add_argument("--with-words", action="store_true", help="put the words on standard input first in it, whole, under \"From the person, first:\"")
    ql = sub.add_parser("queue-list", help="the queued handoffs not taken yet, newest first")
    ql.add_argument("--all", action="store_true", help="the taken ones too")
    ql.add_argument("--root", action="append", default=[], help="only this repository's handoffs (repeatable; default: every one)")
    qt = sub.add_parser("queue-take", help="marks a queued handoff taken, saying by whom, and prints its prompt")
    qt.add_argument("id", help="the handoff's id, or a slice's ID for its newest handoff not taken")
    qt.add_argument("--by", required=True, help="the session taking it, by its name")
    qt.add_argument("--force", action="store_true", help="take it even when another has it already")
    qb = sub.add_parser("queue-brief", help="the queued handoffs not taken yet, for a session's start; nothing when none")
    qb.add_argument("--root", default=".", help="the repository (default: the current folder)")
    qb.add_argument("--session-start", action="store_true",
                    help="for the start-up hook in the owner's own settings: --root is wherever the session opened, read by the "
                         "games list as screen-notes brief reads it")
    qw = sub.add_parser("queue-write", help="saves a handoff in somebody's own words, from standard input, for any project: no design list is needed")
    qw.add_argument("--root", required=True, metavar="FOLDER", help="the project's folder, where the session is to work")
    qw.add_argument("--name", required=True, help="what the work is, in a few words")
    qw.add_argument("--by", help="who wrote it (default: D'thorga Companion)")
    qo = sub.add_parser("queue-opened", help="notes that an editor opened a handoff's words in a session's box; nobody has taken it yet")
    qn = sub.add_parser("queue-not-needed", help="marks a handoff nobody took as needed no more; nothing is deleted")
    for parser in (qo, qn):
        parser.add_argument("id", help="the handoff's id")
    qp = sub.add_parser("queue-page", help="the handoffs that wait, each with its project's folder and the words a session is given, "
                                           "and the projects one can be written for")
    qs = sub.add_parser("queue-beside", help="which waiting handoffs cannot run beside which, by plan's own reckoning")
    for parser in (s, c, b, h, pl, qa, ql, qt, qb, qw, qo, qn, qp, qs):
        parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def plan_roots(environ=None):
    """(every repository on the games list that has design lists, words saying so) for `plan` (the owner's card
    ho-across-repositories: every repository on the PC); ([], words) when the list cannot be read or none has lists."""
    try:
        listed = games_list.repositories(games_list.games_file(environ=environ))
    except (games_list.GamesListError, OSError, ValueError) as refused:
        return [], f"The games list could not be read ({refused}), so only the current folder is planned."
    found = [str(f) for f in listed if (Path(f) / FOLDER).is_dir()]
    if not found:
        return [], "No repository on the games list has design lists, so only the current folder is planned."
    return found, f"Planned across {len(found)} repositor{'y' if len(found) == 1 else 'ies'} on the games list with design lists."


def main(argv=None, out=None, environ=None, stdin=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()

    def write(report, data, after=None):
        out.write((envelope_text("design-progress", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
        if after:
            out.write("\n" + after.rstrip("\n") + "\n")

    if args.report == "check":
        try:
            projects, kind, compared, notes = check(args.root, environ)
        except Unheld as unheld:
            rep = Report(f"Refused: the design lists and the changelogs disagree in {len(unheld.problems)} place(s)", [
                "Each version a list marks built names the slice (\"slice ID\"), and each slice a changelog names is marked built "
                "there; a mod names slices only in a version's opening paragraph (docs/design-progress.md in phobos-modkit)."])
            rep.section("Where", Bullets(unheld.problems))
            write(rep, {"ok": False, "refusal": str(unheld), "problems": unheld.problems})
            return EXIT_FAILED
        except (DesignError, tree.TreeError, OSError, UnicodeDecodeError) as refused:
            write(Report(f"Refused: {refused}", ["Put the design list right before committing: docs/design-progress.md in "
                                                 "phobos-modkit has the format."]), {"ok": False, "refusal": str(refused)})
            return EXIT_FAILED
        where = "as staged" if kind == tree.STAGED else "in the working tree"
        count = len(ids(projects))
        lines = [] if compared else ["No last commit to compare with, so lost IDs were not looked for."]
        rep = Report(f"Design lists: {len(projects)} project(s), {count} slice and piece ID(s) read {where}, held to the "
                     "changelogs", lines)
        if notes:
            rep.section("Noted, not refused", Bullets(notes))
        write(rep, {"ok": True, "projects": len(projects), "ids": count, "tree": kind, "comparedWithHead": compared,
                    "notes": notes})
        return EXIT_OK
    if args.report.startswith("queue-"):
        from . import design_queue

        def prompt_of(roots, wanted):
            found = [_each(root, lambda r: read_progress(r, environ)) for root in roots or ["."]]
            data = handoff(found, wanted, environ)
            return data, render_markdown(handoff_report(data), home_redactor())

        return design_queue.run(args, write, environ, prompt_of, lambda: (stdin or sys.stdin.buffer).read().decode("utf-8-sig"))
    roots, how = args.root, None
    if args.report == "plan" and not roots:
        roots, how = plan_roots(environ)
    repositories = [_each(root, lambda r: read_progress(r, environ)) for root in roots or ["."]]
    if args.report == "plan":
        from . import claims, design_plan
        try:
            meanings = claims.meanings(claims.board_file(environ), claims.known_names(environ))
        except claims.ClaimError as refused:
            write(Report(f"No plan: {refused}"), {"ok": False, "refusal": str(refused)})
            return EXIT_FAILED
        data = design_plan.plan(repositories, meanings, environ)
        write(design_plan.plan_report(data, how), data)
        return EXIT_OK
    if args.report == "handoff":
        try:
            data = handoff(repositories, args.id, environ)
        except DesignError as refused:
            write(Report(f"No handoff: {refused}"), {"ok": False, "refusal": str(refused)})
            return EXIT_FAILED
        write(handoff_report(data), {"ok": True, **data})
        return EXIT_OK
    if args.report == "list":
        repositories = [{**r, "projects": last_changed(r["root"], r["projects"])} for r in repositories]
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
                        "check": {"question": "Would the kit read this repository's design lists, did they lose an ID, and do they "
                                            "agree with the changelogs?"},
                        "brief": {"question": "Which slices have a go to build, and which wait for one, as a session starts?"},
                        "handoff": {"question": "What should a session be told to build, plan, read, claim and finish for one slice?"},
                        "plan": {"question": "Which slices can be built now, which can run side by side, and where would two clash?"},
                        "queue-add": {"effect": WRITES, "note": "writes one handoff's file in D'thorga Companion's handoffs folder"},
                        "queue-list": {"question": "Which handoffs wait in the queue for a session to take?"},
                        "queue-take": {"effect": WRITES, "note": "rewrites one handoff's file, saying who took it and when; nothing "
                                                                  "is deleted"},
                        "queue-write": {"effect": WRITES, "note": "writes one handoff's file in D'thorga Companion's handoffs folder"},
                        "queue-opened": {"effect": WRITES, "note": "rewrites one handoff's file, saying when an editor opened it"},
                        "queue-not-needed": {"effect": OWNER_PRESS, "note": "rewrites one handoff's file, saying nobody needs it; nothing is deleted"},
                        "queue-page": {"question": "Which handoffs wait to be started, and in which project's folder?"},
                        "queue-beside": {"question": "Which of the waiting handoffs can run side by side?"},
                        "queue-brief": {"question": "Which queued handoffs has no session taken yet, as a session starts?"}}}


if __name__ == "__main__":
    sys.exit(main())
