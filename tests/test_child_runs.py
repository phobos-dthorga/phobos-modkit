"""child_runs (1.321.0): git's file watcher off in a check's process, and a time limit that ends all of it. The processes and the git
are real; no watcher is ever started, since `git config` only reads the setting."""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import support  # noqa: F401  (the package on the import path)
from phobos_modkit import child_runs, python_tests
from phobos_modkit.gate import parsers
from phobos_modkit.gate.runner import load, run

# Starts a grandchild that shares its output and writes to beat.txt for as long as it lives, then waits on it, as a test does on
# a git that never answers.
HANGS = """import subprocess, sys
print("before the hang", flush=True)
subprocess.run([sys.executable, "-c", '''import time
for _ in range(600):
    with open("beat.txt", "a") as f:
        f.write(".")
    time.sleep(0.05)
'''])
"""
LIMIT = 3                # seconds, enough for both processes to start on a busy PC
SOON = 20                # well under the 30 seconds the grandchild lives


class Watcher(unittest.TestCase):
    def test_it_is_added_after_settings_already_there(self):
        given = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "user.name", "GIT_CONFIG_VALUE_0": "T", "OTHER": "x"}
        kept = dict(given)
        self.assertEqual(child_runs.without_watcher(given), {**given, "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_1": "core.fsmonitor",
                                                             "GIT_CONFIG_VALUE_1": "false"})
        self.assertEqual(given, kept)

    def test_saying_it_twice_adds_it_once(self):
        once = child_runs.without_watcher({})
        self.assertEqual(once["GIT_CONFIG_COUNT"], "1")
        self.assertEqual(child_runs.without_watcher(once), once)

    def test_a_later_true_is_answered(self):
        env = {**child_runs.without_watcher({}), "GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_1": "core.fsmonitor",
               "GIT_CONFIG_VALUE_1": "true"}
        self.assertEqual(child_runs.without_watcher(env)["GIT_CONFIG_COUNT"], "3")

    def test_a_count_git_would_refuse_is_left_to_git(self):
        for count in ("many", "-1"):
            self.assertEqual(child_runs.without_watcher({"GIT_CONFIG_COUNT": count}), {"GIT_CONFIG_COUNT": count})

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_real_git_in_a_gate_step_and_a_test_file_reads_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "global.ini").write_text("[core]\n\tfsmonitor = true\n", encoding="utf-8")
            env = {**os.environ, "GIT_CONFIG_GLOBAL": str(root / "global.ini"), "GIT_CONFIG_COUNT": "1",
                   "GIT_CONFIG_KEY_0": "user.name", "GIT_CONFIG_VALUE_0": "Kept"}
            ask = ["git", "config", "core.fsmonitor"]
            self.assertEqual(subprocess.run(ask, cwd=root, env=env, capture_output=True, text=True, check=True).stdout.strip(), "true")

            asks = ("import subprocess, unittest\n\n\nclass Asks(unittest.TestCase):\n    def test_it(self):\n"
                    "        said = [subprocess.run(['git', 'config', k], capture_output=True, text=True).stdout.strip()\n"
                    "                for k in ('core.fsmonitor', 'user.name')]\n"
                    "        self.assertEqual(said, ['false', 'Kept'])\n")
            (root / "tests").mkdir()
            (root / "tests" / "test_asks.py").write_text(asks, encoding="utf-8")
            (root / "config").mkdir()
            (root / "config" / "gate.json").write_text(json.dumps({"schemaVersion": 1, "stages": [{"name": "One", "steps": [
                {"name": "asks", "parser": "unittest", "run": ["{python}", "-m", "unittest", "discover", "-s", "tests"]}]}]}),
                encoding="utf-8")
            result, = run(load(root, environ=env), root, env)
            self.assertEqual(result.state, "passed", result.parsed.problems)

            with mock.patch.dict(os.environ, env):
                _, code, output, _ = python_tests.run_file(root / "tests" / "test_asks.py", root / "tests", root, [])
            self.assertEqual(code, 0, output)


class Limit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def assert_grandchild_ended(self):
        beat = self.root / "beat.txt"
        self.assertTrue(beat.is_file(), "the grandchild never started, so nothing was shown")
        # On a busy PC an ended process can still finish the write it was in. One left alive writes about 20 times a second, for 30.
        sizes = [beat.stat().st_size]
        while len(sizes) < 6:
            time.sleep(1)
            sizes.append(beat.stat().st_size)
            if sizes[-1] == sizes[-2]:
                return
        self.fail(f"the grandchild is still writing: {sizes}")

    def test_a_run_inside_its_limit_is_an_ordinary_run(self):
        done = child_runs.run([sys.executable, "-c", "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)"], timeout=60)
        self.assertEqual((done.returncode, done.stdout.strip(), done.stderr.strip()), (3, b"out", b"err"))

    def test_a_gate_step_past_its_limit_ends_with_its_grandchild(self):
        (self.root / "config").mkdir()
        (self.root / "config" / "gate.json").write_text(json.dumps({"schemaVersion": 1, "stages": [{"name": "One", "steps": [
            {"name": "hangs", "parser": "unittest", "timeout": LIMIT, "run": ["{python}", "-c", HANGS]}]}]}), encoding="utf-8")
        began = time.monotonic()
        result, = run(load(self.root), self.root, dict(os.environ), logs=self.root / "logs")
        self.assertLess(time.monotonic() - began, SOON)
        self.assertEqual(result.state, "failed")
        self.assertTrue(any(f"stopped after {LIMIT} s" in p for p in result.parsed.problems), result.parsed.problems)
        self.assertIn("before the hang", Path(result.log).read_text(encoding="utf-8"))
        self.assert_grandchild_ended()

    def test_a_test_file_past_its_limit_fails_by_name_and_the_others_stand(self):
        (self.root / "tests").mkdir()
        (self.root / "tests" / "test_hangs.py").write_text(HANGS, encoding="utf-8")
        (self.root / "tests" / "test_good.py").write_text(
            "import unittest\n\n\nclass Good(unittest.TestCase):\n    def test_one(self):\n        pass\n", encoding="utf-8")
        out, began = io.StringIO(), time.monotonic()
        code = python_tests.main(["--root", str(self.root), "--file-timeout", str(LIMIT)], out=out)
        self.assertLess(time.monotonic() - began, SOON)
        self.assertEqual(code, python_tests.EXIT_FAILED)
        parsed = parsers.unittest(out.getvalue(), False)
        self.assertEqual((parsed.counts["tests"], parsed.counts["failed"]), (1, 1), out.getvalue())
        self.assertTrue(any("test_hangs" in p and f"stopped after {LIMIT} s" in p for p in parsed.problems), parsed.problems)
        self.assert_grandchild_ended()

    def test_a_limit_below_nought_is_refused(self):
        (self.root / "tests").mkdir()
        self.assertEqual(python_tests.main(["--root", str(self.root), "--file-timeout", "-1"], out=io.StringIO()),
                         python_tests.EXIT_USAGE)


if __name__ == "__main__":
    unittest.main()
