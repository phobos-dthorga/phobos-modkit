"""sessions: the board, the line and Claude Code's own files joined into one list of sessions; and `claims next`, the person's own press.
Everything is written here: no agent program runs, and no process of this PC is looked at but this one."""
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import support
from phobos_modkit import agent_setup, claims, claims_run, sessions_report

NOW = datetime.now(timezone.utc)
PC = "PC heavy run"


def at(minutes):
    return (NOW - timedelta(minutes=minutes)).isoformat(timespec="seconds")


class SessionsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.board, self.own = self.base / "claims.json", self.base / "claude" / "sessions"
        self.own.mkdir(parents=True)
        self.environ = support.isolated_environ(self.base, PHOBOS_CLAIMS=str(self.board), CLAUDE_CONFIG_DIR=str(self.base / "claude"),
                                                PHOBOS_CLEAN_COPIES=str(self.base / "copies"), PHOBOS_COMPANION_GAMES=str(self.base / "none.json"))
        main = mock.patch.object(claims_run.Main, "of", lambda environ=None: claims_run.Main({}))
        main.start()
        self.addCleanup(main.stop)

    def session(self, name):
        return {"program": "claude-code", "id": f"s-{name}", "pid": os.getpid(), "seen": at(1)}

    def file(self, name, status="busy", number=None, **more):
        """One of Claude Code's own files, for a session of this name."""
        told = {"pid": os.getpid(), "sessionId": f"s-{name}", "cwd": "D:/repos/my-mods", "name": f"{name} in full", "status": status,
                "startedAt": int((NOW - timedelta(hours=1)).timestamp() * 1000), "statusUpdatedAt": int((NOW - timedelta(minutes=7)).timestamp() * 1000), **more}
        (self.own / f"{number or len(list(self.own.iterdir())) + 1}.json").write_text(json.dumps(told), encoding="utf-8")

    def put(self, *entries, holder=None, runs=()):
        waiting = [{"id": f"id-{name}", "what": PC, "by": name, "joined": n, "joinedAt": at(9), "after": after, "lands": [], "key": "k",
                    "session": self.session(name), "runner": {"pid": os.getpid(), "seen": at(1)}} for n, (name, after) in enumerate(entries, 1)]
        self.board.with_name("claims-line.json").write_text(json.dumps({"format": 1, "next": 99, "line": waiting, "runs": list(runs), "left": []}))
        if holder:
            claims.take(self.board, "a.txt", holder, session=self.session(holder))
            held = claims.read_board(self.board)
            run = {"id": "r", "began": at(2), "runner": {"pid": os.getpid(), "seen": at(1)}, "place": {"id": "r", "joined": 0}, "key": "k"}
            claims._write_board(self.board, [*held, {"what": PC, "by": holder, "taken": at(2), "session": self.session(holder), "run": run}])

    def show(self, idle=0):
        return sessions_report.show(self.environ, NOW, running=lambda pid, since=None: pid == os.getpid(), idle=lambda: idle)

    def told(self):
        return {s["name"]: s for s in self.show()["sessions"]}


class EverySessionOnce(SessionsTests):
    def test_each_kind(self):
        self.put(("beta", []), ("gamma", ["nobody here"]), holder="alpha")
        claims.take(self.board, "b.txt", "by hand")
        for name, status in (("alpha", "busy"), ("beta", "busy"), ("asks", "waiting"), ("done", "idle"), ("odd", "something new")):
            self.file(name, status)
        found = self.told()
        self.assertEqual({name: s["doing"] for name, s in found.items()},
                         {"alpha in full": "working", "beta in full": "line", "asks in full": "you", "done in full": "idle", "odd in full": "unknown",
                          "gamma": "line", "by hand": "unknown"})
        self.assertEqual(found["alpha in full"]["words"], f"has {PC}")
        self.assertEqual((found["alpha in full"]["typed"], found["alpha in full"]["holds"]), (["alpha"], ["a.txt"]))
        self.assertEqual(found["asks in full"]["since"], at(7))
        self.assertIn("nobody here", found["gamma"]["words"])
        told = self.show()
        self.assertEqual([s["doing"] for s in told["sessions"]][0], "you")
        self.assertEqual(told["counts"], {"you": 1, "working": 1, "line": 2, "idle": 1, "off": 0, "unknown": 2})

    def test_a_session_that_does_not_run_is_never_called_ended(self):
        claims.take(self.board, "a.txt", "closed", session={**self.session("closed"), "pid": 4_000_000})
        with mock.patch("phobos_modkit.agent_programs.state", lambda session, others=(): "notRunning"):
            found = self.told()["closed"]
        self.assertEqual((found["doing"], found["words"]), ("off", "not running"))

    def test_a_run_that_ended_gives_a_running_session_its_typed_name(self):
        run = {"id": "r", "what": PC, "by": "short name", "began": at(9), "ended": at(5), "passed": True, "session": self.session("alpha")}
        self.put(runs=[run, {**run, "by": "long gone", "session": self.session("gone")}])
        self.file("alpha", "idle")
        self.assertEqual({n: s["typed"] for n, s in self.told().items()}, {"alpha in full": ["short name"]})
        self.assertNotIn("session", self.show()["runs"][0])


