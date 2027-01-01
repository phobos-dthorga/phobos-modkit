"""What the tests of `land` share: a throwaway repository with a main of its own, a second machine that pushes to it, and a gate that is a line of
Python."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import support
from phobos_modkit import checkout_state, claims, landing

ME, OTHER = "me", "other"
SEEN = claims._now().isoformat(timespec="seconds")              # one time for all: of two sessions of one process, the one seen later is the one that runs
LONG = "docs/" + "/".join(["a folder with quite a long name"] * 3) + "/page.md"
LIST = "# List\n\n| Row | What |\n| --- | --- |\n"


def changelog(*versions, **words):
    return "# Changelog\n\n" + "".join(f"## [{v}] - 2026-12-01\n\n- {words.get(f'v{v[0]}', 'As it was')}.\n\n" for v in versions)


def rows(*numbers, **changed):
    return LIST + "".join(f"| {n} | {changed.get(f'r{n}', 'as it was')} |\n" for n in numbers)


class LandingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.repo, self.second = self.base / "phobos-example", self.base / "second"
        self.board = self.base / "companion" / "claims.json"
        self.board.parent.mkdir()
        self.environ = {**support.isolated_environ(self.base), "PHOBOS_CLAIMS": str(self.board), "PHOBOS_CLEAN_COPIES": str(self.base / "copies"),
                        "PHOBOS_COMPANION_GAMES": str(self.base / "none.json"), "PATH": os.environ["PATH"],
                        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""), "CLAUDE_CODE_SESSION_ID": "s-me", "CLAUDE_PID": str(os.getpid())}
        settings = self.base / "gitconfig"
        settings.write_text("[user]\nname = t\nemail = t@example.invalid\n[core]\nhooksPath =\n[protocol \"file\"]\nallow = always\n", encoding="utf-8")
        for name, value in (("GIT_CONFIG_GLOBAL", str(settings)), ("GIT_CONFIG_NOSYSTEM", "1")):
            self.patched(mock.patch.dict(os.environ, {name: value}))
            self.environ[name] = value
        self.git(self.base, "init", "-q", "--bare", "-b", "main", "origin.git")
        self.git(self.base, "init", "-q", "-b", "main", str(self.repo))
        self.config = {"gate": {"run": ["{python}", "gate.py"]}, "items": [
            {"path": "list.md", "start": r"\| (\d+) \|", "order": "up"},
            {"path": "CHANGELOG.md", "start": r"## \[(\d+\.\d+\.\d+)\]", "until": r"## \[", "order": "down"}],
                       "versions": [{"path": "README.md", "line": r"^Version (\d+\.\d+\.\d+), built .*$"}]}
        self.write("config/landing.json", json.dumps(self.config))
        self.write("gate.py", "import pathlib, sys\nsys.exit('# A check failed' if 'BROKEN' in pathlib.Path('a.txt').read_text() else 0)\n")
        for file, text in (("a.txt", "one\n"), ("b.txt", "one\n"), ("gone.txt", "one\n"), (LONG, "one\n"), ("list.md", rows(1, 2)), ("CHANGELOG.md", changelog("1.0.0")),
                           ("README.md", "# A\n\nVersion 0.1.0, built 1 December.\n\nWords.\n"), (".gitattributes", "* text=auto eol=lf\n")):
            self.write(file, text)
        self.git(self.repo, "add", ".")
        self.git(self.repo, "commit", "-q", "-m", "first")
        self.git(self.repo, "remote", "add", "origin", str(self.base / "origin.git"))
        self.git(self.repo, "push", "-q", "-u", "origin", "main")
        self.git(self.base, "clone", "-q", str(self.base / "origin.git"), str(self.second))
        self.message = self.base / "message.txt"
        self.message.write_text("My work\n\nIts second paragraph.\n", encoding="utf-8")
        self.at_gate = []                                       # what happens while each gate runs, one for each
        real = landing.run_step

        def step(landed, wanted, folder, output):
            if output == "gate.txt" and self.at_gate:
                self.at_gate.pop(0)()
            return real(landed, wanted, folder, output)
        self.patched(mock.patch.object(landing, "run_step", step))
        self.patched(mock.patch.object(landing, "_in_the_line", lambda landed, args, environ: landing.go(landed.data["id"], environ)))

    def patched(self, patch):
        patch.start()
        self.addCleanup(patch.stop)

    def git(self, folder, *words):
        return subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "core.longpaths=true", "-C", str(folder), *words], check=True,
                              capture_output=True, text=True, encoding="utf-8").stdout

    def write(self, file, text, folder=None):
        path = (folder or self.repo) / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def read(self, file, folder=None):
        return ((folder or self.repo) / file).read_text(encoding="utf-8")

    def note(self, file, who, folder=None):
        """What the owner's hook writes down when a session edits a file."""
        path = checkout_state.notes_folder(self.board) / f"s-{who}.jsonl"
        path.parent.mkdir(exist_ok=True)
        with open(path, "a", encoding="utf-8") as out:
            at = claims._now().isoformat(timespec="seconds")
            session = {"program": "claude-code", "id": f"s-{who}", "pid": os.getpid(), "seen": SEEN}
            out.write(json.dumps({"path": str((folder or self.repo) / file), "session": session, "at": at}) + "\n")

    def edit(self, file, text, who=ME):
        if text is None:
            (self.repo / file).unlink()
        else:
            self.write(file, text)
        self.note(file, who)

    def theirs(self):
        """Another session's unfinished file, so a landing takes the clean copy."""
        self.edit("b.txt", "theirs\n", OTHER)

    def main_gets(self, file, text, words="another's work"):
        """Another machine's push."""
        self.git(self.second, "pull", "-q", "--ff-only")
        self.write(file, text, self.second)
        self.git(self.second, "add", "-A")
        self.git(self.second, "commit", "-q", "-m", words)
        self.git(self.second, "push", "-q", "origin", "main")

    def land(self, *words):
        """(exit code, what was said)."""
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            code = landing.main(list(words), environ=self.environ)
        return code, out.getvalue()

    def start(self, *paths, options=()):
        return self.land("start", "--by", ME, "--root", str(self.repo), "-F", str(self.message), *options, "--", *paths)

    def resume(self, *options):
        return self.land("resume", "--by", ME, "--root", str(self.repo), *options)

    def on_main(self, file):
        self.git(self.repo, "fetch", "-q")
        return self.git(self.repo, "show", f"origin/main:{file}")

    def commits(self):
        self.git(self.repo, "fetch", "-q")
        return self.git(self.repo, "log", "--format=%s", "origin/main").splitlines()

    def unfinished(self):
        return self.git(self.repo, "status", "--porcelain").splitlines()

    def landings(self):
        return landing.Landing.all(self.environ)
