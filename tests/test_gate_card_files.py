"""The gate reads a repository's decisions and picks files as the kit's readers do (1.281.0, the owner's card gate-reads-decisions):
`decisions check` and `picks check`, on the working tree or what is staged, and the gate's own steps that run them. Throwaway
repositories only."""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import support  # noqa: F401  (the package on the import path)
from phobos_modkit import decisions, picks
from phobos_modkit.gate import runner, tree

HAVE_GIT = shutil.which("git") is not None


def card(option_ids, decision_id="ls-collapse"):
    return {"id": decision_id, "question": "Collapse the list?", "options": [{"id": o, "label": o} for o in option_ids],
            "lean": option_ids[0]}


def decisions_text(*cards):
    return json.dumps({"schemaVersion": 1, "decisions": list(cards)})


PICK = {"id": "kettle", "title": "The kettle", "kind": "picture", "tries": [{"id": "1", "path": "a.png"}, {"id": "2", "path": "b.png"}]}


def picks_text(*items):
    return json.dumps({"schemaVersion": 1, "picks": list(items)})


class Repository(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        (self.root / "config").mkdir(parents=True)

    def write(self, name, text):
        (self.root / name).write_text(text, encoding="utf-8", newline="\n")

    def run_main(self, module, *argv, environ=None):
        out = io.StringIO()
        code = module.main([*argv, "--root", str(self.root)], out=out, environ=environ or {})
        return code, out.getvalue()


class ReaderTests(Repository):
    def test_an_option_id_with_a_dot_is_refused_by_name(self):
        with self.assertRaises(decisions.DecisionError) as refused:
            decisions.parse_config(decisions_text(card(["x1.5", "keep"])))
        self.assertIn("'x1.5'", str(refused.exception))
        self.assertIn("ls-collapse", str(refused.exception))

    def test_check_passes_a_good_file_and_no_file(self):
        self.assertEqual((0, "no config/decisions.json"), self._check(decisions))
        self.write("config/decisions.json", decisions_text(card(["x1-5", "keep"])))
        code, out = self.run_main(decisions, "check")
        self.assertEqual(0, code)
        self.assertIn("1 decisions read in the working tree", out)

    def test_check_fails_with_the_readers_reason(self):
        self.write("config/decisions.json", decisions_text(card(["x1.5", "keep"])))
        code, out = self.run_main(decisions, "check")
        self.assertEqual(decisions.EXIT_FAILED, code)
        self.assertIn("option id 'x1.5'", out)
        self.write("config/decisions.json", "{not json")
        self.assertEqual(decisions.EXIT_FAILED, self.run_main(decisions, "check")[0])

    def test_picks_check_fails_with_the_readers_reason(self):
        self.assertEqual((0, "no config/picks.json"), self._check(picks))
        self.write("config/picks.json", picks_text(PICK))
        self.assertEqual(0, self.run_main(picks, "check")[0])
        self.write("config/picks.json", picks_text(PICK, PICK))
        code, out = self.run_main(picks, "check")
        self.assertEqual(picks.EXIT_FAILED, code)
        self.assertIn("kettle is offered twice", out)

    def _check(self, module):
        code, out = self.run_main(module, "check")
        return code, "no config/decisions.json" if "no config/decisions.json" in out else (
            "no config/picks.json" if "no config/picks.json" in out else out)


class GateStepTests(Repository):
    def gate_file(self, steps):
        self.write("config/gate.json", json.dumps({"schemaVersion": 1, "stages": [{"name": "Checks", "steps": steps}]}))

    def names(self):
        return [(stage, s.name) for stage, steps in runner.load(self.root, environ={}) for s in steps]

    def test_a_step_for_each_card_file_the_repository_has(self):
        self.gate_file([{"name": "lint", "run": ["x"]}])
        self.assertEqual([("Checks", "lint")], self.names())
        self.write("config/decisions.json", decisions_text())
        self.assertEqual([("Checks", "lint"), ("Checks", "decisions file")], self.names())
        self.write("config/picks.json", picks_text())
        self.assertEqual([("Checks", "lint"), ("Checks", "decisions file"), ("Checks", "picks file")], self.names())
        step = runner.load(self.root, environ={})[0][1][1]
        self.assertEqual(["-m", "phobos_modkit", "decisions", "check", "--root", str(self.root)], step.run[1:])
        self.assertEqual(tuple(step.run), step.at_commit, "it runs again at the commit, on what is staged")
        self.assertTrue((Path(step.cwd) / "phobos_modkit" / "decisions.py").is_file(), "it runs from the kit's own folder")

    def test_a_step_of_the_same_name_in_the_list_stands_instead(self):
        self.write("config/decisions.json", decisions_text())
        self.gate_file([{"name": "decisions file", "run": ["mine"]}])
        steps = runner.load(self.root, environ={})[0][1]
        self.assertEqual([["mine"]], [s.run for s in steps])

    def test_the_step_fails_on_a_card_the_reader_refuses(self):
        self.gate_file([])
        self.write("config/decisions.json", decisions_text(card(["x1.5", "keep"])))
        step = runner.load(self.root, environ={})[0][1][0]
        result = runner.run_step(step, self.root, dict(os.environ), None)
        self.assertEqual("failed", result.state)
        self.assertTrue(any("x1.5" in line for line in result.parsed.problems), result.parsed.problems)


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class StagedTests(Repository):
    def git(self, *args):
        subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=self.root, check=True, capture_output=True, text=True)

    def setUp(self):
        super().setUp()
        self.git("init", "-q", "-b", "main")
        for key, value in (("core.fsmonitor", "false"), ("user.email", "test@example.com"), ("user.name", "Test"),
                           ("core.autocrlf", "false")):
            self.git("config", key, value)

    def test_the_commit_guard_reads_what_is_staged(self):
        self.write("config/decisions.json", decisions_text(card(["x1.5", "keep"])))
        self.git("add", "-A")
        self.write("config/decisions.json", decisions_text(card(["x1-5", "keep"])))
        self.assertEqual(0, self.run_main(decisions, "check")[0], "the working tree is good")
        staged = {**os.environ, tree.ENV: tree.STAGED}
        code, out = self.run_main(decisions, "check", environ=staged)
        self.assertEqual(decisions.EXIT_FAILED, code, "what is staged is not")
        self.assertIn("x1.5", out)

    def test_a_file_not_staged_is_none_as_staged(self):
        self.write("config/picks.json", picks_text(PICK, PICK))
        staged = {**os.environ, tree.ENV: tree.STAGED}
        code, out = self.run_main(picks, "check", environ=staged)
        self.assertEqual(0, code)
        self.assertIn("as staged", out)


if __name__ == "__main__":
    unittest.main()
