"""The git cross-check: what each built design slice's commits really changed, against what its `touches` said (1.291.0).

phobos-rimworld's slice ho-s3, row HO5 of its docs/development/design-handoffs.md. Deterministic, with no AI, and only reading:

- **A built slice's commits** are the ones that wrote the changelog lines naming it ("slice wi-s2", "slice wi-s2.3" for a piece,
  "toward slice wi-s2" too), in each changelog its `built` marks name: a mod's opening paragraph or a tool's entry alike, as git
  blame gives each line its commit (`changes.line_commits`, which `changes`' own entries are read through). The files are what
  those commits changed (`changes.commit_paths`), less the changelog itself, the slice's own design list, a submodule's pin, and
  the files a version raise writes where the repository lists them (its config/maintained-constants.json and that catalogue's
  version targets).
- **A built slice whose `touches` missed a file it changed is reported**, never refused: the list was a plan.
- **A planned slice whose `touches` overlap what a built slice changed** is shown the overlap, so a guess can be corrected.
- **A slice with no `touches`** says so: a built one has nothing to hold its files against, and a planned one clashes with
  nothing that can be known, never safe.

Every list is read through design_progress (`progress`, `slice_touches`, `paths_overlap`), and every answer from git through
`changes`, kept in the kit's cache as `changes list` keeps its own (remembered.Answers), never a second copy.
"""
from __future__ import annotations

from pathlib import Path

from . import changes
from . import design_progress as dp

MAX_FILES_SHOWN = 8           # files shown for one slice or one overlap in Markdown; --json keeps them all (agent default)
NO_TOUCHES_BUILT = "names no `touches`, so what it changed cannot be held against a plan"
NO_TOUCHES_PLANNED = "names no `touches`, so whether it overlaps what built slices changed cannot be known: never read as safe"
LIMITS = ("A slice's commits are those that last wrote the changelog lines naming it; a commit that only reworded such a line "
          "stands in for the one that wrote it, unless the repository's .git-blame-ignore-revs lists it. Work committed apart from "
          "the commit that names the slice is not seen. A repository with no constants catalogue (config/maintained-constants.json) "
          "has the files a version raise writes reported like any other.")
BEFORE_LIST = "built before its list (its project's `since`), so its changelog does not name it and its commits cannot be found"


def _kept(folder, environ):
    from .install_checks import ANSWERS
    from .remembered import Answers
    return changes.KeptLines(folder, Answers(ANSWERS, folder, environ))


def _covered(touches, home, repository, path):
    """Whether a slice's touches name a changed file: a path the same as it or holding it, or a record that is that file."""
    for touch in touches:
        if (touch.get("repository") or home) != repository:
            continue
        if touch["record"] and touch["path"].casefold() == path.casefold():
            return True
        if not touch["record"] and dp.paths_overlap(touch["path"], path):
            return True
    return False


class _Reader:
    """Where each repository is, its products, and its kept git answers, read once for every slice."""

    def __init__(self, repositories, environ):
        from . import products
        self.products, self.environ = products, environ
        self.folders = {r["repository"]: Path(r["root"]).resolve() for r in repositories}
        self.known, self.kept, self.pins, self.named, self.versions = {}, {}, {}, {}, {}

    def folder(self, home, name):
        name = name or home
        if name not in self.folders:
            self.folders[name] = dp.find_repository(self.folders[home], name, self.environ)
        return self.folders[name]

    def product(self, folder, mod):
        if str(folder) not in self.known:
            self.known[str(folder)] = self.products.load_or_none(folder) or []
        found = self.products.find(self.known[str(folder)], mod)
        return found[0] if len(found) == 1 else None

    def git(self, folder):
        if str(folder) not in self.kept:
            self.kept[str(folder)] = _kept(folder, self.environ)
            self.pins[str(folder)] = {p.relative_to(folder).as_posix() for p in dp._submodule_folders(folder)}
            self.versions[str(folder)] = _version_files(folder)
        return self.kept[str(folder)]

    def naming(self, folder, changelog):
        """{slice or piece ID: (its commits, naming lines not committed yet)} for one changelog, read and scanned once."""
        key = (str(folder), changelog)
        if key not in self.named:
            self.named[key] = _naming_commits(self.git(folder).lines(changelog))
        return self.named[key]


def _version_files(folder):
    """The files a version raise writes, as the repository's constants catalogue lists its version targets; none without one."""
    from .release import constants
    try:
        catalogue, _ = constants.load_catalogue(folder)
    except (OSError, ValueError, KeyError, TypeError, constants.UpdateError):
        return set()
    return {constants.CATALOGUE.casefold()} | {
        t["path"].replace("\\", "/").casefold() for e in catalogue["constants"].values() if e.get("type") == "version"
        for t in e.get("targets", []) if isinstance(t.get("path"), str)}


