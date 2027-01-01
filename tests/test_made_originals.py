"""made_originals: whether what was paid for is on GitHub (1.390.0)."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import made_originals
from phobos_modkit.paths import companion_data


class MadeOriginalsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.environ = {"LOCALAPPDATA": str(base), "XDG_DATA_HOME": str(base)}
        plugins = companion_data(self.environ) / "plugins"
        self.picks, self.answers = plugins / "kept" / "sample" / "picks", plugins / "jobs" / "one" / "answers"
        self.picks.mkdir(parents=True)
        self.answers.mkdir(parents=True)
        (self.picks / "1-original.png").write_bytes(b"first")
        (self.picks / "1.png").write_bytes(b"cut from the first")
        (self.answers / "picture-1.png").write_bytes(b"second")
        before = self.answers.parent / "before"
        before.mkdir()
        (before / "replaced.png").write_bytes(b"not made by anybody's service")
        (self.answers / "said.json").write_text("{}", encoding="utf-8")
        self.root = base / "repo"
        self.root.mkdir()
        self._git("init", "-q")
        self._git("remote", "add", "origin", "https://github.com/sample/art.git")

    def tearDown(self):
        self.temp.cleanup()

    def _git(self, *words):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.fsmonitor=false", "-c",
                        "core.autocrlf=false", "-C", str(self.root), *words], check=True, capture_output=True,
                       env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull})

    def _commit(self, data):
        (self.root / "kept.png").write_bytes(data)
        self._git("add", "kept.png")
        self._git("commit", "-q", "-m", "art")

    def test_only_what_a_github_branch_holds_counts(self):
        self._commit(b"first")
        found = made_originals.check([self.root], self.environ)
        self.assertEqual((found["originals"], found["cut"], found["onGitHub"]), (2, 1, 0))      # committed, and not pushed
        self._git("update-ref", "refs/remotes/origin/art-masters", "HEAD")
        found = made_originals.check([self.root], self.environ)
        self.assertEqual(found["places"], [{"place": "sample/art art-masters", "files": 1}])
        self.assertEqual([m["path"] for m in found["missing"]], ["plugins/jobs/one/answers/picture-1.png"])

    def test_another_kind_of_remote_is_not_github(self):
        self._commit(b"first")
        self._git("remote", "add", "nas", str(self.root))
        self._git("update-ref", "refs/remotes/nas/art", "HEAD")
        self.assertEqual(made_originals.check([self.root], self.environ)["onGitHub"], 0)

    def test_no_repository_and_no_pictures_are_answered_too(self):
        self.assertEqual(made_originals.check([], self.environ)["onGitHub"], 0)
        empty = {"LOCALAPPDATA": str(self.root), "XDG_DATA_HOME": str(self.root)}
        self.assertEqual(made_originals.check([self.root], empty)["originals"], 0)


if __name__ == "__main__":
    unittest.main()
