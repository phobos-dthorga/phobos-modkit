"""away: who counts as away, both ways on and off, and what a session is told. The time and the last key are handed in, so nothing waits and
nothing reads this PC's own."""
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import support
from phobos_modkit import agent_setup, away, decisions, claims

START = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
CARD = {"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion", "session_id": "s-1", "cwd": "D:/repos/my-mods",
        "tool_input": {"questions": [{"question": "A private question?", "header": "Secret"}]}}
PLAN = {**CARD, "tool_name": "ExitPlanMode", "tool_input": {"plan": "A private plan"}}
ASKED = {**CARD, "hook_event_name": "PermissionRequest", "tool_name": "Bash", "tool_input": {"command": "a private command"}}


class AwayTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.environ = support.isolated_environ(temp.name, PHOBOS_CLAIMS=str(Path(temp.name) / "claims.json"), CLAUDE_CODE_SESSION_ID="s-1")
        self.now = START

    def look(self, idle, minutes=0):
        """How it stands `minutes` later, the last key being `idle` minutes ago (None: this system cannot tell)."""
        self.now += timedelta(minutes=minutes)
        return away.look(self.environ, self.now, lambda: None if idle is None else idle * 60)

    def judge(self, data, idle):
        return away.judge(data, self.environ, self.now, lambda: None if idle is None else idle * 60)

    def command(self, *words, idle=0, stdin=None):
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", mock.Mock(buffer=io.BytesIO(json.dumps(stdin).encode()))):
            code = away.main(list(words), out, self.environ, self.now, lambda: None if idle is None else idle * 60)
        return code, out.getvalue()


class WhoIsAway(AwayTests):
    def test_by_the_clock_and_back_at_the_next_key(self):
        self.assertFalse(self.look(29)["away"])
        found = self.look(31)
        self.assertEqual((found["away"], found["by"], found["since"]), (True, "clock", "2026-12-30T11:29:00+00:00"))
        self.assertFalse(self.look(0, 1)["away"])

    def test_the_setting(self):
        for value, idle, wanted in (("15", 16, True), ("60", 31, False), ("60", 61, True), ("never", 600, False), ("nonsense", 31, True)):
            self.environ["PHOBOS_AWAY_AFTER"] = value
            self.assertEqual(self.look(idle)["away"], wanted, value)

    def test_a_press_outlasts_a_bumped_mouse_and_ends_with_the_morning(self):
        away.press(True, self.environ, self.now)
        self.assertEqual(self.look(0)["by"], "press")
        self.assertEqual(self.look(0, 180)["by"], "press")       # bumped three hours in
        self.assertEqual(self.look(1, 120)["by"], "press")       # and two hours after that
        self.assertEqual(self.look(200, 200)["by"], "press")
        self.assertFalse(self.look(0, 45)["away"])               # over four hours since the one before: the morning
        self.assertFalse(self.look(0, 1)["away"])

    def test_nobody_looked_all_night(self):
        away.press(True, self.environ, self.now)
        self.assertFalse(self.look(2, 480)["away"])

    def test_i_am_here(self):
        away.press(True, self.environ, self.now)
        away.press(False, self.environ, self.now)
        self.assertFalse(self.look(1, 1)["away"])

    def test_a_system_that_cannot_tell_has_only_the_press(self):
        self.assertFalse(self.look(None)["away"])
        away.press(True, self.environ, self.now)
        self.assertEqual(self.look(None, 900)["by"], "press")
        away.press(False, self.environ, self.now)
        self.assertFalse(self.look(None)["away"])

    def test_a_damaged_record_is_no_fault(self):
        away.record_file(self.environ).write_bytes(b"\0\0\0")
        self.assertFalse(self.look(1)["away"])
        away.press(True, self.environ, self.now)
        self.assertTrue(self.look(1)["away"])


