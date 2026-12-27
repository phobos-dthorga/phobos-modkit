"""A Workshop page's pictures frozen at a tag of the version uploaded (1.243.0).

The owner's cards of 14 Dec 2026 (D'thorga Companion's Pictures tab, step 3 of its plan): once a mod is public, a page whose
pictures load from the repository's main branch changes the moment a redrawn picture is pushed, before the version it shows is
uploaded. So a project may name a tag per upload, and its pages then point at that tag: "A tag per upload, there's nothing stopping
us from creating these in the future".

Three layout keys turn it on, all three needed:

- imageBase: the address the repository's files are served under on its branch (1.160.0), as the page in the repository writes it;
- imageBaseAt: the same address with {ref} where the branch goes, e.g. https://raw.githubusercontent.com/owner/repo/{ref}/;
- imageTag: the tag's name, from {mod} and {version}, e.g. {mod}-v{version}.

Preparing a candidate writes its page with every imageBase address moved to imageBaseAt at the tag, and refuses when a picture the
page names is not committed as it is on disk, or when the tag already marks another commit. The page in the repository keeps its
branch addresses, so an editor's preview still shows pictures not yet pushed. Uploading creates the tag at the commit the candidate
was prepared from, if it is not there yet, and pushes it before anything reaches Steam; a tag is never moved. imageRemote names the
remote (default origin).

A tag already made for this version, at an earlier commit, is kept and used when every picture the page names is the same there as
now (1.303.0): the tag then shows exactly what the page shows. An upload that Steam refused after its tag was pushed (phobos-rimworld's
Farming 0.22.0, 20 Dec 2026, Steam's result 2) could otherwise never be sent again at that version, though nothing in it had changed.

A picture changed since that tag gets a tag of its own at the same version (1.344.0; the owner's card of 27 Dec 2026, "Teach the kit
page-only uploads"): the version's tag with -page2, then -page3 and so on (page_only.py sends the page alone). The first tag stays
where it is, so a page's pictures never need a new version of the mod. The candidate's manifest names the tag's commit as
"imageCommit".
"""
from __future__ import annotations

import subprocess

from . import notes
from .project import PublishError

PAGE_TAG = "-page"      # with a number from 2, after a version's own tag: its page's pictures, changed since (1.344.0)


