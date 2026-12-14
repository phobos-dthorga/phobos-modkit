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
"""
from __future__ import annotations

import subprocess

from . import notes
from .project import PublishError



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


def pinned_page(project, mod, version, text):
    """(the page as a candidate sends it, the tag or None). Refuses a picture not committed as it is on disk, and a tag that
    already marks another commit than the one being prepared from."""
    if not enabled(project):
        return text, None
    tag = tag_name(project, mod, version)
    for picture in notes.page_pictures(project, text):
        path = picture["path"]
        if path is None:
            continue
        if _git(project, "ls-files", "--error-unmatch", "--", path, check=False).returncode:
            raise PublishError(f"{mod}: the picture {path} is not committed, so the tag {tag} would not hold it. Commit it first.")
        if _git(project, "diff", "--quiet", "HEAD", "--", path, check=False).returncode:
            raise PublishError(f"{mod}: the picture {path} differs from the committed one, so the page would show the older one. "
                               "Commit it first.")
    head = _git(project, "rev-parse", "HEAD").stdout.strip()
    marked = local_commit(project, tag)
    if marked and marked != head:
        raise PublishError(f"{mod}: the tag {tag} already marks commit {marked[:12]}, and a tag is never moved. Raise the version.")
    base, at = project.layout["imageBase"], project.layout["imageBaseAt"].format(ref=tag)
    return text.replace(base, at), tag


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
    tag, commit = manifest.get("imageTag"), manifest["sourceCommit"]
    if not tag:
        return None
    remote = project.layout.get("imageRemote") or "origin"
    marked = local_commit(project, tag)
    if marked and marked != commit:
        raise PublishError(f"The tag {tag} marks commit {marked[:12]} here, not {commit[:12]} the candidate was prepared from. "
                           "A tag is never moved: raise the version and prepare a fresh candidate.")
    pushed = remote_commit(project, tag, remote)
    if pushed and pushed != commit:
        raise PublishError(f"The tag {tag} on {remote} marks commit {pushed[:12]}, not {commit[:12]}. A tag is never moved: raise the "
                           "version and prepare a fresh candidate.")
    if pushed:
        say(f"Pictures: frozen at the tag {tag}, already on {remote}.")
        return tag
    if not marked:
        _git(project, "tag", "-a", tag, commit, "-m", f"Workshop page pictures for {manifest['mod']} {manifest['version']}")
    _git(project, "push", remote, f"refs/tags/{tag}")
    say(f"Pictures: frozen at the tag {tag}, pushed to {remote}.")
    return tag


