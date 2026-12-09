"""A step's inputs (1.226.0): the files a slow step reads, so the gate runs it again only when one of them changed.

A step may name its inputs as glob patterns relative to the root ("inputs": ["src/**/*.cs", "docs/reference/**"]). Before the step
runs, the gate takes a fingerprint: a hash of each matching file's path and bytes, and of the step's own command, folder and
environment. When the last passing run of that step had the same fingerprint, the step passes without running and says so. A
failed or noted run is never remembered, so a step that failed always runs again.

Files are listed with git where the root is a repository (tracked files, and new ones git does not ignore), so build output such
as obj/ never counts; elsewhere, with the patterns as globs. A submodule is one entry to git, so name its folder itself (not
files inside it): it counts by the commit it has checked out (1.226.2). The fingerprints live in the kit's cache folder, outside the
repository, one file for each repository folder; a clone with none, CI's included, runs every step. `gate --fresh` runs every
step whatever was remembered.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

from .. import cache

NAMESPACE = "gate-inputs"


def files(root, patterns, git=subprocess.run):
    """The files the patterns match under root, relative with forward slashes, sorted."""
    root = Path(root)
    try:
        done = git(["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--",
                    *[f":(glob){p}" for p in patterns]], capture_output=True, check=False)
        if done.returncode == 0 and _is_top(root, git):
            return sorted({p for p in done.stdout.decode("utf-8", "replace").split("\0") if p})
    except (OSError, subprocess.SubprocessError):
        pass
    found = {p.relative_to(root).as_posix() for pattern in patterns for p in root.glob(pattern) if p.is_file()}
    return sorted(found)


def _is_top(root, git):
    done = git(["git", "-C", str(root), "rev-parse", "--show-toplevel"], capture_output=True, check=False)
    if done.returncode != 0:
        return False
    top = done.stdout.decode("utf-8", "replace").strip()
    return bool(top) and os.path.normcase(os.path.realpath(top)) == os.path.normcase(os.path.realpath(root))


def fingerprint(root, step, git=subprocess.run):
    """A hash of the step's command, folder and environment, and of each input file's path and bytes."""
    whole = hashlib.sha256()
    whole.update(json.dumps([step.run, step.cwd, sorted(step.env.items()), list(step.inputs)]).encode("utf-8"))
    for name in files(root, step.inputs, git):
        whole.update(b"\0" + name.encode("utf-8") + b"\0")
        path = Path(root) / name
        if path.is_dir():                 # a submodule, which git lists as one entry: it counts by the commit checked out
            whole.update(b"submodule " + _checked_out(path, git).encode("utf-8"))
            continue
        try:
            whole.update(hashlib.sha256(path.read_bytes()).digest())
        except OSError:
            whole.update(b"missing")      # listed by git, gone from the folder: a change like any other
    return whole.hexdigest()


def _checked_out(folder, git):
    try:
        done = git(["git", "-C", str(folder), "rev-parse", "HEAD"], capture_output=True, check=False)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return done.stdout.decode("utf-8", "replace").strip() if done.returncode == 0 else "unknown"


def state_file(root, environ=None):
    """Where one repository folder's fingerprints are kept: its name and a hash of its full path, so two clones never share."""
    root = Path(root).resolve()
    tag = hashlib.sha256(os.path.normcase(str(root)).encode("utf-8")).hexdigest()[:12]
    return cache.folder(NAMESPACE, environ=environ) / f"{root.name}-{tag}.json"


def load(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save(path, remembered, results):
    """Remember each passing step's fingerprint (results whose fingerprint was taken and that ran and passed)."""
    changed = False
    for r in results:
        if r.fingerprint and r.state == "passed" and not r.unchanged:
            remembered[r.step.name] = {"fingerprint": r.fingerprint, "at": time.strftime("%Y-%m-%d %H:%M", time.localtime())}
            changed = True
    if not changed:
        return
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(remembered, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(temporary, path)