def _naming_commits(lines):
    """{slice or piece ID: ([the commits of the lines naming it], how many naming lines no commit holds yet)} for a changelog's
    lines as changes.line_commits gives them; a name wrapped onto the next line counts both lines' commits."""
    found = {}

    def add(slice_id, commit):
        commits, loose = found.setdefault(slice_id, ([], [0]))
        if commit is None:
            loose[0] += 1
        elif commit not in commits:
            commits.append(commit)

    for i, (text, commit) in enumerate(lines):
        if text.startswith("#"):
            continue
        for match in dp.NAMED.finditer(text):
            add(match.group(2), commit)
        after = lines[i + 1] if i + 1 < len(lines) and not lines[i + 1][0].startswith("#") else None
        if after and ("slice" in text[-12:].casefold() or "slice" in after[0][:12].casefold()):
            for match in dp.NAMED.finditer(f"{text} {after[0]}"):
                if match.start() < len(text) < match.end():
                    add(match.group(2), commit)
                    add(match.group(2), after[1])
    return {k: (commits, loose[0]) for k, (commits, loose) in found.items()}


def built_changes(repositories, environ=None):
    """{(repository, slice ID): what it changed} for every slice with a `built` mark, its own or a piece's, of <repositories> as
    design_progress's `_each(... progress ...)` gives them: its commits, the files they changed, the files its touches missed,
    and notes in words where a changelog could not be read or names it nowhere."""
    reader = _Reader(repositories, environ)
    out = {}
    for repository in repositories:
        home = repository["repository"]
        for project in repository["projects"]:
            list_file = project["file"].replace("\\", "/")
            for one in project["slices"]:
                marks = [b for e in (one, *one["pieces"]) for b in e["built"]]
                if not marks or one["state"] in (dp.DROPPED, dp.MERGED):
                    continue
                wanted = {one["id"], *(p["id"] for p in one["pieces"])}
                touches = dp.slice_touches(one)
                commits, files, notes = [], [], []
                groups = {}       # (folder, changelog) -> (repository's name, product, the versions marked there)
                direct = []       # (folder, repository's name, commit): marks naming their commit (1.292.0)
                for mark in marks:
                    folder = reader.folder(home, mark.get("repository"))
                    name = mark.get("repository") or home
                    if folder is None:
                        notes.append(f"{name} is not on this PC, so its changelog was not read")
                        continue
                    if "commit" in mark:
                        direct.append((folder, name, mark["commit"]))
                        continue
                    product = reader.product(folder, mark["mod"])
                    if product is None:
                        notes.append(f"{mark['mod']} is not one product of {name} (config/products.json)")
                        continue
                    groups.setdefault((folder, product.changelog), (name, product, []))[2].append(mark["version"])
                for (folder, _), (name, product, versions) in groups.items():
                    kept = reader.git(folder)
                    try:
                        named = reader.naming(folder, product.changelog)
                    except changes.ChangesError as refused:
                        notes.append(f"{product.name}'s changelog could not be read from git: {refused}")
                        continue
                    hashes = list(dict.fromkeys(c for w in sorted(wanted) for c in named.get(w, ([], 0))[0]))
                    loose = sum(named.get(w, ([], 0))[1] for w in wanted)
                    if loose:
                        notes.append(f"{product.name}'s changelog names it in {loose} line(s) not committed yet")
                    if not hashes and not loose:
                        start = next((v for m, v in project["since"].items() if reader.product(folder, m) == product), None)
                        early = start and all(dp._version_key(v) < dp._version_key(start) for v in versions)
                        notes.append(f"{product.name}: {BEFORE_LIST}" if early else
                                     f"No committed line of {product.name}'s changelog names it, so its commits cannot be found")
                    for commit in hashes:
                        try:
                            shown = kept.paths(commit)
                        except changes.ChangesError as refused:
                            notes.append(f"Commit {commit[:12]} of {name} could not be read: {refused}")
                            continue
                        commits.append({"repository": name, "hash": commit, "subject": shown["subject"]})
                        skip = {product.changelog.casefold(), *(p.casefold() for p in reader.pins[str(folder)]),
                                *reader.versions[str(folder)]}
                        if name == home:
                            skip.add(list_file.casefold())
                        for change in shown["paths"]:
                            path = change["path"]
                            if path.casefold() in skip:
                                continue
                            entry = {"repository": name, "path": path}
                            if entry not in files:
                                files.append(entry)
                for folder, name, commit in direct:
                    try:
                        shown = reader.git(folder).paths(commit)
                    except changes.ChangesError as refused:
                        notes.append(f"Commit {commit[:12]} of {name} could not be read: {refused}")
                        continue
                    commits.append({"repository": name, "hash": commit, "subject": shown["subject"]})
                    skip = {*(p.casefold() for p in reader.pins[str(folder)]), *reader.versions[str(folder)]}
                    if name == home:
                        skip.add(list_file.casefold())
                    for change in shown["paths"]:
                        entry = {"repository": name, "path": change["path"]}
                        if change["path"].casefold() not in skip and entry not in files:
                            files.append(entry)
                missed = [f for f in files if not _covered(touches, home, f["repository"], f["path"])] if touches else []
                out[(home, one["id"])] = {
                    "repository": home, "project": project["id"], "id": one["id"], "name": one["name"],
                    "built": bool(one["steps"]["built"]), "knowsTouches": bool(touches),
                    "touches": [dp.touch_words(t, home) for t in touches], "commits": commits, "files": files,
                    "missed": missed, "notes": notes}
    return out


