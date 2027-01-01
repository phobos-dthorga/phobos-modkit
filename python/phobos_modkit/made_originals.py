"""Whether the pictures and sounds an AI service made for D'thorga Companion's plugins are on GitHub (1.390.0).

They were paid for, and no run makes the same one again. The Companion's installer leaves them out of its copies since its 0.249.0, as
the owner keeps every original on a branch of its repository (1 Jan 2027: "kept, as a record on GitHub, regardless"). **Nothing checked
that it was done**: this does. It asks no network: a file counts when its very bytes stand on a branch of a GitHub remote as this PC
last saw it.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import re

from .changes import git
from .paths import companion_data
from .repos import github_name

MEDIA = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".wav", ".mp3", ".ogg", ".flac", ".m4a", ".opus"})
# What services answered a job, and what plugins keep. Not a job's `before`: those are files it replaced, kept to be put back.
WHERE = ("jobs/*/answers", "kept")
# A plugin keeps a try as `2-original.png`, and what was cut from it as `2.png`: that can be cut again.
ORIGINAL = re.compile(r"-original$")


def files(environ=None):
    """([original], how many cut from one) among the media in the plugins' own folders."""
    found = [p for where in WHERE for p in sorted((companion_data(environ) / "plugins").glob(f"{where}/**/*"))
             if p.suffix.lower() in MEDIA and p.is_file()]
    whole = {(p.parent, ORIGINAL.sub("", p.stem)) for p in found if ORIGINAL.search(p.stem)}
    originals = [p for p in found if ORIGINAL.search(p.stem) or (p.parent, p.stem) not in whole]
    return originals, len(found) - len(originals)


def _blob(path):
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def pushed(root, wanted):
    """{blob: branch} of the wanted files on a branch of one of this repository's GitHub remotes."""
    there = [line.split()[0] for line in git(root, "cat-file", "--batch-check", stdin="\n".join(wanted) + "\n", check=False).splitlines()
             if line.split()[1:2] == ["blob"]]
    if not there:
        return {}
    found, github = {}, {}
    for ref in git(root, "for-each-ref", "--format=%(refname)", "refs/remotes", check=False).split():
        remote, _, branch = ref.removeprefix("refs/remotes/").partition("/")
        if branch in ("", "HEAD"):
            continue
        if remote not in github:
            github[remote] = github_name(root, remote)
        if github[remote]:
            blobs = {line.split(None, 3)[2] for line in git(root, "ls-tree", "-r", ref, check=False).splitlines()}
            found.update((blob, f"{github[remote]} {branch}") for blob in there if blob in blobs and blob not in found)
    return found


def check(roots, environ=None):
    """How many originals there are, how many of them on GitHub and where, and each that is not."""
    originals, cut = files(environ)
    blobs = {path: _blob(path) for path in originals}
    places = {}
    for root in roots if blobs else ():
        for blob, place in pushed(root, sorted(set(blobs.values()) - set(places))).items():
            places[blob] = place
    data, counts = companion_data(environ), {}
    for path, blob in blobs.items():
        if blob in places:
            counts[places[blob]] = counts.get(places[blob], 0) + 1
    return {"originals": len(originals), "cut": cut, "onGitHub": sum(counts.values()),
            "places": [{"place": p, "files": n} for p, n in sorted(counts.items())],
            "missing": [{"path": p.relative_to(data).as_posix(), "bytes": p.stat().st_size}
                        for p, blob in blobs.items() if blob not in places]}
