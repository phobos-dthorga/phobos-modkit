"""An upload's records committed and pushed by the upload itself (1.257.0).

The owner, 15 Dec 2026 ("make uploads commit their own records automatically"): two rounds of uploads in a row left the catalogue's
new uploaded versions uncommitted on the owner's disk, while the pictures' tags (image_tags.py) were already on the remote. So a
catalogue whose layout sets "commitRecords": true has each upload, update run and batch commit what it recorded, and push it.

What is committed, and only that, by name (git commit -- PATH...), so another session's work in a shared tree is never swept up:

- the catalogue;
- the files the game's adapter wrote for a new item ID (stage.record_item_id);
- the mods' generated release notes (layout "releases") that the run wrote.

Each only when the run changed it: the repository's uncommitted paths are noted before the run starts, and a path already
uncommitted then is left alone. When the catalogue itself already had uncommitted changes, they go in too only when they are
upload records and nothing else (record_shape.py; 1.301.0: an earlier upload's record the guard had refused), and the message
names them; any other change stops the commit, because it would carry someone else's edit with the upload's.

The repository's own commit guard judges the commit (never --no-verify). It lets a commit of the catalogue alone through when the
change is upload records only (1.301.0, the owner's choice of 22 Dec 2026), since an upload writes its record after any gate run;
so when the guard refuses the catalogue with other files (a new item's files, release notes), the catalogue is committed alone and
the rest are named. A refused commit or a refused push never undoes the upload, which Steam already has: what was not done is
said, on a line starting "Warning:", so the owner or a session can finish it.
"""
from __future__ import annotations

import subprocess

from . import record_shape

COMMIT_SECONDS = 1800   # the longest a commit, with its repository's commit guard, is waited for (agent default)
PUSH_SECONDS = 300      # the longest a push is waited for (agent default)


def _git(project, *args, timeout=120):
    return subprocess.run(["git", *args], cwd=project.root, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def enabled(project):
    return bool(project.layout.get("commitRecords"))


def dirty(project):
    """The repository's uncommitted paths, staged, changed or untracked, as git names them (forward slashes)."""
    done = _git(project, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    if done.returncode:
        raise OSError((done.stderr or done.stdout).strip() or f"git status exited {done.returncode}")
    paths, fields = set(), done.stdout.split("\0")
    index = 0
    while index < len(fields):
        entry = fields[index]
        index += 1
        if len(entry) < 4:
            continue
        paths.add(entry[3:])
        if entry[0] in "RC":          # a rename or copy: its old path follows
            paths.add(fields[index])
            index += 1
    return paths


def snapshot(project, say=print):
    """Before a run: its starting state, for commit(). None when the catalogue does not ask for it, or git cannot say."""
    if not enabled(project):
        return None
    try:
        return dirty(project)
    except (OSError, subprocess.SubprocessError) as error:
        say(f"Warning: the upload's record will not be committed by itself: git status failed ({error}).")
        return None


def suffix(project):
    """The words after "recorded in FILE" when the owner must still commit it themself."""
    return "" if enabled(project) else " (commit it)"


def _ours(project, path, mods, extra):
    catalogue = project.rel(project.catalogue_path)
    if path == catalogue or path in extra:
        return True
    for mod in mods:
        releases = (project.layout.get("releases") or "").format(mod=mod).strip("/")
        if releases and path.startswith(releases + "/"):
            return True
    return False


def _tail(done):
    text = (done.stderr or done.stdout or "").strip().splitlines()
    return " ".join(text[-3:]) if text else f"exit code {done.returncode}"


def _records_since_head(project, catalogue):
    """The upload records the catalogue on disk holds beyond the committed one, when they are all it changes (record_shape)."""
    head = _git(project, "cat-file", "blob", f"HEAD:{catalogue}")
    if head.returncode:
        return None
    try:
        text = project.catalogue_path.read_text(encoding="utf-8")
    except OSError:
        return None
    return record_shape.records_only(head.stdout, text)


def _commit_paths(project, paths, message):
    """git add and commit of paths alone, by name. (done, the words of a refusal)."""
    added = _git(project, "add", "--", *paths)
    if added.returncode:
        return False, f"git add failed ({_tail(added)})"
    done = _git(project, "commit", "-q", "-m", message, "--", *paths, timeout=COMMIT_SECONDS)
    if done.returncode:
        _git(project, "reset", "-q", "--", *paths)    # back as the run left them: changed, not staged
        return False, f"the commit was refused ({_tail(done)})"
    return True, ""


def commit(project, before, uploads, date, say=print, extra=()):
    """After a run: commit and push what it recorded. uploads is [(mod, version, visibility)] in order; before is snapshot()'s
    answer. Returns the commit's hash, or None when nothing was committed. Never raises: the upload has already happened.

    Every line that says something was not done starts "Warning:", so a program showing the run marks it (1.301.0)."""
    if before is None or not uploads:
        return None
    catalogue = project.rel(project.catalogue_path)
    extra = {str(p).replace("\\", "/") for p in extra}
    mods = [mod for mod, _, _ in uploads]
    try:
        records = _records_since_head(project, catalogue)
        if catalogue in before and not records:
            say(f"Warning: not committed: {catalogue} already had uncommitted changes before the upload that are not upload "
                "records, and a commit would carry them too. Commit it yourself once those are sorted.")
            return None
        paths = sorted(p for p in dirty(project) - before if _ours(project, p, mods, extra))
        if catalogue in before:
            paths = sorted({*paths, catalogue})    # 1.301.0: an earlier upload's record, left behind, goes in with this one
        if not paths:
            return None
        branch = _git(project, "symbolic-ref", "--short", "-q", "HEAD").stdout.strip()
        if not branch:
            say(f"Warning: not committed: the repository is not on a branch. Commit {', '.join(paths)} yourself.")
            return None
        words = ", ".join(f"{mod} {version} ({visibility})" for mod, version, visibility in uploads)
        message = f"Record the Workshop uploads of {date}: {words}"
        ran = {(mod, version) for mod, version, _ in uploads}
        earlier = [r for r in records or () if (r[0], r[1]) not in ran]
        if earlier:
            message += f"; and earlier uploads left uncommitted: {record_shape.words(earlier)}"
        say("Committing the upload's record (the repository's commit guard checks it first)…")
        done, why = _commit_paths(project, paths, message)
        if not done and paths != [catalogue] and catalogue in paths and records:
            # 1.301.0: the guard lets a commit of upload records alone through; the other files wait for a gate.
            rest = [p for p in paths if p != catalogue]
            done, why = _commit_paths(project, [catalogue], message)
            if done:
                say(f"Warning: committed the catalogue alone; {', '.join(rest)} stay changed. Commit them yourself once the "
                    "repository's gate passes.")
                paths = [catalogue]
        if not done:
            say(f"Warning: not committed: {why}. {', '.join(paths)} stay changed; commit them yourself once the repository's "
                "gate passes.")
            return None
        head = _git(project, "rev-parse", "HEAD").stdout.strip()
        say(f"Committed the upload's record as {head[:9]}: {', '.join(paths)}.")
        remote = project.layout.get("imageRemote") or "origin"
        pushed = _git(project, "push", "-q", remote, branch, timeout=PUSH_SECONDS)
        if pushed.returncode:
            say(f"Warning: not pushed: git push to {remote} was refused ({_tail(pushed)}). The commit is kept here; the next "
                "push carries it.")
        else:
            say(f"Pushed it to {remote} {branch}.")
        return head
    except (OSError, subprocess.SubprocessError) as error:
        say(f"Warning: not committed: git did not answer ({error}). Commit {catalogue} yourself.")
        return None
