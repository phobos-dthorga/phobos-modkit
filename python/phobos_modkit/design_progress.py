"""design-progress: how far along each design project is, slice by slice, and what each slice waits on (1.283.0).

    design-progress list --root REPO [--root REPO ...]   every project's slices: designed, answered, built, seen in play, waits
    design-progress check --root REPO                    the gate's step: refuses a list that is wrong, lost an ID HEAD had, or
                                                         disagrees with the changelogs (1.284.0)
    design-progress brief --root REPO [--root REPO ...]  a few lines for a session's start: slices with a go to build, and goes asked

A repository lists each design project in its own file, config/designs/<project>.json (the owner's cards dp-where and dp-format,
18 Dec 2026): the project, then its slices in the order they were planned, each with at most one level of pieces. **Only two things
are typed by hand**: whether a slice is firm or a sketch, and where it was built (a mod and a version). The rest is worked out:
"answered" from the cards that name the slice (1.284.0), "seen in play" from the owner's test-list verdicts on the rows its `tests`
name (1.286.0, phobos-rimworld's slice dp-s4, the owner's card dp-seen): every named row passed, with a count until then. The rows
and verdicts are read by the test-pass code, never a second copy (DP9). docs/design-progress.md holds the format.

**IDs are never reused.** A dropped slice stays, with its reason; a merged one names the slice it went into. `check` refuses a list
that loses an ID the last commit had, a second slice with an ID already used, two projects with one ID, and a sketch that is marked
built or names a version. It reads what is staged when the commit guard asks, as the gate's other readers do.

**The gate holds the lists to the changelogs** (1.284.0, phobos-rimworld's slice dp-s2, DP7): every repository with config/designs
gets a "design progress" step. A version a list marks built must name the slice ("slice wi-s2.3"); a slice a changelog names must be
marked built at that version, or be written "toward slice wi-s2"; a mod names slices only in a version's opening paragraph. A built
entry may name another repository (the owner's card dp-other-repository, "Name the repository"): its changelog is read from a
submodule or the games list, and a repository on neither is noted, never refused.

It only reads: the repository's list files, cards, picks, test list, the owner's test verdicts and changelogs, another repository's changelog and products where a list
names it, and the last commit's copies of the lists through git.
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
REPOSITORY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$")
# A slice named in a changelog (1.284.0): "slice wi-s2.3", or "toward slice wi-s2" for work that leaves it unfinished.
NAMED = re.compile(r"(?<![\w-])((?i:toward)\s+)?(?i:slice)\s+([a-z][a-z0-9]*(?:-[a-z0-9]+)*?-s[1-9][0-9]*(?:\.(?:0|[1-9][0-9]*))?)\b")
SLICE_ID = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*-s[1-9][0-9]*(?:\.(?:0|[1-9][0-9]*))?$")
HEADING = re.compile(r"^##\s+\[?(\d+\.\d+\.\d+)\]?")
MAX_TEXT = 2000
NOT_YET = "not worked out yet"
ANSWERED_NO_CARDS = f"{NOT_YET}: the repository's cards could not be read"
# Why a firm slice's "seen in play" is null (1.286.0): it names no test rows, or the test list could not be read.
SEEN_NO_ROWS = f"{NOT_YET}: the slice names no test rows (its `tests`)"
SEEN_UNREAD = f"{NOT_YET}: the repository's test list could not be read"
PASSED = "passed"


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
        entry = {"mod": mod, "version": version}
        if "repository" in one:
            # 1.284.0, the owner's card dp-other-repository: a slice built in another repository names it.
            repository = _words(one, "repository", where, limit=200)
            if not REPOSITORY.match(repository):
                raise DesignError(f"{where}: the repository {repository!r} must be a folder's name, as phobos-modkit")
            entry["repository"] = repository
        found.append(entry)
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
    if not isinstance(piece_id, str) or not re.match(rf"^{re.escape(slice_id)}\.(?:0|[1-9][0-9]*)$", piece_id):
        raise DesignError(f"{where}: piece {number}'s id {piece_id!r} must be the slice's id, a dot and a number ({slice_id}.1)")
    where = f"{where}, {piece_id}"
    if "pieces" in item:
        raise DesignError(f"{where}: a piece never has pieces of its own (one level only)")
    return {"id": piece_id, "name": _words(item, "name", where, limit=300), **_state_fields(item, where, (FIRM, DROPPED, MERGED)),
            "rows": _list_of_words(item, "rows", where), "tests": _list_of_words(item, "tests", where),
            "built": _built(item, where)}


def _slice(item, project_id, where):
    if not isinstance(item, dict):
        raise DesignError(f"{where}: each slice must be an object")
    slice_id = item.get("id")
    if not isinstance(slice_id, str) or not slice_pattern(project_id).match(slice_id):
        raise DesignError(f"{where}: slice id {slice_id!r} must be the project's id, then -s and a number ({project_id}-s1)")
    where = f"{where}, {slice_id}"
    one = {"id": slice_id, "name": _words(item, "name", where, limit=300), **_state_fields(item, where, STATES),
           "go": _go(item, where), "after": _list_of_words(item, "after", where), "waits": _list_of_words(item, "waits", where),
           "rows": _list_of_words(item, "rows", where), "tests": _list_of_words(item, "tests", where),
           "built": _built(item, where)}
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
    problems, notes = hold(root, projects, files, environ)
    if problems:
        raise Unheld(problems)
    return projects, files.kind, before is not None, notes + unsliced_cards(root, projects, environ) + unknown_tests(root, projects,
                                                                                                                  environ)


def unknown_tests(root, projects, environ=None):
    """Notes, never refusals (1.286.0): a test row a slice or piece names that the repository's test list does not hold, so it can
    never pass. Nothing when no slice names a row, or when the test list cannot be read (the list's report says why)."""
    named = [(o["id"], t) for p in projects for s in p["slices"] for o in (s, *s["pieces"]) for t in o["tests"]]
    if not named:
        return []
    standing, _ = test_rows(root, environ)
    if standing is None:
        return []
    return [f"{who} names test row {row!r}, which the test list does not hold, so it can never be seen in play"
            for who, row in named if row not in standing]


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


def hold(root, projects, files, environ=None):
    """(problems, notes) of holding a repository's lists to the changelogs (DP7). Each version a list marks built must name the
    slice or piece; each slice ID a changelog names must be marked built at that version, unless it says "toward slice ID"; and a
    mod names slices only in a version's opening paragraph, since its items are players' news. A mod's changelog is read from the
    project's `since` version where it names the mod, in full otherwise, and a version a list marks built that is older than
    that `since` is taken on the list's word, with a note (1.287.0, phobos-rimworld's slice dp-s5: a converted record's builds came
    before the list). Another repository's is read when a built entry or `since`
    names it and it is on this PC; when it is not, that is a note, never a problem."""
    from . import products
    root = Path(root).resolve()
    problems, notes = [], []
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
                    elif not toward and (slice_id, str(folder), product.id, version) not in built_at:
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


def test_rows(root, environ=None):
    """(each test-list row's standing by its ID, None) or (None, the reason it could not be read), for "seen in play" (1.286.0,
    phobos-rimworld's slice dp-s4). Read by the test-pass code, never a second copy (DP9): the list `config/test-evidence.json`
    names, each row's own last cell (passed, partial, failed, seen or open), and the owner's latest verdict from D'thorga
    Companion's file for the repository, which stands over the cell, as in test-pass, until `apply` writes it in."""
    from . import testpass, testpass_cli
    try:
        config = testpass.load_config(root)
        rows = testpass.parse_rows((Path(root) / config["doc"]).read_text(encoding="utf-8"))
        verdicts, _ = testpass.read_verdicts([testpass_cli.verdicts_path(root, None, environ)])
    except (testpass.TestPassError, OSError, UnicodeDecodeError) as refused:
        return None, f"{SEEN_UNREAD}: {refused}"
    standing = {row.id: row.status for row in rows}
    standing.update({row: v.verdict for row, v in verdicts.items() if row in standing})
    return standing, None


def named_tests(one):
    """The test rows a slice names, its own then its firm pieces', each once, in order."""
    found = list(one["tests"])
    for piece in one["pieces"]:
        if piece["state"] == FIRM:
            found += [t for t in piece["tests"] if t not in found]
    return list(dict.fromkeys(found))


def seen_step(one, standing, unread=None):
    """(seenInPlay, the count, the reason when null) for a slice (the owner's card dp-seen): true when every test row it names has a
    passed verdict, false while any has not, null for a slice that is not firm, names no rows, or whose test list was not read. The
    count gives how many of the named rows passed, partly passed and failed, and which the test list does not hold."""
    if one["state"] != FIRM:
        return None, None, None
    named = named_tests(one)
    if not named:
        return None, None, SEEN_NO_ROWS
    if standing is None:
        return None, None, unread or SEEN_UNREAD
    got = [standing.get(t) for t in named]
    count = {"named": len(named), "passed": got.count(PASSED), "partial": got.count("partial"), "failed": got.count("failed"),
             "missing": [t for t, g in zip(named, got) if g is None]}
    return count["passed"] == count["named"], count, None


def built_step(one):
    """Whether a slice is built: its own versions named, or, with pieces, every piece not dropped or merged has its versions."""
    if one["state"] != FIRM:
        return False
    live = [p for p in one["pieces"] if p["state"] == FIRM]
    return all(p["built"] for p in live) if live else bool(one["built"])


def _naming(items, one):
    """The cards or picks whose `slices` name this slice or one of its pieces."""
    wanted = {one["id"], *(p["id"] for p in one["pieces"])}
    return [item for item in items or [] if wanted & set(item.get("slices") or [])]


def progress(projects, cards=None, picks=None, standing=None, unread=None):
    """Each project with each slice's four steps and what it waits on. "Answered" (1.284.0) is worked out from the cards: no card
    in the repository's config/decisions.json names the slice or a piece of it. With cards None (not read, or refused) it stays
    None, with the reason under notYet. "Seen in play" (1.286.0) is worked out from <standing>, each test row's standing as
    test_rows gives it, with the count under `seen`; with standing None it stays None, with <unread> or a reason under notYet."""
    built = {s["id"] for p in projects for s in p["slices"] if built_step(s)}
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
            pieces_built = sum(1 for p in one["pieces"] if p["state"] == FIRM and p["built"])
            pieces_live = sum(1 for p in one["pieces"] if p["state"] == FIRM)
            answered = None if cards is None or one["state"] != FIRM else not blocking
            seen, count, why_not = seen_step(one, standing, unread)
            not_yet = {**({"seenInPlay": why_not} if why_not else {}),
                       **({"answered": ANSWERED_NO_CARDS} if cards is None else {})}
            rows.append({**one, "steps": {"designed": one["state"] == FIRM, "answered": answered, "built": built_step(one),
                                          "seenInPlay": seen},
                         "seen": count, "notYet": not_yet, "cards": [c["id"] for c in blocking],
                         "piecesBuilt": pieces_built, "piecesLive": pieces_live,
                         "waitsOn": [w["words"] for w in waits], "waitsFor": waits,
                         "needsYou": one["state"] == FIRM and not built_step(one) and any(w["owner"] for w in waits)})
        out.append({**project, "slices": rows})
    return out


# What a slice waits on, for a page to link (1.285.0, phobos-rimworld's slice dp-s3, DP10): its kind, the ID it names, whether
# that card is answered or that pick picked, whether it waits on the owner (a go, an unanswered card, an unpicked pick), and the
# words `waitsOn` has always given. Another slice and a list's own words wait on no one in particular.
GO, SLICE, CARD, PICK, WORDS = "go", "slice", "card", "pick", "words"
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
    return f"{count['passed']} of {count['named']} passed"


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
    repositories = [_each(root, lambda r: progress(load(r, environ), *cards_and_picks(r, environ), *test_rows(r, environ)))
                    for root in args.root or ["."]]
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
                        "brief": {"question": "Which slices have a go to build, and which wait for one, as a session starts?"}}}


if __name__ == "__main__":
    sys.exit(main())
