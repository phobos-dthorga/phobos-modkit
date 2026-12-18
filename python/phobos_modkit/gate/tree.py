"""The files a check reads: the working tree as it stands, or what the commit being made would hold (1.235.0).

A check that asks whether a file exists, or reads one, gives its answer about the working tree. On a shared tree that can differ
from the commit: a link to a picture nobody staged passes on the PC and fails on CI, once the commit is all CI has (9 of
phobos-rimworld's 15 CI failures, 7-12 Dec 2026). A check written against a Tree gives the same answer about either:

    from phobos_modkit.gate import tree
    files = tree.at(root)          # the working tree, or what is staged when the commit guard asks (PHOBOS_TREE=staged)
    for name in files.glob("docs/**/*.md"):
        text = files.read_text(name)

The commit guard (`gate --verify-staged`) runs the steps marked "atCommit" with PHOBOS_TREE=staged when the commit leaves out a
file the passing run saw, or HEAD moved since it ran (runner.py, cli.py). The staged tree is read from git's index, by its
GIT_INDEX_FILE when a hook gives one, so `git commit <paths>` is read as it will commit. Game-free.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess

ENV = "PHOBOS_TREE"
STAGED = "staged"
SUBMODULE = "160000"


class TreeError(RuntimeError):
    pass


def compile_glob(pattern):
    """A compiled glob for forward-slash paths: ** crosses folders, * and ? stay inside one."""
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out) + r"\Z")


def _git_env(environ, root):
    """The hook's git variables made absolute against the repository's top folder, for a step that runs in another folder."""
    env = dict(environ)
    for name in ("GIT_INDEX_FILE", "GIT_DIR"):
        value = env.get(name)
        if value and not os.path.isabs(value):
            env[name] = str((Path(root) / value).resolve())
    return env


def staged_environ(environ, root):
    """The environment a step run on what is staged gets: PHOBOS_TREE=staged, and the hook's git variables made absolute."""
    env = _git_env(environ, root)
    env[ENV] = STAGED
    return env


class Tree:
    """Paths are relative to the root, with forward slashes."""

    kind = ""

    def __init__(self, root, environ=None):
        self.root = Path(root).resolve()
        self.environ = os.environ if environ is None else environ
        self._files = None
        self._folders = None
        self._set = None

    def _git(self, *args, data=None):
        try:
            done = subprocess.run(["git", "-C", str(self.root), "-c", "core.quotepath=false", *args], input=data,
                                  capture_output=True, check=False, env=_git_env(self.environ, self.root))
        except OSError as failed:
            raise TreeError(f"git could not be started: {failed}") from failed
        if done.returncode != 0:
            raise TreeError(f"git {args[0]} failed: {done.stderr.decode('utf-8', 'replace').strip()[:300]}")
        return done.stdout

    def _listed(self):
        raise NotImplementedError

    def files(self):
        """Every file, sorted."""
        if self._files is None:
            self._files = sorted(self._listed())
        return self._files

    def _submodules(self):
        """The index's submodules: each is a folder of this tree, holding a repository of its own."""
        found = []
        for entry in self._git("ls-files", "-s", "-z").decode("utf-8", "replace").split("\0"):
            info, _, name = entry.partition("\t")
            if info.startswith(SUBMODULE + " "):
                found.append(name)
        return found

    def folders(self):
        """Every folder that holds a file, and every submodule."""
        if self._folders is None:
            found = set()
            for name in [*self.files(), *(s + "/" for s in self._submodules())]:
                parts = name.split("/")[:-1]
                for end in range(1, len(parts) + 1):
                    found.add("/".join(parts[:end]))
            self._folders = found
        return self._folders

    def is_file(self, name):
        raise NotImplementedError

    def exists(self, name):
        """A file or a folder that holds one; "" and "." are the root."""
        name = name.strip("/")
        return name in ("", ".") or self.is_file(name) or name in self.folders()

    def glob(self, *patterns):
        compiled = [compile_glob(p) for p in patterns]
        return [name for name in self.files() if any(c.match(name) for c in compiled)]

    def read_bytes(self, name):
        raise NotImplementedError

    def read_text(self, name, encoding="utf-8"):
        return self.read_bytes(name).decode(encoding)


class Disk(Tree):
    """The working tree: files git tracks or would track (not ignored), as they are on disk."""

    kind = "disk"

    def _listed(self):
        raw = self._git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
        names = {item for item in raw.decode("utf-8", "replace").split("\0") if item}
        return [name for name in names if (self.root / name).is_file()]

    def is_file(self, name):
        if self._set is None:
            self._set = set(self.files())
        return name in self._set

    def _submodules(self):
        return [name for name in super()._submodules() if (self.root / name).is_dir()]

    def read_bytes(self, name):
        return (self.root / name).read_bytes()


class Staged(Tree):
    """What the commit being made would hold: git's index, read without touching the working tree."""

    kind = STAGED

    def __init__(self, root, environ=None):
        super().__init__(root, environ)
        self._blobs = {}
        self._read = {}

    def _listed(self):
        for entry in self._git("ls-files", "-s", "-z").decode("utf-8", "replace").split("\0"):
            if not entry:
                continue
            info, _, name = entry.partition("\t")
            mode, blob = info.split(" ")[:2]
            if mode != SUBMODULE:
                self._blobs[name] = blob
        return list(self._blobs)

    def is_file(self, name):
        self.files()
        return name in self._blobs

    def prefetch(self, names):
        """Read these files from the index in one git process (read_bytes does it one at a time otherwise)."""
        self.files()
        wanted = [n for n in dict.fromkeys(names) if n in self._blobs and n not in self._read]
        if not wanted:
            return
        out = self._git("cat-file", "--batch", data=("\n".join(self._blobs[n] for n in wanted) + "\n").encode())
        at = 0
        for name in wanted:
            end = out.index(b"\n", at)
            header = out[at:end].split()
            if len(header) < 3:
                raise TreeError(f"git cat-file gave no content for {name}")
            size = int(header[2])
            self._read[name] = out[end + 1:end + 1 + size]
            at = end + 1 + size + 1

    def read_bytes(self, name):
        if name not in self._read:
            if not self.is_file(name):
                raise FileNotFoundError(f"{name} is not staged")
            self.prefetch([name])
        return self._read[name]


def at(root, environ=None):
    """The tree a check should read: what is staged when the commit guard asks (PHOBOS_TREE=staged), the working tree otherwise."""
    environ = os.environ if environ is None else environ
    return (Staged if environ.get(ENV) == STAGED else Disk)(root, environ)


def one_text(root, name, environ=None, encoding="utf-8"):
    """(one file's text as a check should read it, the tree's kind), or (None, kind) when the tree has no such file (1.281.0). The
    working tree is read straight from disk, so a check of one file needs no git outside the commit guard."""
    environ = os.environ if environ is None else environ
    if environ.get(ENV) == STAGED:
        staged = Staged(root, environ)
        return (staged.read_text(name, encoding) if staged.is_file(name) else None), STAGED
    path = Path(root) / name
    return (path.read_text(encoding=encoding) if path.is_file() else None), Disk.kind
