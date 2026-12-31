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

**What git does not keep** (1.386.0, slice sc-s16 of phobos-rimworld's list): a build that is not run again must still have what it made.

- "outputs" names what the step makes, ignored files too. It is skipped only while they are byte for byte as its last pass left them, so a
  file cleaned away, or built since from other code by another tool, makes it run.
- "builtInputs" names files it reads that other steps make. They count by their bytes, whoever made them.
- "state" is a command whose answer counts as an input: the versions of programs, or files outside the repository, such as a library an
  update replaces. It runs once in a gate run, from the root, whichever steps name it.

A pattern of the first two that finds nothing, or a state command that fails, never excuses a step: it runs, and is not remembered.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
import time

from .. import cache, child_runs

NAMESPACE = "gate-inputs"
STATE_TIMEOUT = 120       # seconds: a state command only looks


class Known:
    """What one gate run has already looked up, so eighty steps that read the same files do not hash them eighty times. A file is hashed
    again once its size or time differs, and a list of files is taken once for each set of patterns: a file that appears later in the run is
    in the next run's list, whose fingerprint then differs."""

    def __init__(self):
        self._lock, self._answers, self._asked = threading.Lock(), {}, {}

    def answer(self, key, work):
        with self._lock:                  # held a moment only: a slow state command keeps no other lane waiting but one that asks the same
            asked = self._asked.setdefault(key, threading.Lock())
        with asked:
            if key not in self._answers:
                self._answers[key] = work()
            return self._answers[key]

    def digest(self, path):
        now = path.stat()
        return self.answer(("file", str(path), now.st_size, now.st_mtime_ns), lambda: hashlib.sha256(path.read_bytes()).digest())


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


def fingerprint(root, step, git=subprocess.run, known=None, environ=None, runner=child_runs.run):
    """A hash of the step's command, folder and environment, and of each input file's path and bytes; "" when what it reads beyond git
    cannot be told (a built input that is not there, a state command that fails), so that the step runs and is not remembered."""
    known = known or Known()
    whole = hashlib.sha256()
    said = [step.run, step.cwd, sorted(step.env.items()), list(step.inputs)]
    if step.built_inputs or step.outputs or step.state:
        said.append([list(step.built_inputs), list(step.outputs), list(step.state)])
    whole.update(json.dumps(said).encode("utf-8"))
    for name in known.answer(("files", step.inputs), lambda: files(root, step.inputs, git)):
        whole.update(b"\0" + name.encode("utf-8") + b"\0")
        path = Path(root) / name
        if path.is_dir():                 # a submodule, which git lists as one entry: it counts by the commit checked out
            whole.update(b"submodule " + known.answer(("submodule", name), lambda: _checked_out(path, git)).encode("utf-8"))
            continue
        try:
            whole.update(known.digest(path))
        except OSError:
            whole.update(b"missing")      # listed by git, gone from the folder: a change like any other
    if step.built_inputs:
        built = made(root, step.built_inputs, known)
        if not built:
            return ""
        whole.update(b"built " + built.encode("utf-8"))
    if step.state:
        answer = known.answer(("state", step.state), lambda: _state(root, step.state, environ, runner))
        if answer is None:
            return ""
        whole.update(b"state " + answer)
    return whole.hexdigest()


def made(root, patterns, known=None):
    """A hash of the paths and bytes of the files the patterns find on the disk, whatever git makes of them; "" when a pattern finds none."""
    root, known, whole = Path(root), known or Known(), hashlib.sha256()
    for pattern in patterns:
        found = sorted(p for p in root.glob(pattern) if p.is_file())
        if not found:
            return ""
        for path in found:
            try:
                whole.update(b"\0" + path.relative_to(root).as_posix().encode("utf-8") + b"\0" + known.digest(path))
            except OSError:
                return ""
    return whole.hexdigest()


def _state(root, command, environ, runner):
    """What a state command prints, or None when it fails or prints nothing."""
    env = child_runs.without_watcher({**(os.environ if environ is None else environ), "PYTHONIOENCODING": "utf-8"})
    try:
        done = runner(list(command), cwd=root, env=env, capture_output=True, timeout=STATE_TIMEOUT, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return hashlib.sha256(done.stdout).digest() if done.returncode == 0 and (done.stdout or b"").strip() else None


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
            if r.step.outputs:
                remembered[r.step.name]["outputs"] = r.outputs
            changed = True
    if not changed:
        return
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(remembered, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(temporary, path)
