"""agent_plugin: the plugin holds the same parts as the lines to copy, its calls answer for good, and both ways at once are seen and do no harm."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import support
from phobos_modkit import agent_plugin, agent_setup, away, messages, sessions_report

# What an installed plugin of 1.0.0 asks for. A plugin of a marketplace like ours does not update by itself, so none of these may ever stop
# answering (CC62): add to this list, take nothing out.
PROMISED = {("PreToolUse", "away judge"), ("PermissionRequest", "away judge"), ("SessionStart", "decisions brief --session-start"),
            ("SessionStart", "screen-notes brief --session-start"), ("SessionStart", "claims mine --session-start --how"),
            ("SessionStart", "messages at-step"), ("PostToolBatch", "messages at-step"), ("UserPromptSubmit", "messages at-step"), ("Stop", "messages at-step")}


class PluginTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base / "claude"
        self.home.mkdir()
        self.environ = support.isolated_environ(self.base, PHOBOS_CLAIMS=str(self.base / "claims.json"), CLAUDE_CONFIG_DIR=str(self.home),
                                                PHOBOS_DECISIONS=str(self.base / "answers"), PHOBOS_COMPANION_GAMES=str(self.base / "none.json"),
                                                CLAUDE_CODE_SESSION_ID="s1", CLAUDE_PID=str(os.getpid()))

    def settings(self, on=True, python=sys.executable, **more):
        told = {"enabledPlugins": {agent_plugin.FULL: on}, "pluginConfigs": {agent_plugin.FULL: {"options": {"python": python}}}, **more}
        (self.home / "settings.json").write_text(json.dumps(told), encoding="utf-8")

    def calls(self):
        for event, groups in agent_plugin.hooks()["hooks"].items():
            for group in groups:
                for hook in group["hooks"]:
                    yield event, group.get("matcher"), hook

    def test_every_promised_call_is_there_and_answers(self):
        self.assertEqual({(event, " ".join(hook["args"][2:])) for event, _, hook in self.calls()}, PROMISED)
        env = {**self.environ, "USERPROFILE": str(self.base), "HOME": str(self.base), "PYTHONPATH": str(support.ROOT / "python"), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}

        def ask(call):
            event, _, hook = call
            given = json.dumps({"hook_event_name": event, "session_id": "s1", "cwd": str(self.base), "tool_name": "AskUserQuestion", "tool_input": {}})
            return call, subprocess.run([sys.executable, *hook["args"]], cwd=self.base, env=env, input=given, capture_output=True, text=True,
                                        encoding="utf-8", timeout=60)
        for event, _, hook in self.calls():
            self.assertEqual((hook["command"], hook["onFailure"]), ("${user_config.python}", "continue"))
        with ThreadPoolExecutor(4) as several:
            for (event, _, hook), done in several.map(ask, list(self.calls())):
                self.assertEqual(done.returncode, 0, f"{event} {hook['args'][2:]}\n{done.stderr}")
                self.assertEqual("How sessions work together here" in done.stdout, "--how" in hook["args"])

    def test_it_takes_in_what_the_lines_take_in(self):
        lines = agent_setup.lines([part[0] for part in agent_setup.PARTS])["hooks"]
        ours = agent_plugin.hooks()["hooks"]
        self.assertEqual({e: [g.get("matcher") for g in groups] for e, groups in lines.items()}, {e: [g.get("matcher") for g in groups] for e, groups in ours.items()})

    def test_the_repository_is_written_once_and_names_no_pc(self):
        self.assertEqual(len(agent_plugin.write(self.base / "out")), len(agent_plugin.files()))
        self.assertEqual(agent_plugin.write(self.base / "out"), [])
        for path, words in agent_plugin.files().items():
            for private in (str(Path.home()), sys.executable, Path.home().name + "/"):
                self.assertNotIn(private, words, path)
        market = json.loads(agent_plugin.files()[".claude-plugin/marketplace.json"])
        self.assertEqual((market["name"], market["plugins"][0]["name"]), ("dthorga", "dthorga-sessions"))

    def test_the_command_is_for_the_companions_own_python(self):
        self.assertIsNone(agent_plugin.command(self.environ))                       # this kit runs from a checkout here
        found = agent_plugin.command({"PATH": ""}, python="C:/a b/python.exe", platform="win32", home=self.base)
        self.assertEqual(found, 'claude plugin install dthorga-sessions --marketplace phobos-dthorga/dthorga-sessions --config "python=C:/a b/python.exe"')
        carried = self.base / ".vscode" / "extensions" / "anthropic.claude-code-2.1.0" / "resources" / "native-binary" / "claude.exe"
        carried.parent.mkdir(parents=True)
        carried.write_bytes(b"")
        self.assertTrue(agent_plugin.command({"PATH": ""}, "p", "win32", self.base).startswith(f'& "{carried}" plugin install'))

    def test_the_plugin_counts_as_set_up_only_where_it_works(self):
        for on, python, works in ((True, sys.executable, True), (False, sys.executable, False), (True, str(self.base / "gone.exe"), False), (True, None, False)):
            self.settings(on, python)
            told = agent_setup.look(self.environ)
            self.assertEqual({p["set"] for p in told["parts"]}, {works}, (on, python))
            self.assertEqual((told["plugin"]["on"], told["plugin"]["works"]), (on, works))
        out = io.StringIO()
        sessions_report.main(["setup"], out, self.environ)
        self.assertIn("is on and does nothing", out.getvalue())

    def test_both_ways_at_once_are_said(self):
        self.settings(hooks=agent_setup.lines([agent_setup.NOTES, agent_setup.MESSAGES])["hooks"])
        self.assertEqual(agent_setup.look(self.environ)["plugin"]["twice"], ["notes", "messages"])
        out = io.StringIO()
        sessions_report.main(["setup"], out, self.environ)
        self.assertIn("2 of the parts run twice", out.getvalue())

    def test_a_question_both_ways_turn_back_is_counted_once(self):
        now = datetime.now(timezone.utc)
        data = {"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion", "session_id": "s1", "cwd": str(self.base), "tool_use_id": "t1", "tool_input": {"q": 1}}
        for given in (data, data, {**data, "tool_use_id": "t2"}):
            self.assertIsNotNone(away.judge(given, self.environ, now, idle=lambda: 9 * 3600))
        self.assertEqual(len(away.turned(self.environ)), 2)

    def test_a_message_both_ways_look_for_is_shown_once(self):
        self.settings()
        messages._keep(self.environ, {"kind": messages.PERSON}, {"program": "claude-code", "id": "s1", "name": "one"}, "hello", datetime.now(timezone.utc))
        data = {"hook_event_name": "UserPromptSubmit", "session_id": "s1"}
        said = []
        real = messages._changing
        # The second hook stands where the first one does: it has seen the message waiting, and gets the lock only after the first.

        @contextmanager
        def second_waits(environ):
            with mock.patch.object(messages, "_changing", real):
                messages.at_step(data, self.environ, say=said.append)
            with real(environ):
                yield
        with mock.patch.object(messages, "_changing", second_waits):
            messages.at_step(data, self.environ, say=said.append)
        self.assertEqual(len(said), 1)


if __name__ == "__main__":
    unittest.main()