def _git(project, *args, check=True):
    done = subprocess.run(["git", *args], cwd=project.root, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and done.returncode:
        raise PublishError(f"git {args[0]} failed: {(done.stderr or done.stdout).strip() or done.returncode}")
    return done


def enabled(project):
    layout = project.layout
    return bool(layout.get("imageBase") and layout.get("imageBaseAt") and layout.get("imageTag"))


def tag_name(project, mod, version):
    """The tag a mod's version freezes its pictures at, after git's own check of the name."""
    name = project.layout["imageTag"].format(mod=mod, version=version)
    if "{ref}" not in project.layout["imageBaseAt"]:
        raise PublishError('layout "imageBaseAt" needs {ref} where the branch goes in the address')
    if _git(project, "check-ref-format", f"refs/tags/{name}", check=False).returncode:
        raise PublishError(f'layout "imageTag" makes {name!r}, which git does not take as a tag name')
    return name


def local_commit(project, tag):
    """The commit a tag marks in this clone, or None when it has none."""
    done = _git(project, "rev-parse", "-q", "--verify", f"refs/tags/{tag}^{{commit}}", check=False)
    return done.stdout.strip() or None


def made(project, first):
    """[(number, tag, commit)] of a version's tags in this clone, newest first: 1 for the version's own, 2 and up for its page tags."""
    done = _git(project, "for-each-ref", "--format=%(refname:strip=2)%09%(objectname)%09%(*objectname)", f"refs/tags/{first}",
                f"refs/tags/{first}{PAGE_TAG}*", check=False)
    found = []
    for line in done.stdout.splitlines():
        name, _, commits = line.partition("\t")
        own, _, marked = commits.partition("\t")     # an annotated tag's own object, then the commit it marks
        number = name[len(first) + len(PAGE_TAG):]
        if name == first:
            found.append((1, name, marked or own))
        elif number.isdigit() and str(int(number)) == number and int(number) > 1:
            found.append((int(number), name, marked or own))
    return sorted(found, reverse=True)


def choose(project, mod, version, paths, commit="HEAD"):
    """(tag, the commit it marks or None): the tag a page naming these pictures is sent with. The version's newest tag that shows
    every one of them as commit does; with none made yet the version's own; else the next page tag, still to be made (1.344.0)."""
    first = tag_name(project, mod, version)
    tags = made(project, first)
    if not tags:
        return first, None
    now = blobs(project, commit, paths)
    for _, tag, marked in tags:
        if not differing(now, blobs(project, marked, paths), paths):
            return tag, marked
    return f"{first}{PAGE_TAG}{tags[0][0] + 1}", None


def blobs(project, commit, paths):
    """{path: its content's git hash} for the paths a commit holds; None when git cannot read the commit."""
    if not paths:
        return {}
    done = _git(project, "ls-tree", "-r", "-z", commit, "--", *sorted(set(paths)), check=False)
    if done.returncode:
        return None
    return {path: about.split()[2] for about, _, path in (row.partition("\t") for row in done.stdout.split("\0") if row)}


def differing(now, then, paths):
    """The paths that differ between two blobs() answers, or are missing from either."""
    if now is None or then is None:
        return sorted(set(paths))
    return sorted({p for p in paths if p not in now or now[p] != then.get(p)})


def changed_pictures(project, earlier, later, paths):
    """The pictures among paths that differ between two commits, or are missing at either (1.303.0)."""
    return differing(blobs(project, later, paths), blobs(project, earlier, paths), paths) if paths else []


def picture_paths(project, text):
    """The repository files a page's pictures are served from, in order."""
    return [picture["path"] for picture in notes.page_pictures(project, text) if picture["path"] is not None]


def not_committed(project, paths):
    """(path, why) of the first path git does not hold as it is on disk, or None."""
    if not paths:
        return None
    listed = _git(project, "ls-files", "-z", "--", *paths, check=False)
    held = set(listed.stdout.split("\0")) if not listed.returncode else set()
    changed = set(_git(project, "diff", "--name-only", "--no-renames", "-z", "HEAD", "--", *paths).stdout.split("\0"))
    for path in paths:
        if path not in held:
            return path, "is not committed"
        if path in changed:
            return path, "differs from the committed one"
    return None


def pinned_page(project, mod, version, text):
    """(the page as an upload sends it, the tag or None). Refuses a picture not committed as it is on disk; the tag is choose()'s, so
    one that already marks another commit is never moved."""
    if not enabled(project):
        return text, None
    paths = picture_paths(project, text)
    problem = not_committed(project, paths)
    if problem:
        path, why = problem
        raise PublishError(f"{mod}: the picture {path} {why}, so the tag its page is sent with would not show it as it is now. "
                           "Commit it first.")
    return notes.sent_text(project, mod, version, text, choose(project, mod, version, paths)[0])


def image_commit(project, tag):
    """The commit a candidate's tag stands at: the tag's own when it is already made, else HEAD's (1.303.0)."""
    return local_commit(project, tag) if tag else None


def remote_commit(project, tag, remote):
    """The commit a tag marks on the remote, or None when the remote has no such tag."""
    done = _git(project, "ls-remote", "--tags", remote, f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}")
    found = {}
    for line in done.stdout.splitlines():
        sha, _, ref = line.partition("\t")
        found[ref.strip()] = sha.strip()
    return found.get(f"refs/tags/{tag}^{{}}") or found.get(f"refs/tags/{tag}")


def ensure(project, manifest, say=print):
    """Before an upload sends anything: the candidate's tag, at the commit it was prepared from, on the remote. Creates and pushes
    it when it is missing, says so when it is there already, and refuses when either copy marks another commit."""
    tag = manifest.get("imageTag")
    commit = manifest.get("imageCommit") or manifest["sourceCommit"]   # 1.303.0: a tag kept from an earlier commit
    if not tag:
        return None
    remote = project.layout.get("imageRemote") or "origin"
    marked = local_commit(project, tag)
    if marked and marked != commit:
        raise PublishError(f"The tag {tag} marks commit {marked[:12]} here, not {commit[:12]} the candidate was prepared from. "
                           "A tag is never moved: prepare a fresh candidate, which takes a tag of its own.")
    pushed = remote_commit(project, tag, remote)
    if pushed and pushed != commit:
        raise PublishError(f"The tag {tag} on {remote} marks commit {pushed[:12]}, not {commit[:12]}. A tag is never moved: run "
                           f"git fetch {remote} --tags, then prepare a fresh candidate, which takes a tag of its own.")
    if pushed:
        say(f"Pictures: frozen at the tag {tag}, already on {remote}.")
        return tag
    if not marked:
        _git(project, "tag", "-a", tag, commit, "-m", f"Workshop page pictures for {manifest['mod']} {manifest['version']}")
    _git(project, "push", remote, f"refs/tags/{tag}")
    say(f"Pictures: frozen at the tag {tag}, pushed to {remote}.")
    return tag


