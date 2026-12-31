"""claims run: the line, and a run that always lets go (1.365.0; phobos-companion docs/session-coordination.md, SC20 to SC38). Real
commands in real processes, with the looks made quick; no repository and no network is touched."""
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import agent_programs, claims, claims_run, kit_settings, this_pc

PC = "PC heavy run"
PYTHON = Path(claims.__file__).resolve().parents[1]
# A runner in a process of its own, looking often.
RUNNER = ("import sys; from phobos_modkit import claims, claims_run; claims_run.POLL_S = claims_run.HEARTBEAT_S = 0.05; "
          "sys.exit(claims.main(sys.argv[1:]))")


def ago(**span):
    return (datetime.now(timezone.utc) - timedelta(**span)).isoformat(timespec="seconds")


def gone_pid():
    done = subprocess.Popen([sys.executable, "-c", ""])
    done.wait()
    return done.pid


def until(what, seconds=20):
    """Waits until something is so."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found = what()
        if found:
            return found
        time.sleep(0.02)
    raise AssertionError("it never came")


class RunTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.board = self.folder / "claims.json"
        self.log = self.folder / "log.txt"
        for name, value in (("POLL_S", 0.02), ("HEARTBEAT_S", 0.05), ("SETTLE_LOOKS_S", 0.3)):
            patch = mock.patch.object(claims_run, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.main_holds = {}
        main = mock.patch.object(claims_run.Main, "of", lambda environ=None: self)      # this test stands in for what main holds
        main.start()
        self.addCleanup(main.stop)

    def landed(self, waits, fetch=True):
        return dict(self.main_holds)

    def environ(self, session=None, **more):
        found = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "CODEX", "PHOBOS_CLAIMS"))}
        found.update({"PHOBOS_CLAIMS": str(self.board), "PHOBOS_COMPANION_GAMES": str(self.folder / "none.json"),
                      "PHOBOS_SETTINGS": str(self.folder / "settings.json"), "PYTHONPATH": str(PYTHON)})
        if session:
            found.update({"CLAUDE_CODE_SESSION_ID": session, "CLAUDE_PID": str(os.getpid())})
        return {**found, **more}

    def writes(self, word, code=0, seconds=0):
        """A command that writes a word to the log as it begins and ends."""
        return [sys.executable, "-c", f"import sys, time; f = open({str(self.log)!r}, 'a'); f.write('{word} '); f.flush(); "
                                      f"time.sleep({seconds}); f.write('/{word} '); f.close(); sys.exit({code})"]

    def run_it(self, by, *options, command=None, environ=None, session=None):
        """(exit code, what was said) of one `claims run`, in this process."""
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err):
            code = claims.main(["run", PC, "--by", by, *options, "--", *(command or self.writes(by))], io.StringIO(),
                               environ or self.environ(session or by), cwd=self.temp.name)
        return code, err.getvalue()

    def background(self, by, *options, command=None, **more):
        """The same in a process of its own."""
        return subprocess.Popen([sys.executable, "-c", RUNNER, "run", PC, "--by", by, *options, "--", *(command or self.writes(by))],
                                cwd=self.temp.name, env=self.environ(**more), stderr=subprocess.PIPE, text=True)

    def done(self):
        return self.log.read_text(encoding="utf-8").split() if self.log.exists() else []

    def has(self):
        return claims_run.turn(claims.read_board(self.board), PC)

    def line(self):
        return claims_run.read_line(self.board)

    def waiting(self):
        return [e["by"] for e in self.line()["line"]]

    def put(self, *entries, runs=(), held=()):
        """A line and a board as they stood."""
        line = claims_run._fresh()
        for number, entry in enumerate(entries, 1):
            line["line"].append({"id": f"e{number}", "what": PC, "joined": number, "joinedAt": ago(minutes=5), "command": "gate", "key": " gate",
                                 "runner": {"pid": os.getpid(), "seen": ago()}, **entry})
        line["next"] = len(entries) + 1
        line["runs"] = list(runs)
        claims_run._write_line(self.board, line)
        if held:
            claims._write_board(self.board, list(held))


class LettingGo(RunTests):
    def test_it_passes_the_commands_code_on_and_lets_go(self):
        for code in (0, 1, 7):
            self.assertEqual(self.run_it("a", command=self.writes("a", code))[0], code)
            self.assertIsNone(self.has())
        self.assertEqual([r["passed"] for r in self.line()["runs"]], [True, False, False])

    def test_the_command_reads_its_own_options_and_not_ours(self):
        code, said = self.run_it("a", command=[sys.executable, "-c", "import sys; sys.exit(len(sys.argv))", "--by", "x", "--", "--json"])
        self.assertEqual(code, 5, said)

    def test_a_command_that_cannot_start_never_ran(self):
        code, said = self.run_it("a", command=[str(self.folder / "no-such-program")])
        self.assertEqual(code, claims_run.NEVER_RAN)
        self.assertIn("could not be started", said)
        self.assertIsNone(self.has())
        self.assertEqual(self.line()["runs"], [])

    def test_no_command_is_refused(self):
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err):
            self.assertEqual(claims.main(["run", PC, "--by", "a"], io.StringIO(), self.environ()), claims_run.NEVER_RAN)
        self.assertIn("name the command", err.getvalue())

    def test_two_wait_for_each_other_and_the_turn_is_handed_on(self):
        first = self.background("a", command=self.writes("a", seconds=0.6))
        until(self.done)
        second, third = self.background("b"), self.background("c")
        until(lambda: len(self.waiting()) == 2)
        for one in (first, second, third):
            one.communicate(timeout=30)
        order = self.done()
        self.assertEqual(order[:2], ["a", "/a"])
        self.assertEqual({(order[2], order[3]), (order[4], order[5])}, {("b", "/b"), ("c", "/c")})
        self.assertEqual((self.has(), self.waiting()), (None, []))

    def test_a_killed_runner_ends_its_command_and_the_next_goes(self):
        first = self.background("a", command=self.writes("a", seconds=60))
        until(self.done)
        child = until(lambda: self.has()["run"].get("child"))
        first.kill()
        first.communicate(timeout=30)
        if sys.platform == "darwin":
            os.kill(child, 9)                                   # nothing ends it there, so the turn waits for it
        until(lambda: not claims_run._alive(child, ago()))
        self.assertEqual(self.run_it("b")[0], 0)
        self.assertEqual(self.done(), ["a", "b", "/b"])
        runs = self.line()["runs"]
        self.assertEqual([(r["by"], r["passed"]) for r in runs], [("a", None), ("b", True)])
        self.assertEqual(self.waiting(), ["a"])                  # its place is kept for when that session comes back

    def test_a_turn_whose_command_still_runs_is_not_left_behind(self):
        run = {"id": "x", "pid": gone_pid(), "seen": ago(), "child": os.getpid(), "childSeen": ago(), "began": ago()}
        self.assertFalse(claims_run.left_behind({"what": PC, "by": "a", "run": run}))
        self.assertTrue(claims_run.left_behind({"what": PC, "by": "a", "run": {**run, "child": gone_pid()}}))
        self.assertFalse(claims_run.left_behind({"what": PC, "by": "a"}))

    def test_a_killed_command_is_a_failed_run(self):
        runner = self.background("a", command=self.writes("a", seconds=60))
        child = until(lambda: self.has() and self.has()["run"].get("child"))
        os.kill(child, 9)
        runner.communicate(timeout=30)
        self.assertNotEqual(runner.returncode, 0)
        self.assertIsNone(self.has())
        self.assertIs(self.line()["runs"][-1]["passed"], False)

    def test_a_limit_ends_the_command(self):
        code, said = self.run_it("a", "--limit", "0.005", command=self.writes("a", seconds=60))
        self.assertEqual(code, claims_run.OUT_OF_TIME)
        self.assertIn("Past its limit", said)
        self.assertIsNone(self.has())

    def test_a_run_inside_a_run_passes_straight_through(self):
        inner = [sys.executable, "-c", RUNNER, "run", PC, "--by", "a", "--", *self.writes("inner")]
        self.assertEqual(self.run_it("a", command=inner)[0], 0)
        self.assertEqual(self.done(), ["inner", "/inner"])
        # And so does a script written for the old way, claiming by hand inside the run.
        old = [sys.executable, "-c", "import sys; from phobos_modkit import claims; "
                                     f"sys.exit(claims.main(['take', {PC!r}, '--by', 'a']) or claims.main(['release', {PC!r}, '--by', 'a']))"]
        self.assertEqual(self.run_it("a", command=old)[0], 0)
        self.assertEqual(len(self.line()["runs"]), 2)

    def test_a_stale_word_of_a_run_around_it_is_not_believed(self):
        self.assertFalse(claims_run.inside(PC, [], {claims_run.INSIDE: json.dumps({"pc heavy run": "x"})}))
        self.assertFalse(claims_run.inside(PC, [], {claims_run.INSIDE: "nonsense"}))

    def test_a_forced_takeover_is_left_alone(self):
        runner = self.background("a", command=self.writes("a", seconds=2))
        until(self.done)
        claims.take(self.board, PC, "b", force=True)
        said = runner.communicate(timeout=30)[1]
        self.assertEqual(runner.returncode, 0)
        self.assertIn("b took PC heavy run over", said)
        self.assertEqual(self.has()["by"], "b")

    def test_a_claim_something_lost_is_put_back(self):
        runner = self.background("a", command=self.writes("a", seconds=2.5))
        until(lambda: self.has() and self.has()["run"].get("child"))
        claims._write_board(self.board, [])
        self.assertEqual(until(self.has)["by"], "a")
        runner.communicate(timeout=30)
        self.assertIsNone(self.has())

    def test_a_going_run_is_not_let_go_by_hand(self):
        runner = self.background("a", command=self.writes("a", seconds=1.2))
        until(self.done)
        for words in (["release", PC, "--by", "a"], ["take", PC, "--by", "a"]):
            out = io.StringIO()
            self.assertEqual(claims.main(words, out, self.environ()), claims.EXIT_REFUSED)
            self.assertIn("lets go by itself", out.getvalue())
        claims.take(self.board, "row 1", "a")
        out = io.StringIO()
        self.assertEqual(claims.main(["release", "--all", "--by", "a"], out, self.environ()), 0)
        self.assertIn("Kept, as a run has it now", out.getvalue())
        self.assertEqual([c["what"] for c in claims.read_board(self.board)], [PC])
        runner.communicate(timeout=30)


class AfterAFailure(RunTests):
    def set(self, value):
        (self.folder / "settings.json").write_text(json.dumps({"claimsAfterFailure": value}), encoding="utf-8")

    def fail(self, value):
        self.set(value)
        self.run_it("a", command=self.writes("a", 1))

    def test_it_lets_go_and_keeps_its_place_for_an_hour(self):
        self.fail("let-go")
        self.assertIsNone(self.has())
        kept = self.line()["line"][0]
        self.assertEqual((kept["by"], kept["kept"], kept["joined"]), ("a", "failed", 1))
        self.put({"by": "b"}, {"by": "c"})
        # The place is before those who joined later, once it is taken up.
        line = self.line()
        line["line"] = [{**kept}, *({**e, "joined": e["joined"] + 1} for e in line["line"])]
        claims_run._write_line(self.board, line)
        self.assertEqual(self.run_it("a", command=self.writes("mended"))[0], 0)
        self.assertEqual(self.done(), ["a", "/a", "mended", "/mended"])

    def test_the_place_is_dropped_after_the_hour(self):
        self.put({"by": "a", "kept": "failed", "keptUntil": ago(minutes=1)}, {"by": "b", "kept": "failed", "keptUntil": ago(minutes=-30)})
        self.run_it("c")
        self.assertEqual(self.waiting(), ["b"])

    def test_it_keeps_the_pc_for_some_minutes_and_goes_on_in_the_same_turn(self):
        self.fail("keep-5")
        self.assertTrue(self.has()["run"]["keptUntil"])
        waiting = self.background("b")
        until(lambda: self.waiting() == ["b"])
        self.assertEqual(self.run_it("a", command=self.writes("mended"))[0], 0)
        waiting.communicate(timeout=30)
        self.assertEqual(self.done(), ["a", "/a", "mended", "/mended", "b", "/b"])

    def test_the_others_go_once_the_minutes_are_over(self):
        self.fail("keep-2")
        claim = self.has()
        claim["run"]["keptUntil"] = ago(seconds=1)
        claims._write_board(self.board, [claim])
        self.assertEqual(self.run_it("b")[0], 0)
        self.assertEqual([(e["by"], e["kept"]) for e in self.line()["line"]], [("a", "failed")])
        self.assertEqual(len(self.line()["runs"]), 2)

    def test_a_session_may_give_up_the_minutes_it_keeps(self):
        self.fail("keep-10")
        self.assertEqual(claims.main(["release", PC, "--by", "a"], io.StringIO(), self.environ("a")), 0)
        self.assertIsNone(self.has())

    def test_it_joins_at_the_back(self):
        self.fail("back")
        self.assertEqual((self.has(), self.waiting()), (None, []))

    def test_the_setting_is_a_choice_the_owner_can_make(self):
        where = {"PHOBOS_SETTINGS": str(self.folder / "settings.json")}
        reading = {r.setting.key: r for r in kit_settings.read(environ=where)}["claimsAfterFailure"]
        self.assertEqual((reading.value, reading.layer, reading.setting.kind), ("let-go", "default", "choice"))
        kit_settings.set_central("claimsAfterFailure", "keep-5", environ=where)
        self.assertEqual(claims_run.after_failure(where), "keep-5")
        with self.assertRaises(kit_settings.SettingsError):
            kit_settings.set_central("claimsAfterFailure", "for ever", environ=where)
        self.set("a word of a newer kit")
        self.assertEqual(claims_run.after_failure(where), "let-go")
        self.assertEqual({r.setting.key: r for r in kit_settings.read(environ=where)}["claimsAfterFailure"].value, "let-go")


class Waiting(RunTests):
    def test_a_wait_is_met_when_that_sessions_run_passes(self):
        self.put({"by": "b"})
        thread = threading.Thread(target=self.run_it, args=("a", "--after", "b"))
        thread.start()
        until(lambda: self.waiting() == ["a"] and self.has())      # as it joined, it gave b the free turn
        self.assertEqual((self.has()["by"], self.done()), ("b", []))
        b = claims_run.Run(self.board, PC, "b", ["gate"])
        b.entry = {"id": "e1"}
        b.finish(0)
        thread.join(30)
        self.assertEqual(self.done(), ["a", "/a"])

    def test_a_run_that_said_more_is_coming_does_not_meet_it(self):
        self.put({"by": "b", "more": True})
        with claims_run.change(self.board) as books:
            books.line["line"].append({**books.line["line"][0], "id": "e2", "by": "a", "joined": 2, "after": ["b"], "more": False})
            claims_run.settle(books, PC, {})
        b = claims_run.Run(self.board, PC, "b", ["gate"], more=True)
        b.entry = {"id": "e1"}
        b.finish(0)
        self.assertIsNone(self.has())
        self.assertEqual(self.waiting(), ["a"])

    def test_a_run_that_passed_before_the_wait_was_stated_meets_it(self):
        self.run_it("b")
        code, said = self.run_it("a", "--after", "b")
        self.assertEqual(code, 0)
        self.assertIn("passed already", said)

    def test_a_wait_nobody_brings_or_claims_is_refused_at_once(self):
        code, said = self.run_it("a", "--after", "somebody else")
        self.assertEqual(code, claims_run.NEVER_RAN)
        self.assertIn("nobody in the line brings and nobody claims", said)
        self.assertEqual((self.waiting(), self.done()), ([], []))

    def test_a_wait_somebody_claims_is_told_and_met_by_what_main_holds(self):
        claims.take(self.board, "framework 1.2.0", "b")
        said = []
        thread = threading.Thread(target=lambda: said.append(self.run_it("a", "--after", "framework 1.2.0")))
        thread.start()
        until(self.waiting)
        time.sleep(0.2)
        self.assertEqual(self.done(), [])
        self.main_holds = {"framework": "1.3.0"}
        thread.join(30)
        self.assertIn("b claims framework 1.2.0", said[0][1])
        self.assertEqual(self.done(), ["a", "/a"])

    def test_the_next_version_waits_while_the_one_before_has_its_turn(self):
        self.put({"by": "b", "lands": ["framework 1.0.0"]})
        said = []
        thread = threading.Thread(target=lambda: said.append(self.run_it("a", "--after", "framework 1.0.0", "--lands", "framework 1.1.0")))
        thread.start()
        until(lambda: self.waiting() == ["a"] and self.has())
        time.sleep(0.5)
        self.assertTrue(thread.is_alive(), said)                   # it was told that it stood in a circle with itself
        self.main_holds = {"framework": "1.0.0"}
        b = claims_run.Run(self.board, PC, "b", ["gate"])
        b.entry = {"id": "e1"}
        b.finish(0)
        thread.join(30)
        self.assertEqual((said[0][0], self.done()), (0, ["a", "/a"]))

    def test_a_circle_is_refused_with_its_names(self):
        self.put({"by": "b", "after": ["a"]})
        code, said = self.run_it("a", "--after", "b")
        self.assertEqual(code, claims_run.NEVER_RAN)
        self.assertIn("a, which waits for b, which waits for a", said)
        self.assertEqual(self.waiting(), ["b"])

    def test_a_circle_that_arises_later_wakes_the_last_to_join(self):
        self.put({"by": "b"}, {"by": "a", "after": ["b"]})
        line = self.line()
        line["line"][0]["after"] = ["a"]
        claims_run._write_line(self.board, line)
        for by, number, wakes in (("a", 1, True), ("b", 0, False)):
            run = claims_run.Run(self.board, PC, by, ["gate"])
            run.entry = line["line"][number]
            if wakes:
                with self.assertRaises(claims_run.NeverRan):
                    run._wake([], line, {}, time.monotonic)
            else:
                run._wake([], line, {}, time.monotonic)
        self.assertEqual(self.waiting(), ["b", "a"])

    def test_a_wait_on_a_session_that_is_not_running_wakes_the_waiting_one(self):
        gone = {"program": "claude-code", "id": "gone", "pid": gone_pid(), "seen": ago()}
        self.put({"by": "b", "runner": {"pid": gone["pid"], "seen": ago()}, "session": gone})
        with mock.patch.object(claims_run, "WAKE_S", 0.2):
            code, said = self.run_it("a", "--after", "b")
        self.assertEqual(code, claims_run.NEVER_RAN)
        self.assertIn("b's place is kept, but its session is not running", said)
        self.assertEqual(self.waiting(), ["b", "a"])

    def test_a_claim_by_hand_of_a_session_that_is_not_running_wakes_the_next(self):
        gone = {"program": "claude-code", "id": "gone", "pid": gone_pid(), "seen": ago()}
        claims.take(self.board, PC, "b", session=gone)
        with mock.patch.object(claims_run, "WAKE_S", 0.2):
            code, said = self.run_it("a")
        self.assertEqual(code, claims_run.NEVER_RAN)
        self.assertIn("claimed it by hand", said)
        self.assertEqual(self.has()["by"], "b")

    def test_a_closed_session_takes_its_place_up_again(self):
        self.put({"by": "a", "runner": {"pid": gone_pid(), "seen": ago()}}, {"by": "b"}, {"by": "c"})
        code, said = self.run_it("a", session="a")
        self.assertEqual(code, 0)
        self.assertIn("Took up its place again, number 1", said)
        self.assertEqual(self.has()["by"], "b")

    def test_a_closed_sessions_place_is_dropped_after_a_day(self):
        self.put({"by": "a", "runner": {"pid": gone_pid(), "seen": ago()}, "goneSince": ago(hours=25)},
                 {"by": "b", "runner": {"pid": gone_pid(), "seen": ago()}, "goneSince": ago(hours=20)})
        self.run_it("c")
        self.assertEqual(self.waiting(), ["b"])

    def test_claiming_by_hand_works_only_when_nobody_waits(self):
        environ = self.environ()
        self.assertEqual(claims.main(["take", PC, "--by", "a"], io.StringIO(), environ), 0)
        waiting = self.background("b")
        until(lambda: self.waiting() == ["b"])
        self.assertEqual(claims.main(["release", PC, "--by", "a"], io.StringIO(), environ), 0)
        waiting.communicate(timeout=30)
        self.assertEqual(self.done(), ["b", "/b"])
        self.put({"by": "c"})
        out = io.StringIO()
        self.assertEqual(claims.main(["take", PC, "--by", "a"], out, environ), claims.EXIT_REFUSED)
        self.assertIn("claims run", out.getvalue())
        # A place nobody stands in holds nobody back.
        self.put({"by": "c", "runner": {"pid": gone_pid(), "seen": ago()}})
        self.assertEqual(claims.main(["take", PC, "--by", "a"], io.StringIO(), environ), 0)

    def test_giving_a_place_up_ends_the_waiting(self):
        claims.take(self.board, PC, "b")
        waiting = self.background("a")
        until(lambda: self.waiting() == ["a"])
        self.assertEqual(claims.main(["release", "--all", "--by", "a"], io.StringIO(), self.environ()), 0)
        self.assertEqual(self.waiting(), ["a"])                  # everything it holds is not the run it still waits with
        self.assertEqual(claims.main(["release", PC, "--by", "a"], io.StringIO(), self.environ()), 0)
        said = waiting.communicate(timeout=30)[1]
        self.assertEqual(waiting.returncode, claims_run.NEVER_RAN)
        self.assertIn("given up", said)

    def test_a_name_in_use_by_another_running_session_is_refused(self):
        self.put({"by": "a", "session": agent_programs.current({"CLAUDE_CODE_SESSION_ID": "other", "CLAUDE_PID": str(os.getppid())})})
        code, said = self.run_it("a", session="mine")
        self.assertEqual(code, claims_run.NEVER_RAN)
        self.assertIn("in use by another session", said)


class Damage(RunTests):
    def test_a_damaged_line_is_set_aside_and_each_waiting_run_puts_itself_back(self):
        claims.take(self.board, PC, "x")
        waiting = [self.background("a"), self.background("b")]
        until(lambda: len(self.waiting()) == 2)
        before = {e["by"]: e["joined"] for e in self.line()["line"]}
        claims_run.line_file(self.board).write_bytes(b"\0" * 500)
        until(lambda: len([p for p in self.folder.iterdir() if claims.SET_ASIDE in p.name]) == 1)
        after = until(lambda: (lambda e: len(e) == 2 and e)({e["by"]: e["joined"] for e in self.line()["line"]}))
        self.assertEqual(after, before)
        self.assertGreater(self.line()["next"], 1_000_000)
        claims.release(self.board, PC, "x")
        for one in waiting:
            one.communicate(timeout=30)
        self.assertEqual(sorted(self.done()), ["/a", "/b", "a", "b"])

    def test_nobody_takes_a_turn_while_the_line_comes_together(self):
        self.put({"by": "a"})
        line = {**self.line(), "restarted": ago()}
        claims_run._write_line(self.board, line)
        with mock.patch.object(claims_run, "SETTLE_LOOKS_S", 60), claims_run.change(self.board) as books:
            self.assertIsNone(claims_run.settle(books, PC, {}))
        with mock.patch.object(claims_run, "SETTLE_LOOKS_S", 0), claims_run.change(self.board) as books:
            self.assertEqual(claims_run.settle(books, PC, {})["by"], "a")

    def test_a_damaged_board_is_mended_while_a_run_waits(self):
        claims.take(self.board, "row 1", "x")
        claims.take(self.board, PC, "x")
        claims.take(self.board, "row 2", "x")
        waiting = self.background("a")
        until(self.waiting)
        self.board.write_bytes(b"\0" * 300)
        until(lambda: claims.board_or_copy(self.board)[1] is None)
        self.assertTrue(any(claims.SET_ASIDE in p.name for p in self.folder.iterdir()))
        self.assertEqual(self.has()["by"], "x")
        claims.release(self.board, PC, "x")
        waiting.communicate(timeout=30)
        self.assertEqual(waiting.returncode, 0)

    def test_the_list_says_the_line_cannot_be_told(self):
        claims.take(self.board, "row 1", "x")
        claims_run.line_file(self.board).write_text("{", encoding="utf-8")
        out = io.StringIO()
        self.assertEqual(claims.main(["list"], out, self.environ()), 0)
        self.assertIn("The line cannot be told", out.getvalue())


class HowItStands(RunTests):
    def test_usual_is_the_middle_of_the_last_five_that_passed(self):
        def ran(minutes, passed=True, key="k"):
            return {"key": key, "passed": passed, "began": ago(minutes=minutes), "ended": ago()}
        self.assertIsNone(claims_run.usual_minutes([ran(5, False), ran(5, key="other")], "k"))
        self.assertEqual(claims_run.usual_minutes([ran(90), ran(1), ran(2), ran(3), ran(60), ran(4), ran(99, False)], "k"), 3)

    def test_the_list_says_who_has_it_who_waits_and_what_looks_stuck(self):
        run = {"id": "r", "pid": os.getpid(), "seen": ago(), "began": ago(minutes=40), "key": "k", "place": {"id": "r", "joined": 0}}
        self.put({"by": "b", "after": ["c"]}, {"by": "c"}, {"by": "d", "kept": "failed", "keptUntil": ago(minutes=-30)},
                 {"by": "e", "runner": {"pid": gone_pid(), "seen": ago()}},
                 runs=[{"key": "k", "passed": True, "began": ago(minutes=70), "ended": ago(minutes=60)}],
                 held=[{"what": PC, "by": "a", "taken": ago(minutes=40), "run": run}])
        out = io.StringIO()
        claims.main(["list", "--json"], out, self.environ())
        found = json.loads(out.getvalue())["data"]["lines"][0]
        self.assertTrue(found["holder"]["stuck"])
        self.assertEqual([w["by"] for w in found["waiting"]], ["c", "b", "d", "e"])
        self.assertEqual([w["stuck"] for w in found["waiting"]], [False, False, True, True])
        out = io.StringIO()
        claims.main(["list"], out, self.environ())
        for words in ("looks stuck", "its run failed; its place is kept until", "nobody waits there now", "the longest wait of those left"):
            self.assertIn(words, out.getvalue())

    def test_a_session_hears_of_its_place_as_it_starts(self):
        self.put({"by": "a", "runner": {"pid": gone_pid(), "seen": ago()},
                  "session": {"program": "claude-code", "id": "a", "pid": gone_pid(), "seen": ago()}})
        out = io.StringIO()
        claims.main(["mine", "--session-start"], out, self.environ("a"))
        self.assertIn("Its places in line", out.getvalue())


class Courtesy(RunTests):
    """--let-pass, and the PC a run was on (1.384.0)."""

    def test_it_lets_the_one_it_named_go_first(self):
        # Another that joined later stands in the line; this one gives way to it, and the list says so.
        self.put({"by": "big", "lets": ["small"]}, {"by": "small"})
        found = claims_run.standing(claims.read_board(self.board), self.line(), PC, {})
        self.assertEqual([w["by"] for w in found["waiting"]], ["small", "big"])
        self.assertIn("it lets small go first while it can", found["waiting"][1]["why"])
        # Once small is not running there, the courtesy is over by itself.
        self.put({"by": "small", "runner": {"pid": gone_pid(), "seen": ago()}})
        code, said = self.run_it("big", "--let-pass", "small")
        self.assertEqual((code, self.done()), (0, ["big", "/big"]), said)

    def test_nobody_of_that_name_is_said_and_holds_nothing_up(self):
        code, said = self.run_it("big", "--let-pass", "small")
        self.assertEqual((code, self.done()), (0, ["big", "/big"]))
        self.assertIn("nobody to let past yet", said)

    def test_a_run_says_its_pc_and_another_pcs_is_not_called_ended(self):
        self.run_it("a")
        self.assertEqual(self.line()["runs"][-1]["pc"]["id"], this_pc.identity())
        run = {"pid": gone_pid(), "seen": ago()}
        self.assertTrue(claims_run.left_behind({"run": run}))
        self.assertFalse(claims_run.left_behind({"run": {**run, "pc": {"id": "another", "name": "SERVER"}}}))
        self.assertTrue(claims_run.left_behind({"run": {**run, "seen": ago(days=2), "pc": {"id": "another"}}}))


class MainHolds(unittest.TestCase):
    def test_the_newest_version_on_main_is_read_once_until_main_moves(self):
        asked, commit = [], ["c1"]
        logs = {"c1": "# Log\n\n## [Unreleased]\n\n## [1.9.0] - 2026-01-01\n\n- **X**\n", "c2": "## [1.10.0] - 2026-01-02\n\n## [1.9.0]\n"}

        def git(folder, *words):
            asked.append(words[0])
            if words[0] == "rev-parse":
                return None if words[-1] == "origin/HEAD" else commit[0] + "\n"
            return logs[words[1].split(":")[0]] if words[0] == "show" else ""

        now = [0.0]
        main = claims_run.Main({"kit": (Path("x"), "CHANGELOG.md")}, git, lambda: now[0])
        self.assertEqual(main.landed(["kit 1.9.0", "somebody", "other 1.0.0"]), {"kit": "1.9.0"})
        self.assertEqual(main.landed(["kit 1.9.0"]), {"kit": "1.9.0"})
        self.assertEqual((asked.count("fetch"), asked.count("show")), (1, 1))
        commit[0], now[0] = "c2", 500.0
        self.assertEqual(main.landed(["kit 1.9.0"]), {"kit": "1.10.0"})
        self.assertEqual(asked.count("fetch"), 2)

    def test_what_a_wait_means(self):
        from phobos_modkit import products
        kit = products.Product("phobos-modkit", "tool", ("Phobos ModKit",), "CHANGELOG.md", repository="phobos-modkit")
        known = claims.Known.of({"phobos-modkit": [kit]})
        self.assertEqual(claims_run.meaning("Phobos  ModKit v1.365.0", known), "phobos-modkit 1.365.0")
        self.assertEqual(claims_run.meaning("GS-s6 build", known), "gs-s6 build")
        with self.assertRaises(claims_run.NeverRan):
            claims_run.meaning("Nonsense 1.0.0", known, True)
        self.assertEqual(claims_run.meaning("some tool 1.0.0", claims.Known(), True), "some tool 1.0.0")


if __name__ == "__main__":
    unittest.main()
