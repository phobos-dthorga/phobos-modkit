"""agent_setup: the lines a person adds to Claude Code's settings: whether they are there, and whether they do what they say when run as a
hook runs them, from any folder. No settings of this PC are read."""
import contextlib
from datetime import datetime, timezone
import io
import json
import os
import re
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import support
from phobos_modkit import agent_setup, away, decisions, mcp, messages, sessions_report


class SetUpTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base / "claude"
        self.home.mkdir()
        self.environ = support.isolated_environ(self.base, PHOBOS_CLAIMS=str(self.base / "claims.json"), CLAUDE_CONFIG_DIR=str(self.home),
                                                PHOBOS_DECISIONS=str(self.base / "answers"), PHOBOS_COMPANION_GAMES=str(self.base / "none.json"))

    def write(self, told, name="settings.json"):
        (self.home / name).write_text(json.dumps(told), encoding="utf-8")

    def state(self):
        return {p["id"]: p["set"] for p in agent_setup.look(self.environ)["parts"]}

    def test_nothing_there(self):
        self.assertEqual(self.state(), {"away": False, "answers": False, "notes": False, "holds": False, "messages": False})
        out = io.StringIO()
        self.assertEqual(sessions_report.main(["setup"], out, self.environ), 0)
        self.assertIn("5 of 5 parts are not set up", out.getvalue())

    def test_the_lines_themselves_are_known_again(self):
        told = agent_setup.look(self.environ)
        self.write(json.loads(told["lines"]))
        after = agent_setup.look(self.environ)
        self.assertEqual({p["set"] for p in after["parts"]}, {True})
        self.assertIsNone(after["lines"])

    def test_the_older_lines_and_those_through_a_shell_are_known(self):
        card = {"matcher": "AskUserQuestion|ExitPlanMode", "hooks": [{"type": "command", "command": "node", "args": ["D:/kit/claude-hooks/while-away.js"]}]}
        start = {"hooks": [{"type": "command", "command": 'cd "D:/kit/python" && python -m phobos_modkit decisions brief --root "$X" || true'}]}
        self.write({"hooks": {"PreToolUse": [card], "SessionStart": [start]}})
        self.assertEqual(self.state(), {"away": False, "answers": True, "notes": False, "holds": False, "messages": False})   # a permission would still wait
        self.write({"hooks": {"PreToolUse": [card], "PermissionRequest": [{"hooks": card["hooks"]}]}})
        self.assertTrue(self.state()["away"])
        self.write({"hooks": {"PreToolUse": [{**card, "matcher": "Bash"}], "PermissionRequest": [{"hooks": card["hooks"]}]}})
        self.assertFalse(self.state()["away"])                    # asked of another tool

    def test_matchers_are_read_as_claude_code_reads_them(self):
        takes = agent_setup._takes
        for matcher, card, plan in ((None, 1, 1), ("*", 1, 1), ("AskUserQuestion", 1, 0), ("AskUserQuestion, ExitPlanMode", 1, 1), ("Ask", 0, 0),
                                    ("^(Ask|Exit)", 1, 1), (".*", 1, 1), ("^(?!AskUserQuestion)", 0, 1), ("(", 0, 0), (7, 0, 0)):
            self.assertEqual((takes(matcher, "AskUserQuestion"), takes(matcher, "ExitPlanMode")), (bool(card), bool(plan)), matcher)
        hooks = agent_setup.lines(["away"])["hooks"]
        one = hooks["PreToolUse"][0]
        self.write({"hooks": {**hooks, "PreToolUse": [{**one, "matcher": "AskUserQuestion"}, {**one, "matcher": "ExitPlanMode"}]}})
        self.assertTrue(self.state()["away"])                     # a group for each

    def test_a_hook_that_does_only_some_of_it_does_not_count(self):
        def state(part, event, **more):
            told = agent_setup.lines([part])
            group = told["hooks"][event][0]
            group["matcher"] = more.pop("matcher", group.get("matcher"))
            group["hooks"][0].update(more)
            self.write(told)
            return self.state()[part]
        self.assertTrue(state("away", "PermissionRequest"))
        self.assertFalse(state("away", "PermissionRequest", matcher="Bash"))
        self.assertFalse(state("away", "PreToolUse", **{"async": True}))
        self.assertFalse(state("away", "PreToolUse", **{"if": "Bash(git *)"}))
        self.assertFalse(state("away", "PreToolUse", type="prompt"))
        self.assertTrue(state("answers", "SessionStart", matcher="startup|resume|compact"))
        self.assertFalse(state("answers", "SessionStart", matcher="compact"))
        for root, right in (("D:/one/other", False), ("$CLAUDE_PROJECT_DIR", True), (".", True)):
            self.assertEqual(state("answers", "SessionStart", args=["-m", "phobos_modkit", "decisions", "brief", "--root", root]), right, root)

    def test_every_hook_turned_off_is_none_set_up(self):
        told = agent_setup.lines([part[0] for part in agent_setup.PARTS])
        self.write({**told, "disableAllHooks": True})
        self.assertEqual(set(self.state().values()), {False})
        out = io.StringIO()
        sessions_report.main(["setup"], out, self.environ)
        self.assertIn("turn every hook off (disableAllHooks)", out.getvalue())
        out = io.StringIO()
        away.main(["show"], out, self.environ, idle=lambda: 0)
        self.assertIn("turn every hook off (disableAllHooks)", out.getvalue())
        repo = self.base / "my-mods"
        (repo / ".claude").mkdir(parents=True)
        (repo / ".claude" / "settings.json").write_text('{"disableAllHooks": false}', encoding="utf-8")
        self.assertTrue(agent_setup.set_up("answers", self.environ, repo))       # the nearer file is right

    def test_the_lines_are_printed_as_they_must_be_run(self):
        """The home folder inside a path is never ~ there: a hook is started without a shell, which alone would know what that is."""
        for more in ((), ("--json",)):
            out = io.StringIO()
            with mock.patch.object(Path, "home", return_value=Path(sys.executable).parent):
                self.assertEqual(sessions_report.main(["setup", *more], out, self.environ), 0)
            self.assertNotIn("~", out.getvalue())

    def test_a_command_named_to_a_session_can_be_typed_from_any_folder(self):
        """A session of someone who has only D'thorga Companion knows no `python -m phobos_modkit`: each command is told whole."""
        begin = shlex.split(agent_setup.typed())
        run = lambda *words: subprocess.run([*begin, *words], capture_output=True, cwd=self.base, timeout=60, stdin=subprocess.DEVNULL,
                                            env={**os.environ, **{k: v for k, v in self.environ.items() if v is not None}, "PYTHONPATH": ""})
        self.assertEqual(run("claims", "list").returncode, 0)
        self.assertEqual(run("claims", "--what").returncode, 2)          # how a command ended is passed on: `claims run` is chained on it
        told = agent_setup.look(self.environ)
        self.assertEqual(told["told"].count(agent_setup.typed()), 4)
        self.assertEqual(Path(told["toldFile"]), self.home / "CLAUDE.md")
        for line in told["told"].splitlines():
            if line.startswith("  - `") and "COMMAND" not in line and "ITS NAME" not in line:
                self.assertEqual(run(*shlex.split(line[5:-1])[len(begin):]).returncode, 0, line)
        with mock.patch.object(sys, "executable", str(self.base / "bundled" / "python.exe")):
            (self.base / "bundled").mkdir()
            (self.base / "bundled" / "python314._pth").write_text("", encoding="utf-8")
            self.assertTrue(agent_setup.typed().endswith('/bundled/python.exe" -m phobos_modkit'), agent_setup.typed())

    def test_what_goes_through_the_reports_server_names_no_path_to_run(self):
        """The server hides the home folder in all that is said, and a line with ~ in it never runs."""
        told = lambda: mcp.run_report(["sessions", "setup", "--json"], str(self.base), environ={**os.environ, **{k: v for k, v in self.environ.items() if v is not None}})
        code, out, err = told()
        self.assertEqual(code, 0, err)
        self.assertNotRegex(out, r"[/\\]" + re.escape(Path(sys.executable).name))    # its bare name alone is a word: the plugin's option is "python"
        self.assertIn("Sessions page", out)
        with mock.patch.dict(os.environ, {agent_setup.SERVED: "1"}):
            self.assertEqual((agent_setup.begins(), agent_setup.with_begins("# A\n\nb")), ("", "# A\n\nb"))

    def test_a_games_list_that_does_not_read_is_no_reason_to_refuse(self):
        Path(self.environ["PHOBOS_COMPANION_GAMES"]).write_text("{ cut", encoding="utf-8")
        out = io.StringIO()
        self.assertEqual(sessions_report.main(["setup", "--json"], out, self.environ), 0)
        self.assertTrue(json.loads(out.getvalue())["data"]["lines"])

    def test_what_is_not_as_expected_is_no_fault(self):
        for told in ([], {"hooks": []}, {"hooks": {"PreToolUse": {}}}, {"hooks": {"PreToolUse": [None, {"hooks": None}, {"hooks": ["x", {}]}]}}):
            self.write(told)
            self.assertFalse(any(self.state().values()), told)
        (self.home / "settings.json").write_text("{ cut", encoding="utf-8")
        self.assertEqual(set(self.state().values()), {None})

    def test_a_repository_may_hold_its_own(self):
        repo = self.base / "my-mods"
        (repo / ".claude").mkdir(parents=True)
        self.assertFalse(agent_setup.set_up("answers", self.environ, repo))
        (repo / ".claude" / "settings.local.json").write_text(json.dumps(agent_setup.lines(["answers"])), encoding="utf-8")
        self.assertTrue(agent_setup.set_up("answers", self.environ, repo))
        self.assertTrue(agent_setup.look(self.environ, [repo])["parts"][1]["set"])
        self.assertFalse(agent_setup.look(self.environ, [repo, self.base])["parts"][1]["set"])

    def run_hook(self, event, data, folder, known={"CLAUDE_CODE_SESSION_ID": "s"}):
        """Every hook of an event, run as Claude Code does: its program with its words, the event on standard input."""
        said = []
        for group in agent_setup.lines([part[0] for part in agent_setup.PARTS])["hooks"][event]:
            for hook in group["hooks"]:
                done = subprocess.run([hook["command"], *hook["args"]], input=json.dumps(data).encode(), capture_output=True, cwd=folder, timeout=60,
                                      env={**os.environ, **{k: v for k, v in self.environ.items() if v is not None}, "PYTHONPATH": "", **known})
                self.assertEqual(done.returncode, 0, done.stderr)
                said.append(done.stdout.decode("utf-8"))
        return said

    def test_a_fault_never_blocks_what_the_hook_was_asked_about(self):
        """Claude Code takes an end with 2 as "no", and Python ends so by itself where the file it is to run is gone."""
        hook = agent_setup.lines(["away"])["hooks"]["PreToolUse"][0]["hooks"][0]
        kit = str(support.ROOT / "python")
        if kit not in hook["args"]:
            self.skipTest("a bundled Python knows its own kit")
        run = lambda args: subprocess.run([hook["command"], *args], input=b"{}", capture_output=True, cwd=self.base, timeout=60,
                                          env={**os.environ, **{k: v for k, v in self.environ.items() if v is not None}, "PYTHONPATH": ""}).returncode
        self.assertEqual(run([str(self.base / "gone") if a == kit else a for a in hook["args"]]), 1)
        self.assertEqual(run([*hook["args"], "--what"]), 1)
        self.assertEqual(run([*hook["args"][:-1], "judged"]), 1)
        out = io.StringIO()
        with contextlib.redirect_stderr(out):
            self.assertEqual(away.main(["judge", "--what"], out, self.environ), 1)
            self.assertEqual(away.main(["show", "--what"], out, self.environ), 2)
        (self.base / "json.py").write_text("raise SystemExit(2)", encoding="utf-8")              # the session's own folder is not looked in
        self.assertEqual(run(hook["args"]), 0)

    def test_a_message_is_told_of_at_each_event_and_by_nobody_else(self):
        """At its next step, as it is written to and as it starts: who left it and the command that prints it, once, and never a word of it."""
        self.assertTrue(set(agent_setup.lines([agent_setup.MESSAGES])["hooks"]) == set(messages.EVENTS))
        self.write(agent_setup.lines([agent_setup.MESSAGES]))
        to = {"program": "claude-code", "id": "s", "name": "Boats"}
        for event in ("PostToolBatch", "UserPromptSubmit", "SessionStart"):
            messages._keep(self.environ, {"kind": messages.PERSON}, to, f"The lamp is blue: {event}", datetime.now(timezone.utc))
            asked = {"hook_event_name": event, "session_id": "s", "cwd": str(self.base)}
            elsewhere = {"CLAUDE_CODE_SESSION_ID": "", "CODEX_THREAD_ID": ""}
            self.assertEqual("".join(self.run_hook(event, asked, self.base, elsewhere)), "", event)
            said = self.run_hook(event, asked, self.base)[-1]
            self.assertIn("messages read", json.loads(said)["hookSpecificOutput"]["additionalContext"])
            self.assertNotIn("lamp", said)
            self.assertNotIn("messages read", self.run_hook("PostToolBatch", {**asked, "hook_event_name": "PostToolBatch"}, self.base)[-1])

    def test_the_lines_work_from_any_folder(self):
        repo = self.base / "my-mods"
        (repo / "config").mkdir(parents=True)
        (repo / ".git").mkdir()
        (repo / "src").mkdir()
        self.assertEqual(self.run_hook("SessionStart", {}, repo / "src"), ["", "", "", ""])             # nothing waits, so nothing is said
        (repo / "config" / "decisions.json").write_text(away.EXAMPLE, encoding="utf-8")
        decisions.answer(repo, "save-format", "json", environ=self.environ)
        said = self.run_hook("SessionStart", {}, repo / "src")[0]
        label = next(o["label"] for d in decisions.listed(repo, self.environ) for o in d["options"] if o["id"] == "json")
        self.assertIn(f"ANSWERED {label}", said)                                                 # the answer itself, and how to ask for more
        self.assertIn(agent_setup.typed(), said)
        elsewhere = {"CLAUDE_CODE_SESSION_ID": "", "CODEX_THREAD_ID": ""}
        self.assertEqual(self.run_hook("SessionStart", {}, repo / "src", elsewhere), ["", "", "", ""])          # another program reads the same file
        away.press(True, self.environ)
        card = {"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion", "session_id": "s", "cwd": str(repo)}
        said, = self.run_hook("PreToolUse", card, repo)
        self.assertEqual(json.loads(said)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.run_hook("PreToolUse", card, repo, elsewhere), [""])
        said, = self.run_hook("PermissionRequest", {**card, "hook_event_name": "PermissionRequest", "tool_name": "Bash"}, repo)
        self.assertEqual(json.loads(said)["hookSpecificOutput"]["decision"]["behavior"], "deny")

    def test_a_start_up_line_is_one_plain_command(self):
        """The kit by its folder alone, from any folder: what every shell reads alike, and what each program is told."""
        def start(*words, session="s"):
            return subprocess.run([sys.executable, str(support.ROOT / "python"), *words, "--session-start"], capture_output=True, cwd=self.base, timeout=60,
                                  stdin=subprocess.DEVNULL, env={**os.environ, **{k: v for k, v in self.environ.items() if v is not None},
                                                                 "CLAUDE_CODE_SESSION_ID": session, "CODEX_THREAD_ID": ""})
        done = start("rules", "traps")
        self.assertEqual((done.returncode, done.stdout.decode("utf-8").split("\n")[0].startswith("# Traps")), (0, True), done.stderr)
        for words in (("rules", "traps"), ("decisions", "brief"), ("screen-notes", "brief"), ("claims", "mine"), ("design-progress", "queue-brief")):
            done = start(*words, session="")
            self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""), words)


if __name__ == "__main__":
    unittest.main()
