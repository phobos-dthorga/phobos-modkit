"""Release notes: each changelog entry as a Steam change note, generated beside the Workshop page and checked.

A mod's page must name its title and current version, state its publication status and stay under the page budget;
its current version needs a dated entry. Generated files are written only with write=True, and every input is compared
again before and after writing. A file no entry explains is reported, never deleted, unless it is a draft this module wrote
and Git ignores (leftover), whose version the changelog no longer has.
"""
from __future__ import annotations

import hashlib
import re
import subprocess

from ...files import atomic_write, inside, sha256
from ...release.changelog import ChangelogError, parse
from .. import bbcode
from .project import PublishError

STATUS_LINE = "[b]Publication status:[/b] "
LEFTOVER = "leftover: no changelog entry"
DRAFT_NOTE = re.compile(r"\[h1\][^\n]+ (?P<version>[^\s\[]+)\[/h1\]\n\[b\]Draft - not published \| \d{4}-\d{2}-\d{2}\[/b\]\n\n")


def note_text(title, release):
    """One version's change note."""
    status = "Draft - not published" if release.status == "Draft" else "Released"
    text = f"[h1]{title} {release.version}[/h1]\n[b]{status} | {release.date}[/b]\n\n{bbcode.render(release.body)}\n"
    bbcode.validate(text)
    return text


def fingerprint(text):
    """Sixteen letters and digits that stand for a page's text, whatever its line endings."""
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()[:16]


def sent_text(project, mod, version, text, tag=None):
    """(the page as an upload sends it, the pictures' tag or None): with the layout's imageBaseAt and imageTag (1.243.0), every
    imageBase address moved to the tag it is sent with (image_tags.choose, unless named). The one place the moved page is made, so
    its size is checked as sent."""
    from . import image_tags      # here, not at the top: it reads the page's pictures from this module
    if not image_tags.enabled(project):
        return text, None
    tag = tag or image_tags.choose(project, mod, version, image_tags.picture_paths(project, text))[0]
    return text.replace(project.layout["imageBase"], project.layout["imageBaseAt"].format(ref=tag)), tag


def page_problems(project, mod, title, version, text):
    """Every problem with a Workshop page, in words, so an editor can show them all at once (1.99.0)."""
    rules, problems = project.layout["pageRules"], []
    try:
        bbcode.validate(text, pictures=True)
    except ValueError as error:
        problems.append(str(error))
    # 1.160.0: a picture served from the project's own repository (layout "imageBase", the address its files are served under) must be a
    # committed file there, so a page never points at a picture that is not in the repository.
    base = project.layout.get("imageBase")
    if base:
        for address in bbcode.images(text):
            if address.startswith(base) and not (project.root / address[len(base):]).is_file():
                problems.append(f"the picture {address[len(base):]} is not in the repository")
    if '"' in text or "\\" in text:
        problems.append("the page must not contain ASCII double quotes or backslashes; use typographic quotes")
    sent, tag = sent_text(project, mod, version, text)
    size, budget = len(sent.encode("utf-8")), project.layout["pageMaxBytes"]
    if size > budget:
        # 1.243.1: measured as sent, its pictures' addresses at their tag, which is longer than the branch's name.
        problems.append(f"the page is {size} UTF-8 bytes" + (f" as sent, with its pictures at the tag {tag}" if tag else "")
                        + f"; Steam takes under 8,000 and this project's budget is {budget}")
    if rules.get("version") and text.splitlines().count(f"[b]Version:[/b] {version}") != 1:
        problems.append(f"the page needs one line reading [b]Version:[/b] {version}")
    if rules.get("title") and f"[h1]{title}[/h1]" not in text:
        problems.append(f"the page needs the heading [h1]{title}[/h1]")
    if rules.get("status") and not any(line.startswith(STATUS_LINE) and len(line) > len(STATUS_LINE)
                                       for line in text.splitlines()):
        problems.append(f"the page needs a line starting {STATUS_LINE}")
    return problems


PICTURE_KINDS = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp"})


def page_pictures(project, text):
    """Each picture on a page, in order, with the repository file it is served from, or None (1.233.0, for a preview that shows a
    page's own pictures without fetching anything): only an address under the layout's imageBase whose file is a picture by its
    name and lies inside the repository, so a program may hand over the listed file and nothing else."""
    base = project.layout.get("imageBase")
    root = project.root.resolve()
    found = []
    for address in bbcode.images(text):
        path = None
        if base and address.startswith(base):
            candidate = (project.root / address[len(base):]).resolve()
            if candidate.is_relative_to(root) and candidate.suffix.lower() in PICTURE_KINDS and candidate.is_file():
                path = candidate.relative_to(root).as_posix()
        found.append({"address": address, "path": path})
    return found


def check_page(project, mod, title, version, text):
    problems = page_problems(project, mod, title, version, text)
    if problems:
        raise PublishError(f"{mod}: {problems[0]}")


def read(path):
    return path.read_bytes()


