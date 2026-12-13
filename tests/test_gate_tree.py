"""The trees a check reads (gate/tree.py, 1.235.0), and the commit guard running "atCommit" steps on what is staged when the
commit is not the tree its passing run saw. Throwaway repositories only."""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import support  # noqa: F401  (the package on the import path)
from phobos_modkit.gate import cli, tree
from phobos_modkit.gate.runner import GateError, load

HAVE_GIT = shutil.which("git") is not None
KIT = str(Path(__file__).resolve().parents[1] / "python")

# Fails when a.txt names b.txt and the tree it is given has no b.txt: a link check in miniature, written against a Tree.
NEEDS_B = ("import os, sys; from phobos_modkit.gate import tree; t = tree.at(os.getcwd()); "
           "sys.exit(1 if 'b.txt' in t.read_text('a.txt') and not t.exists('b.txt') else 0)")


def git(root, *args, env=None):
    return subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=root, check=True, capture_output=True, text=True,
                          env=env)


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class TreeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        (self.root / "docs" / "deep").mkdir(parents=True)
        git(self.root, "init", "-q", "-b", "main")
        for key, value in (("core.fsmonitor", "false"), ("user.email", "test@example.com"), ("user.name", "Test"), ("core.autocrlf", "false")):
            git(self.root, "config", key, value)
        self.write("a.txt", "one\n")
        self.write("docs/deep/guide.md", "# Guide\n")
        self.write(".gitignore", "ignored.txt\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "start")

    def write(self, name, text):
        (self.root / name).write_text(text, encoding="utf-8", newline="\n")

    def test_the_working_tree_and_what_is_staged_differ_where_the_commit_would(self):
        self.write("a.txt", "two\n")
        self.write("new.md", "# New\n")
        self.write("ignored.txt", "x\n")
        disk, staged = tree.Disk(self.root), tree.Staged(self.root)
        self.assertEqual(("two\n", "one\n"), (disk.read_text("a.txt"), staged.read_text("a.txt")))
        self.assertEqual((True, False), (disk.exists("new.md"), staged.exists("new.md")))
        self.assertFalse(disk.exists("ignored.txt"), "a file git ignores is in neither")
        git(self.root, "add", "new.md")
        self.assertTrue(tree.Staged(self.root).exists("new.md"))

    def test_folders_and_globs(self):
        staged = tree.Staged(self.root)
        self.assertTrue(all(staged.exists(name) for name in ("docs", "docs/deep", "docs/deep/", ".", "")))
        self.assertFalse(staged.exists("doc"))
        self.assertEqual(["docs/deep/guide.md"], staged.glob("**/*.md"))
        self.assertEqual([], staged.glob("*.md"), "* stays inside one folder")
        with self.assertRaises(FileNotFoundError):
            staged.read_bytes("missing.txt")

    def test_a_hooks_own_index_is_read(self):
        self.write("b.txt", "bee\n")
        other = str(Path(self.tmp.name) / "other-index")
        env = {**os.environ, "GIT_INDEX_FILE": other}
        git(self.root, "read-tree", "HEAD", env=env)
        git(self.root, "add", "b.txt", env=env)
        self.assertTrue(tree.Staged(self.root, env).exists("b.txt"))
        self.assertFalse(tree.Staged(self.root).exists("b.txt"))

    def test_the_environment_chooses_the_tree(self):
        self.assertEqual("disk", tree.at(self.root, {}).kind)
        self.assertEqual("staged", tree.at(self.root, tree.staged_environ({}, self.root)).kind)


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class AtCommitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        (self.root / "config").mkdir(parents=True)
        git(self.root, "init", "-q", "-b", "main")
        for key, value in (("core.fsmonitor", "false"), ("user.email", "test@example.com"), ("user.name", "Test"), ("core.autocrlf", "false")):
            git(self.root, "config", key, value)
        self.steps([{"name": "needs b", "run": ["{python}", "-c", NEEDS_B], "env": {"PYTHONPATH": KIT}, "atCommit": True},
                    {"name": "slow", "run": ["{python}", "-c", "import os, sys; sys.exit(1 if os.environ.get('PHOBOS_TREE') else 0)"]}])
        self.write("a.txt", "one\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "start")

    def steps(self, steps):
        (self.root / "config" / "gate.json").write_text(json.dumps({"schemaVersion": 1, "stages": [{"name": "Checks", "steps": steps}]}),
                                                        encoding="utf-8")

    def write(self, name, text):
        (self.root / name).write_text(text, encoding="utf-8", newline="\n")

    def gate(self, *argv):
        out = io.StringIO()
        code = cli.main(["--root", str(self.root), *argv], out=out)
        return code, out.getvalue()

    def test_a_commit_that_leaves_out_what_a_check_needs_is_refused(self):
        self.write("a.txt", "see b.txt\n")
        self.write("b.txt", "bee\n")
        self.assertEqual(cli.EXIT_OK, self.gate()[0])
        git(self.root, "add", "a.txt")
        code, text = self.gate("--verify-staged")
        self.assertEqual(cli.EXIT_FAILED, code, text)
        self.assertIn("a check fails on what is staged", text)
        self.assertIn("leaves out 1 file the run saw (b.txt)", text)
        self.assertIn("needs b failed", text)
        self.assertNotIn("slow", text, "a step not marked atCommit never runs at commit")
        git(self.root, "add", "b.txt")
        code, text = self.gate("--verify-staged")
        self.assertEqual(cli.EXIT_OK, code, text)
        self.assertNotIn("ran again", text, "the commit is the tree the run saw, so nothing runs")

    def test_a_left_out_file_nothing_needs_passes_and_says_what_ran(self):
        self.write("a.txt", "two\n")
        self.write("notes.txt", "another session's\n")
        self.assertEqual(cli.EXIT_OK, self.gate()[0])
        git(self.root, "add", "a.txt")
        code, text = self.gate("--verify-staged")
        self.assertEqual(cli.EXIT_OK, code, text)
        self.assertIn("1 step ran again on what is staged: needs b passed", text)

    def test_a_game_run_finding_holds_a_commit_to_its_mod(self):
        """1.236.0, the owner's choice of 13 Dec 2026: a finding refuses commits to the mod it names, until its version is raised."""
        cache = Path(self.tmp.name) / "cache"
        environ = {**os.environ, "PHOBOS_MODKIT_CACHE": str(cache)}
        (self.root / "config" / "game-runs.json").write_text(json.dumps({
            "game": "somegame", "argument": "-run={kind}:{folder}", "kinds": [{"name": "startup"}]}), encoding="utf-8")
        (self.root / "config" / "products.json").write_text(json.dumps({"schemaVersion": 1, "products": [
            {"id": "game-thing", "kind": "mod", "names": ["Thing"], "changelog": "mods/Thing/CHANGELOG.md", "folder": "Thing"}]}),
            encoding="utf-8")
        result = cache / "game-runs" / self.root.name / "startup-ours" / "result.json"
        result.parent.mkdir(parents=True)
        result.write_text(json.dumps({"kind": "startup", "mods": "ours", "finished": "2026-12-13T01:00:00+00:00",
                                      "installed": {"Thing": "1.0.0 installed 2026-12-12T10:00:00+00:00"},
                                      "findings": [{"id": "abc", "mods": ["Thing"], "headline": "Exception in Tick"}]}), encoding="utf-8")
        (self.root / "mods" / "Thing").mkdir(parents=True)
        self.write("mods/Thing/CHANGELOG.md", "## [Unreleased]\n\n## [1.0.0] - 2026-12-12\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "a mod")

        def guard(*argv):
            out = io.StringIO()
            return cli.main(["--root", str(self.root), *argv], out=out, environ=environ), out.getvalue()
        self.write("mods/Thing/About.xml", "<About/>\n")
        self.assertEqual(cli.EXIT_OK, guard()[0])
        git(self.root, "add", "mods/Thing/About.xml")
        code, text = guard("--verify-staged")
        self.assertEqual(cli.EXIT_FAILED, code, text)
        self.assertIn("a night game run found a problem in a mod this commit changes", text)
        self.assertIn("abc: Exception in Tick", text)
        self.write("mods/Thing/CHANGELOG.md", "## [Unreleased]\n\n## [1.0.1] - 2026-12-13\n")
        self.assertEqual(cli.EXIT_OK, guard()[0])
        git(self.root, "add", "mods/Thing/CHANGELOG.md")
        code, text = guard("--verify-staged")
        self.assertEqual(cli.EXIT_OK, code, text)

    def test_a_step_says_atCommit_rightly(self):
        self.steps([{"name": "x", "run": ["{python}", "-c", "pass"], "atCommit": "yes"}])
        with self.assertRaises(GateError):
            load(self.root)
        self.steps([{"name": "x", "run": ["{python}", "-c", "pass"], "atCommit": ["{python}", "-V"]}])
        self.assertEqual(("x", True), (load(self.root)[0][1][0].name, load(self.root)[0][1][0].at_commit[1] == "-V"))


if __name__ == "__main__":
    unittest.main()
