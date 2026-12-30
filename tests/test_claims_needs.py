"""A failed check that names what it needs (1.372.0; phobos-companion docs/session-coordination.md, SC60 to SC66): a check states it, the run
says whose it is and waits for it the next time, and a circle is told. Real commands in real processes."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import claims, claims_run
from test_claims_run import PC, RunTests, ago, gone_pid

A_CHECK = ("import sys; from phobos_modkit import claims_run; "
           "claims_run.needs({what!r}, 'its slice is marked built there'); sys.exit(1)")


class Needs(RunTests):
    def failing(self, what="kit 2.0.0"):
        return [sys.executable, "-c", A_CHECK.format(what=what)]

    def claim(self, what, by, **more):
        return {"what": what, "by": by, "taken": ago(minutes=5), **more}

    def running(self, name):
        return {"program": "claude-code", "id": name, "pid": os.getpid()}

    def test_the_place_waits_for_what_the_check_needed(self):
        self.put(held=[self.claim("kit 2.0.0", "maker")])
        code, said = self.run_it("a", command=self.failing())
        self.assertEqual(code, 1)
        self.assertIn("The check needs kit 2.0.0 (its slice is marked built there). maker claims it.", said)
        kept = self.line()["line"][0]
        self.assertEqual((kept["kept"], kept["after"]), ("failed", ["kit 2.0.0"]))
        shown = claims_run.standing(claims.read_board(self.board), self.line(), PC, {})["waiting"][0]
        self.assertIn("it needs kit 2.0.0 from maker", shown["why"])

        waiting = self.background("a", command=self.failing())      # the same command: it waits, though nobody has the PC
        try:
            self.assertIn("The last check failed for want of kit 2.0.0, which maker brings", waiting.stderr.readline())
            self.assertTrue(any("in line for PC heavy run: waits for kit 2.0.0" in waiting.stderr.readline() for _ in range(4)))
            self.assertIsNone(self.has())
        finally:
            waiting.kill()
            waiting.communicate()

    def test_it_goes_once_that_came(self):
        self.put(held=[self.claim("kit 2.0.0", "maker")])
        self.run_it("a", command=self.failing())
        self.main_holds = {"kit": "2.0.0"}
        code, said = self.run_it("a")
        self.assertEqual((code, self.done()), (0, ["a", "/a"]))
        self.assertIn("What the last check needed has come: kit 2.0.0.", said)

    def test_go_anyway_leaves_the_wait_out(self):
        self.put(held=[self.claim("kit 2.0.0", "maker")])
        self.run_it("a", command=self.failing())
        self.assertEqual(self.run_it("a", "--go-anyway")[0], 0)

    def test_a_wait_nobody_brings_any_more_is_left_out(self):
        self.put(held=[self.claim("kit 2.0.0", "maker")])
        self.run_it("a", command=self.failing())
        claims._write_board(self.board, [])
        code, said = self.run_it("a")
        self.assertEqual(code, 0)
        self.assertIn("nobody brings or claims any more", said)

    def test_a_claimed_file_waits_for_its_sessions_next_run(self):
        """An earlier run of that session does not meet it: only one that passed after the check failed."""
        earlier = {"id": "r", "what": PC, "by": "maker", "began": ago(minutes=9), "ended": ago(minutes=6), "passed": True}
        self.put(runs=[earlier], held=[self.claim("mods config/list.json", "maker")])
        self.run_it("a", command=self.failing("mods config/list.json"))
        self.assertEqual(self.line()["line"][0]["after"], ["maker"])
        line = self.line()
        line["runs"].append({**earlier, "id": "r2", "ended": ago(minutes=-1)})
        claims_run._write_line(self.board, line)
        self.assertEqual(self.run_it("a")[0], 0)

    def test_nobodys_and_ones_own_become_no_wait(self):
        code, said = self.run_it("a", command=self.failing())
        self.assertIn("Nobody claims it", said)
        self.assertEqual(self.line()["line"][0]["after"], [])
        self.put(held=[self.claim("kit 2.0.0", "a")])
        self.assertIn("This session claims it", self.run_it("a", command=self.failing())[1])
        self.assertEqual(self.line()["line"][0]["after"], [])

    def test_what_main_holds_by_now_is_said(self):
        self.main_holds = {"kit": "2.1.0"}
        self.assertIn("main holds it by now", self.run_it("a", command=self.failing())[1])

    def test_a_session_that_is_not_running_is_no_wait(self):
        gone = {"program": "claude-code", "id": "maker", "pid": gone_pid(), "seen": ago(hours=2)}
        self.put(held=[self.claim("kit 2.0.0", "maker", session=gone)])
        said = self.run_it("a", command=self.failing())[1]
        self.assertIn("but its session is not running", said)
        self.assertEqual(self.line()["line"][0]["after"], [])

    def test_a_circle_is_told_with_every_name_and_no_wait_is_set(self):
        """That afternoon: each one's check needed what the other had not landed yet."""
        self.put({"by": "maker", "lands": ["kit 2.0.0"], "after": ["mod 3.0.0"], "kept": "failed", "keptUntil": ago(minutes=-50)})
        code, said = self.run_it("a", "--lands", "mod 3.0.0", command=self.failing())
        self.assertIn("a circle: a, which waits for maker, which waits for a", said)
        self.assertIn("One of you lands in two parts", said)
        mine = next(e for e in self.line()["line"] if e["by"] == "a")
        self.assertEqual(mine["after"], [])

    def test_it_never_keeps_out_the_one_it_waits_for(self):
        (self.folder / "settings.json").write_text(json.dumps({"claimsAfterFailure": "keep-10"}), encoding="utf-8")
        self.put(held=[self.claim("kit 2.0.0", "maker")])
        self.run_it("a", command=self.failing())
        self.assertIsNone(self.has())

    def test_a_run_that_passed_needs_nothing(self):
        self.put(held=[self.claim("kit 2.0.0", "maker")])
        command = [sys.executable, "-c", A_CHECK.format(what="kit 2.0.0").replace("exit(1)", "exit(0)")]
        code, said = self.run_it("a", command=command)
        self.assertEqual((code, self.waiting()), (0, []))
        self.assertNotIn("The check needs", said)


class Stating(unittest.TestCase):
    def test_with_no_run_around_it_nothing_happens(self):
        self.assertFalse(claims_run.needs("kit 2.0.0", "why", {}))
        out = io.StringIO()
        self.assertEqual(claims.main(["needs", "kit 2.0.0"], out, {}), 0)
        self.assertIn("nothing was noted", out.getvalue())

    def test_the_command_states_it_for_a_script_in_any_language(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "needs.jsonl"
            self.assertEqual(claims.main(["needs", "kit 2.0.0", "--why", "its list"], io.StringIO(), {claims_run.NEEDS: str(file)}), 0)
            self.assertEqual(json.loads(file.read_text(encoding="utf-8")), {"what": "kit 2.0.0", "why": "its list"})

    def test_a_folder_that_is_gone_never_fails_the_check(self):
        self.assertFalse(claims_run.needs("kit 2.0.0", "why", {claims_run.NEEDS: "Q:/nowhere/needs.jsonl"}))


del RunTests


if __name__ == "__main__":
    unittest.main()