class WhatASessionIsTold(AwayTests):
    def test_nothing_while_they_are_here_or_for_other_events(self):
        for data in (CARD, PLAN, ASKED):
            self.assertIsNone(self.judge(data, 1))
        for data in ({**CARD, "tool_name": "Bash"}, {**CARD, "hook_event_name": "PostToolUse"}, {}, {"tool_name": None}):
            self.assertIsNone(self.judge(data, 99))
        self.assertFalse(away.record_file(self.environ).exists())

    def test_a_program_whose_hooks_are_not_known_is_told_nothing(self):
        """GitHub Copilot CLI and Grok Build read Claude Code's hook files (cc-s21), and Codex has no answer of ours yet (cc-s12)."""
        away.press(True, self.environ, self.now)
        none = {k: v for k, v in self.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
        for data in (CARD, PLAN, ASKED):
            self.assertIsNotNone(away.judge(data, self.environ, self.now, lambda: 0))
            for environ in (none, {**none, "CODEX_THREAD_ID": "s-1"}, {**none, "CLAUDE_CODE_SESSION_ID": "the terminal it was started from"}):
                self.assertIsNone(away.judge(data, environ, self.now, lambda: 0))
            self.assertIsNone(away.judge({**data, "session_id": None}, self.environ, self.now, lambda: 0))
        self.assertEqual(len(away.turned(self.environ)), 3)      # and what was not turned back is not kept as if it were

    def test_a_card_and_a_plan_are_turned_back_with_where_to_write(self):
        said = self.judge(CARD, 47)["hookSpecificOutput"]
        self.assertEqual((said["hookEventName"], said["permissionDecision"]), ("PreToolUse", "deny"))
        for words in ("no key or mouse on this PC since", "config/decisions.json", "every option", "never guess"):
            self.assertIn(words, said["permissionDecisionReason"])
        self.assertIn("Keep the plan in its file", self.judge(PLAN, 47)["hookSpecificOutput"]["permissionDecisionReason"])

    def test_a_permission_is_answered_no(self):
        away.press(True, self.environ, self.now)
        said = self.judge(ASKED, 0)["hookSpecificOutput"]
        self.assertEqual((said["hookEventName"], said["decision"]["behavior"]), ("PermissionRequest", "deny"))
        self.assertIn("asleep, by their own press", said["decision"]["message"])
        self.assertIn("never given for them", said["decision"]["message"])
        card = self.judge({**CARD, "hook_event_name": "PermissionRequest"}, 0)["hookSpecificOutput"]["decision"]
        self.assertIn("Decisions page", card["message"])         # a card that reaches the second hook is still a card

    def test_there_is_no_yes(self):
        text = Path(away.__file__).read_text(encoding="utf-8") + (support.ROOT / "claude-hooks" / "while-away.js").read_text(encoding="utf-8")
        for yes in ('"allow"', "'allow'", '"ask"', '"approve"', "updatedInput", "updatedPermissions"):
            self.assertNotIn(yes, text)

    def test_what_was_turned_back_is_kept_without_its_words(self):
        claims.take(claims.board_file(self.environ), "a.txt", "the mods session", session={"program": "claude-code", "id": "s-1"})
        self.judge(CARD, 47)
        self.judge(ASKED, 47)
        kept = away.record_file(self.environ).read_text(encoding="utf-8")
        for private in ("private", "Secret"):
            self.assertNotIn(private, kept)
        found = json.loads(self.command("show", "--json", idle=0)[1])["data"]
        self.assertEqual([(t["kind"], t["repository"], t["tool"], t["by"]) for t in found["turned"]],
                         [("permission", "my-mods", "Bash", "the mods session"), ("question", "my-mods", "AskUserQuestion", "the mods session")])
        self.now += timedelta(days=8)
        self.judge(CARD, 47)
        self.assertEqual(len(away.turned_back(self.environ)), 1)


class TheCommand(AwayTests):
    def test_it_says_when_nothing_asks_it(self):
        """Without the hook in Claude Code's settings nothing is turned back, however away they are."""
        self.environ["CLAUDE_CONFIG_DIR"] = str(Path(self.environ["PHOBOS_CLAIMS"]).parent)
        settings = Path(self.environ["CLAUDE_CONFIG_DIR"]) / "settings.json"
        told = lambda: json.loads(self.command("show", "--json")[1])["data"]["hook"]
        self.assertIn("Nothing is turned back yet", self.command("show")[1])           # no such file, so nothing asks
        settings.write_text('{"PreToolUse": "node <kit>/claude-hooks/while-away.js"}', encoding="utf-8")
        self.assertIs(told(), False)                             # the words are there, in no place a hook is read from
        settings.write_text("{ cut short", encoding="utf-8")
        self.assertIsNone(told())
        self.assertIn("could not be told", self.command("show")[1])
        settings.write_text(json.dumps(agent_setup.lines(["away"])), encoding="utf-8")
        self.assertIs(told(), True)

    def test_a_question_is_turned_back_with_a_file_that_reads(self):
        """A session with nothing of ours at hand has only these words to write the file by."""
        self.assertEqual(decisions.parse_config(away.EXAMPLE)[0]["lean"], "json")
        self.assertIn(away.EXAMPLE, self.judge(CARD, 47)["hookSpecificOutput"]["permissionDecisionReason"])

    def test_sleep_show_here(self):
        self.assertIn("# Away: asleep, by their own press at", self.command("sleep")[1])
        self.assertIn("# Away: asleep", self.command("show")[1])
        self.assertIn("# At this PC", self.command("here")[1])
        self.assertIn("does not say when a key", self.command("show", idle=None)[1])

    def test_judge_answers_as_a_hook_reads_it_or_says_nothing(self):
        self.assertEqual(self.command("judge", stdin=CARD), (0, ""))
        self.assertEqual(json.loads(self.command("judge", idle=47, stdin=CARD)[1])["hookSpecificOutput"]["permissionDecision"], "deny")


class TheLastKey(unittest.TestCase):
    def test_linux_asks_the_desktop(self):
        def says(text, code=0):
            return lambda *a, **k: subprocess.CompletedProcess(a, code, text, "")
        self.assertEqual(away._idle_linux(says("(uint64 61500,)\n"), lambda name: name == "gdbus"), 61.5)
        self.assertEqual(away._idle_linux(says("2000\n"), lambda name: name == "xprintidle"), 2.0)
        self.assertIsNone(away._idle_linux(says("", 1), lambda name: True))
        self.assertIsNone(away._idle_linux(says("5"), lambda name: None))

    @unittest.skipUnless(sys.platform == "win32", "Windows' own count")
    def test_windows_answers(self):
        self.assertGreaterEqual(away.idle_seconds(), 0)

    def test_a_fault_is_cannot_tell(self):
        with mock.patch.object(away, "_idle_linux", side_effect=OSError):
            self.assertIsNone(away.idle_seconds("linux"))


if __name__ == "__main__":
    unittest.main()