class WhomAMessageReaches(SessionsTests):
    """1.382.0: why none can be left for a session, or None."""

    def test_only_one_with_our_lines_and_a_program_whose_hooks_are_known(self):
        self.file("alpha")
        self.put(("typed", []), ("other", []))
        line = self.board.with_name("claims-line.json")
        told = json.loads(line.read_text())
        told["line"][0]["session"] = None
        told["line"][1]["session"] = {"program": "codex", "id": "c-1"}
        line.write_text(json.dumps(told))
        why = lambda: {n: s["deaf"] for n, s in self.told().items()}
        self.assertEqual(why(), {"alpha in full": "lines", "typed": "id", "other": "program"})
        (self.base / "claude" / "settings.json").write_text(json.dumps(agent_setup.lines([agent_setup.MESSAGES])), encoding="utf-8")
        self.assertIsNone(why()["alpha in full"])


class ClaudeCodesOwnFiles(SessionsTests):
    def test_what_cannot_be_read_is_passed_over(self):
        self.file("good")
        (self.own / "7.json").write_text('{"pid": 1, "sess', encoding="utf-8")
        (self.own / "8.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": "s-tail", "name": None}) + '89}', encoding="utf-8")
        (self.own / "9.json").write_text("[]", encoding="utf-8")
        self.file("ended", pid=4_000_001)
        self.assertEqual(sorted(self.told()), ["A session with no name", "good in full"])
        self.assertFalse(self.show()["namesOnlyAsTyped"])

    def test_no_files_is_said_and_costs_only_names(self):
        self.put(("beta", []))
        (self.own / "1.json").write_text("no", encoding="utf-8")
        self.assertTrue(self.show()["namesOnlyAsTyped"])
        self.assertEqual(self.told()["beta"]["doing"], "line")
        self.own.joinpath("1.json").unlink()
        self.own.rmdir()
        self.assertTrue(self.show()["namesOnlyAsTyped"])

    def test_a_key_file_is_never_opened(self):
        self.file("good")
        (self.own / "5.key").write_text("secret", encoding="utf-8")
        (self.own / "settings.json").write_text("secret", encoding="utf-8")
        opened, real = [], Path.read_text
        with mock.patch.object(Path, "read_text", lambda path, *a, **k: opened.append(path.name) or real(path, *a, **k)):
            sessions_report.own_files(self.own, lambda *a: True)
        self.assertEqual(opened, ["1.json"])


