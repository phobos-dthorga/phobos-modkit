"""claims: a claim knows its agent session (1.364.0; phobos-companion docs/session-coordination.md, SC12 to SC19): running, not running or
cannot tell; one name for one running session; what a session still holds, said as it starts."""
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import agent_programs, agent_setup, claims, file_lock

NOW = datetime.now(timezone.utc)      # set again as these tests begin: on GitHub the whole suite is loaded minutes before


def setUpModule():
    global NOW
    NOW = datetime.now(timezone.utc)


def claude(identity, pid=None, seen=None):
    return agent_programs.current({"CLAUDE_CODE_SESSION_ID": identity, "CLAUDE_PID": str(pid or os.getpid())}, seen)


def gone_pid():
    """The number of a process that has ended."""
    done = subprocess.Popen([sys.executable, "-c", ""])
    done.wait()
    return done.pid


class Sleeper:
    """Another process that runs while the block does: a second session's."""

    def __enter__(self):
        self.process = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"], stdin=subprocess.PIPE)
        return self.process.pid

    def __exit__(self, *_):
        self.process.stdin.close()
        self.process.wait()


class ProgramTests(unittest.TestCase):
    def test_every_row_names_its_program_and_where_its_id_is(self):
        rows = agent_programs.programs()
        self.assertEqual(len({r["id"] for r in rows}), len(rows))
        for row in rows:
            self.assertTrue(row["name"] and row["session"] and row["source"], row)

    def test_the_session_is_read_from_the_environment(self):
        found = claude("abc", 77)
        self.assertEqual((found["program"], found["id"], found["pid"]), ("claude-code", "abc", 77))
        self.assertEqual(agent_programs.name_of(found), "Claude Code")
        codex = agent_programs.current({"CODEX_THREAD_ID": "t1"})
        self.assertEqual((codex["program"], "pid" in codex), ("codex", False))
        self.assertIsNone(agent_programs.current({}))
        asking = lambda data, **environ: (agent_programs.asking(data, environ) or {}).get("id")
        self.assertEqual(asking({"session_id": "a"}, CLAUDE_CODE_SESSION_ID="a"), "claude-code")
        for data in ({"session_id": "b"}, {"conversation_id": "a"}, {}, None, [], {"session_id": ["a"]}):
            self.assertIsNone(asking(data, CLAUDE_CODE_SESSION_ID="a"), data)
        self.assertIsNone(asking({"session_id": "t1"}, CODEX_THREAD_ID="t1"))          # its silence is not read yet
        self.assertIsNone(agent_programs.current({"CLAUDE_CODE_SESSION_ID": " "}))
        self.assertNotIn("pid", agent_programs.current({"CLAUDE_CODE_SESSION_ID": "a", "CLAUDE_PID": "none"}))

    def test_alive_gone_and_no_number(self):
        with Sleeper() as pid:
            self.assertEqual(agent_programs.state(claude("a", pid, NOW + timedelta(minutes=1))), "running")
        self.assertEqual(agent_programs.state(claude("a", gone_pid())), "notRunning")
        self.assertEqual(agent_programs.state(agent_programs.current({"CODEX_THREAD_ID": "t1"})), "unknown")
        self.assertEqual(agent_programs.state(None), "unknown")

    @unittest.skipUnless(sys.platform == "win32" or Path("/proc/stat").exists(), "this system does not say when a process began")
    def test_a_number_given_to_another_program_is_told_apart(self):
        with Sleeper() as pid:
            self.assertAlmostEqual(file_lock.began(pid), datetime.now().timestamp(), delta=30)
            self.assertEqual(agent_programs.state(claude("a", pid, NOW - timedelta(days=2))), "notRunning")

    def test_the_same_process_seen_later_with_another_session_is_a_cleared_one(self):
        with Sleeper() as pid:
            first, second = claude("a", pid, NOW + timedelta(minutes=1)), claude("b", pid, NOW + timedelta(minutes=2))
            self.assertEqual(agent_programs.state(first, [first, second]), "notRunning")
            self.assertEqual(agent_programs.state(second, [first, second]), "running")


class SessionClaimTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.board = Path(self.temp.name) / "claims.json"

    def cli(self, identity, *argv, pid=None):
        environ = {"PHOBOS_CLAIMS": str(self.board), "PHOBOS_COMPANION_GAMES": str(self.board) + ".none"}
        if identity:
            environ.update({"CLAUDE_CODE_SESSION_ID": identity, "CLAUDE_PID": str(pid or os.getpid())})
        out = io.StringIO()
        return claims.main(list(argv), out, environ, cwd=self.temp.name), out.getvalue()

    def data(self, *args, **kwargs):
        code, text = self.cli(*args, **kwargs)
        return code, json.loads(text)["data"]

    def test_a_claim_keeps_its_session_and_the_list_says_whether_it_runs(self):
        self.cli("a", "take", "row 1", "--by", "one")
        self.cli("b", "take", "row 2", "--by", "two", pid=gone_pid())
        self.cli(None, "take", "row 3", "--by", "three")
        found = {c["what"]: c["state"] for c in self.data("a", "list", "--json")[1]["claims"]}
        self.assertEqual(found, {"row 1": "running", "row 2": "notRunning", "row 3": "unknown"})
        text = self.cli("a", "list")[1]
        self.assertIn("it may be resumed", text)
        self.assertIn("cannot tell", text)

    def test_one_session_under_two_names_is_one_session(self):
        self.cli("a", "take", "row 1", "--by", "one")
        self.assertEqual(self.cli("a", "take", "row 1", "--by", "one again")[0], 0)
        self.assertEqual(self.cli("a", "release", "row 1", "--by", "one")[0], 0)
        self.assertEqual(self.data("a", "list", "--json")[1]["claims"], [])

    def test_a_name_in_use_by_another_running_session_is_refused(self):
        with Sleeper() as pid:
            self.cli("a", "take", "row 1", "--by", "one", pid=pid)
            for change in (["take", "row 2"], ["take", "row 1"], ["release", "row 1"], ["release", "--all"]):
                code, text = self.cli("b", *change, "--by", "one")
                self.assertEqual(code, claims.EXIT_REFUSED, change)
                self.assertIn("in use by another session, running since", text)
            self.assertEqual(self.cli("b", "release", "row 1", "--by", "one", "--force")[0], 0)

    def test_a_name_whose_session_is_not_running_may_be_taken_up_again(self):
        self.cli("a", "take", "row 1", "--by", "one", pid=gone_pid())
        self.assertEqual(self.cli("b", "take", "row 1", "--by", "one")[0], 0)
        self.assertEqual(claims.read_board(self.board)[0]["session"]["id"], "b")

    def test_a_refusal_says_whether_the_holder_runs(self):
        self.cli("a", "take", "row 1", "--by", "one", pid=gone_pid())
        code, text = self.cli("b", "take", "row 1", "--by", "two")
        self.assertEqual(code, claims.EXIT_REFUSED)
        self.assertIn("whose session is not running", text)

    def test_letting_everything_go_never_takes_another_sessions_claims_or_its_own_by_mistake(self):
        self.cli("a", "take", "row 1", "--by", "one", pid=gone_pid())
        self.cli("b", "take", "row 2", "--by", "two")
        self.cli("b", "take", "row 3", "--by", "two, second name")
        self.assertEqual([c["what"] for c in self.data("b", "release", "--all", "--by", "one", "--json")[1]["released"]], ["row 1"])
        self.assertEqual([c["what"] for c in self.data("b", "release", "--all", "--by", "two", "--json")[1]["released"]],
                         ["row 2", "row 3"])

    def test_a_resumed_session_is_seen_again_on_all_its_claims(self):
        self.cli("a", "take", "row 1", "--by", "one", pid=gone_pid())
        self.cli("a", "take", "row 2", "--by", "one")
        self.assertEqual({c["state"] for c in self.data("a", "list", "--json")[1]["claims"]}, {"running"})

    def test_an_older_kit_that_writes_the_board_keeps_the_session(self):
        self.cli("a", "take", "row 1", "--by", "one")
        # What an older kit does: every claim read is written back whole, and its own has no session.
        kept = [*claims.read_board(self.board), {"what": "row 2", "by": "old", "taken": NOW.isoformat()}]
        self.board.write_text(json.dumps({"format": 1, "claims": kept}), encoding="utf-8")
        self.assertEqual({c["what"]: c["state"] for c in self.data("a", "list", "--json")[1]["claims"]},
                         {"row 1": "running", "row 2": "unknown"})

    def test_a_starting_session_hears_what_it_holds_and_nothing_otherwise(self):
        self.assertEqual(self.cli("a", "mine", "--session-start"), (0, ""))
        self.assertEqual(self.cli(None, "mine", "--session-start"), (0, ""))
        self.cli("a", "take", "row 1", "--by", "one", pid=gone_pid())
        self.assertEqual(self.cli("b", "mine", "--session-start"), (0, ""))
        before = self.board.read_bytes()
        self.assertIn("row 1", self.cli("a", "mine")[1])
        self.assertNotIn(agent_setup.typed(), self.cli("a", "mine")[1])
        self.assertEqual(self.board.read_bytes(), before)
        self.assertIn("row 1", self.cli("a", "mine", "--session-start")[1])
        self.assertIn(agent_setup.begins(), self.cli("a", "mine", "--session-start")[1])
        self.assertNotIn(agent_setup.typed(), json.dumps(self.data("a", "mine", "--session-start", "--json")))
        self.assertEqual(self.data("a", "list", "--json")[1]["claims"][0]["state"], "running")

    def test_a_program_without_an_id_asks_by_name(self):
        self.cli(None, "take", "row 1", "--by", "one")
        self.assertEqual(self.cli(None, "mine")[0], claims.EXIT_REFUSED)
        self.assertIn("row 1", self.cli(None, "mine", "--by", "one")[1])


if __name__ == "__main__":
    unittest.main()