def checked_releases(text, where):
    """The changelog's releases after checking that every entry renders; errors name the file and version."""
    try:
        releases = parse(text)
    except ChangelogError as error:
        raise PublishError(f"{where}: {error}") from None
    for release in releases.values():
        try:
            bbcode.render(release.body)
        except bbcode.BBCodeError as error:
            raise PublishError(f"{where}: {release.version}: {error}") from None
    return releases


def leftover(project, path):
    """Whether a note no changelog entry explains is only a leftover (1.179.1): a draft as this module writes them, which Git
    ignores. A draft version renumbered after its note was written leaves one, and it must not stop the mod's next upload."""
    if not (head := DRAFT_NOTE.match(read(path).decode("utf-8", "replace"))) or head["version"] != path.stem:
        return False
    return subprocess.run(["git", "check-ignore", "-q", "--", project.rel(path)], cwd=project.root,
                          capture_output=True).returncode == 0


def plan(project, mods=None, version=None):
    """(inputs, outputs): {path: bytes read} and {path: (bytes now or None, bytes generated, or None for a leftover to clear)}."""
    names = project.select(mods, default=sorted(project.mods))
    if version and len(names) != 1:
        raise PublishError("--version needs exactly one mod")
    inputs, outputs = {}, {}
    for name in names:
        info = project.info(name)
        changelog, page = project.path("changelog", name), project.path("page", name)
        for path in (changelog, page):
            if not path.is_file():
                raise PublishError(f"{name}: missing {project.rel(path)}")
            inputs[path] = read(path)
        releases = checked_releases(inputs[changelog].decode("utf-8-sig"), f"{name}: {project.rel(changelog)}")
        if info.version not in releases:
            raise PublishError(f"{name}: current version {info.version} needs a dated Draft or Released changelog entry")
        check_page(project, name, info.title, info.version, inputs[page].decode("utf-8-sig"))
        if version and version not in releases:
            raise PublishError(f"{name}: no changelog entry for {version}")
        folder = project.path("releases", name)
        for release_version in [version] if version else list(releases):
            path = inside(project.root, folder / f"{release_version}.bbcode")
            before = path.read_bytes() if path.exists() else None
            outputs[path] = (before, note_text(info.title, releases[release_version]).encode("utf-8"))
        if not version and folder.is_dir():
            extras = sorted(p for p in folder.glob("*.bbcode") if p.name not in {v + ".bbcode" for v in releases})
            unexplained = [p.name for p in extras if not leftover(project, p)]
            if unexplained:
                raise PublishError(f"{name}: release files with no changelog entry: {', '.join(unexplained)}")
            outputs.update({inside(project.root, p): (p.read_bytes(), None) for p in extras})
    return inputs, outputs


def changed_records(project, paths):
    """Mods whose content changed without both a changelog and a page edit."""
    changed, problems = set(paths), []
    for mod in sorted(project.mods):
        changelog = project.rel(project.path("changelog", mod))
        page = project.rel(project.path("page", mod))
        scopes = [s.format(mod=mod) for s in project.layout["scope"]]
        touched = [p for p in changed if p.startswith(tuple(scopes)) and p not in (changelog, page)]
        missing = sorted({changelog, page} - changed)
        if touched and missing:
            problems.append(f"{mod}: changed content needs changelog and page edits in the same change; missing "
                            + ", ".join(missing))
    if problems:
        raise PublishError("; ".join(problems))


def check_scope(project, base):
    """Every file changed since the commit base (committed, uncommitted or new) against changed_records."""
    result = subprocess.run(["git", "rev-parse", "--verify", "--end-of-options", base + "^{commit}"],
                            cwd=project.root, capture_output=True, text=True)
    if result.returncode:
        raise PublishError("--base must name a Git commit")
    changed = project.git("diff", "--name-only", "-z", result.stdout.strip(), "--").decode().split("\0")
    untracked = project.git("ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")
    changed_records(project, [p for p in changed + untracked if p])


def run(project, mods=None, version=None, write=False, base=None):
    """(state, rows): state is valid, stale (generated files differ), written or nothing; rows describe files."""
    if base:
        check_scope(project, base)
    inputs, outputs = plan(project, mods, version)
    changes = {path: pair for path, pair in outputs.items() if pair[0] != pair[1]}
    if write and changes:
        for path, data in inputs.items():
            if read(inside(project.root, path)) != data:
                raise PublishError(f"Changed while checking: {project.rel(path)}")
        for path, (before, _) in outputs.items():
            if (path.read_bytes() if path.exists() else None) != before:
                raise PublishError(f"Changed while checking: {project.rel(path)}")
        for path, (_, data) in changes.items():
            if data is None:
                inside(project.root, path).unlink()
            else:
                atomic_write(inside(project.root, path), data)
        for path, data in inputs.items():
            if read(path) != data:
                raise PublishError(f"Source changed while writing: {project.rel(path)}; run again before publishing")
        if any(before != after for before, after in plan(project, mods, version)[1].values()):
            raise PublishError("Read-back failed; check again before publishing")
    state = "written" if write and changes else "stale" if changes else "valid"
    rows = [(project.rel(path), LEFTOVER, "") if data is None else (project.rel(path), sha256(data)[:12], data.decode("utf-8"))
            for path, (_, data) in changes.items()]
    return state, sum(data is not None for _, data in outputs.values()), rows