def _overlaps(touches, home, built, own_key):
    """Each built slice (not <own_key>) that changed a file <touches> overlap, with those files."""
    found = []
    for key, other in built.items():
        if key == own_key:
            continue
        hits = [f for f in other["files"] if _covered(touches, home, f["repository"], f["path"])]
        if hits:
            found.append({"slice": {"repository": other["repository"], "id": other["id"]}, "name": other["name"],
                          "files": hits})
    return found


def cross_check(repositories, environ=None):
    """The cross-check (HO5) as data: `built`, each slice with a built mark and what it changed and missed; `planned`, each firm
    slice not built with the built slices whose files its touches overlap, or `knowsTouches` false; and `limits`."""
    built = built_changes(repositories, environ)
    planned = []
    for repository in repositories:
        home = repository["repository"]
        for project in repository["projects"]:
            for one in project["slices"]:
                if one["state"] != dp.FIRM or one["steps"]["built"]:
                    continue
                touches = dp.slice_touches(one)
                planned.append({"repository": home, "project": project["id"], "id": one["id"], "name": one["name"],
                                "knowsTouches": bool(touches),
                                "overlaps": _overlaps(touches, home, built, (home, one["id"])) if touches else []})
    return {"built": list(built.values()), "planned": planned, "limits": [LIMITS]}


def find(data, repository, slice_id, kind):
    """One slice's entry in cross_check's <kind> ("built" or "planned"); None when it has none."""
    return next((e for e in data[kind] if e["repository"] == repository and e["id"] == slice_id), None)


def files_words(files, single=True):
    shown = [f"`{f['path']}`" if single else f"`{f['repository']} {f['path']}`" for f in files[:MAX_FILES_SHOWN]]
    more = len(files) - len(shown)
    return ", ".join(shown) + (f" and {more} more" if more > 0 else "")


def _name(entry, single):
    return entry["id"] if single else f"{entry['repository']} {entry['id']}"


def missed_words(entry, single=True):
    """A built slice's line: the files its touches missed, or that it names none, or nothing to say."""
    if not entry["knowsTouches"]:
        if not entry["commits"]:
            return f"{_name(entry, single)} {NO_TOUCHES_BUILT}, and its commits were not found (its notes say why)"
        return (f"{_name(entry, single)} {NO_TOUCHES_BUILT}; its commits changed {len(entry['files'])} file(s)"
                + (f": {files_words(entry['files'], single)}" if entry["files"] else ""))
    if entry["missed"]:
        return (f"{_name(entry, single)}'s touches missed {len(entry['missed'])} file(s) its commits changed: "
                f"{files_words(entry['missed'], single)}")
    return None


def overlap_words(entry, single=True):
    """A planned slice's lines: each built slice whose files its touches overlap, or that it names no touches."""
    if not entry["knowsTouches"]:
        return [f"{_name(entry, single)} {NO_TOUCHES_PLANNED}"]
    return [f"{_name(entry, single)} touches what built {_name({**o['slice']}, single)} changed: {files_words(o['files'], single)}"
            for o in entry["overlaps"]]


def sections(data, single=True):
    """(title, bullets) for a report: built slices whose touches missed files, and planned slices that overlap built ones."""
    built = [w for w in (missed_words(e, single) for e in data["built"] if e["built"]) if w]
    unknown = sum(1 for e in data["built"] if e["built"] and not e["knowsTouches"])
    early = sorted({_name(e, single) for e in data["built"] if e["built"] for n in e["notes"] if BEFORE_LIST in n})
    noted = [f"{_name(e, single)}: {n}" for e in data["built"] if e["built"] for n in e["notes"] if BEFORE_LIST not in n]
    if early:
        noted.insert(0, f"Built before their lists (each project's `since`), so their changelogs do not name them and their "
                        f"commits cannot be found ({len(early)}): {', '.join(early)}")
    planned = [w for e in data["planned"] if e["knowsTouches"] for w in overlap_words(e, single)]
    blind = [e for e in data["planned"] if not e["knowsTouches"]]
    out = []
    checked = sum(1 for e in data["built"] if e["built"] and e["knowsTouches"])
    out.append((f"Built slices against their touches: {checked} held to them, {unknown} with none",
                [w for w in built if NO_TOUCHES_BUILT not in w] or ["No built slice's touches missed a file its commits changed"]))
    if unknown:
        out.append((f"Built slices with no touches ({unknown})", [w for w in built if NO_TOUCHES_BUILT in w]))
    out.append(("Planned slices that touch what a built slice changed",
                planned or ["No planned slice's touches overlap what a built slice changed"]))
    if blind:
        out.append((f"Planned slices with no touches ({len(blind)})", [
            f"{len(blind)} slice(s) {NO_TOUCHES_PLANNED}: " + ", ".join(_name(e, single) for e in blind)]))
    if noted:
        out.append(("Cross-check notes", noted))
    out.append(("Cross-check limits", data["limits"]))
    return out