class TheWholeReport(SessionsTests):
    def command(self, *words):
        out = io.StringIO()
        return sessions_report.main(list(words), out, self.environ), out.getvalue()

    def test_an_empty_pc_and_a_damaged_board(self):
        self.assertIn("# The PC is free; nobody waits", self.command("show")[1])
        claims.take(self.board, "a.txt", "alpha")
        claims.take(self.board, "b.txt", "alpha")
        self.board.write_bytes(b"\0\0")
        told = self.show()
        self.assertTrue(told["trouble"]["copy"])
        self.assertEqual(len(told["claims"]), 1)                 # the copy, one change behind
        self.board.with_name("claims-line.json").write_text("no")
        self.assertIn("does not read", self.show()["lineTrouble"])

    def test_where_nobody_uses_the_line_the_sessions_come_first(self):
        for name, status in (("alpha", "busy"), ("asks", "waiting"), ("done", "idle"), ("rests", "idle")):
            self.file(name, status)
        self.assertIn("# 4 sessions: 1 waits for you, 1 is working, 2 have finished their turn", self.command("show")[1])

    def test_a_session_its_program_gives_no_name_is_told_by_its_folder(self):
        self.file("alpha")
        file, = self.own.iterdir()
        file.write_text(json.dumps({k: v for k, v in json.loads(file.read_text(encoding="utf-8")).items() if k != "name"}), encoding="utf-8")
        self.assertEqual([s["name"] for s in self.show()["sessions"]], ["A session in my-mods"])

    def test_checkouts_with_no_games_list_and_with_a_damaged_one(self):
        code, said = self.command("checkouts", "--json")
        self.assertEqual((code, json.loads(said)["data"]["checkouts"]), (0, []))
        (self.base / "none.json").write_text("{ cut", encoding="utf-8")
        code, said = self.command("checkouts")
        self.assertEqual(code, 3)
        self.assertIn("could not be read", said)

    def test_a_worktree_with_unfinished_files_is_told_of(self):
        repo, tree = self.base / "my-swords", self.base / "a-sword"
        repo.mkdir()
        for words in (("init", "-q", "-b", "main"), ("-c", "user.email=me@example.org", "-c", "user.name=Me", "-c", "commit.gpgsign=false", "commit", "-q",
                      "--allow-empty", "-m", "first"), ("worktree", "add", "-q", "--detach", str(tree))):
            subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(repo), *words], check=True, capture_output=True, stdin=subprocess.DEVNULL)
        (tree / "blade.txt").write_text("sharp", encoding="utf-8")
        said = self.command("checkouts", "--root", str(repo))[1]
        self.assertIn("0 of 1 checkouts hold unfinished files, and 1 worktree beside them", said)
        self.assertIn("| my-swords | a-sword | 1 |", said)

    def test_away_is_in_it(self):
        self.assertEqual(self.show(idle=3600)["away"]["by"], "clock")
        self.assertEqual(self.show()["away"]["turned"], [])

    def test_checkouts(self):
        code, said = self.command("checkouts", "--root", str(support.ROOT), "--root", str(self.base), "--json")
        found = {c["repository"]: c for c in json.loads(said)["data"]["checkouts"]}
        self.assertEqual(code, 0)
        self.assertIn("no git checkout", found[self.base.name]["refusal"])
        self.assertTrue(any("files" in c for c in found.values()))


class PutNext(SessionsTests):
    def press(self, who):
        out = io.StringIO()
        return claims.main(["next", who], out, self.environ), out.getvalue()

    def order(self):
        return [(w["by"], w["marked"]) for w in self.show()["lines"][0]["waiting"]]

    def test_one_mark_at_a_time_and_a_second_press_takes_it_back(self):
        self.put(("a", []), ("b", []), ("c", []))
        self.assertEqual(self.press("id-c"), (0, "# c goes next\n\n"))
        self.assertEqual(self.order(), [("c", True), ("a", False), ("b", False)])
        self.press("B")
        self.assertEqual(self.order(), [("b", True), ("a", False), ("c", False)])
        self.assertIn("waits its usual turn again", self.press("b")[1])
        self.assertEqual(self.order(), [("a", False), ("b", False), ("c", False)])

    def test_never_past_a_stated_wait(self):
        self.put(("a", []), ("b", ["a"]), ("c", []))
        code, said = self.press("b")
        self.assertEqual(code, 0, said)                          # it can go once a has passed, and still goes after it
        self.assertEqual([w for w, _ in self.order()], ["a", "b", "c"])
        self.put(("a", []), ("b", ["nobody here"]))
        code, said = self.press("b")
        self.assertEqual(code, 3)
        self.assertIn("b cannot go yet", said)

    def test_nobody_of_that_name(self):
        self.put(("a", []))
        self.assertEqual(self.press("z")[0], 3)


if __name__ == "__main__":
    unittest.main()
