"""The owner's guards for Claude Code sessions (claude-hooks/): their own case list passes, and each guard, run as a session
runs it, refuses (or asks, or tells) what it should, lets the rest through, and lets the tool run when its input is not what it
expects. None of them asks: a question waits for ever while the owner sleeps. Needs Node.js; skipped where it is not on the PATH."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import support

HOOKS = Path(__file__).resolve().parent.parent / "claude-hooks"
NODE = shutil.which("node")
# On Windows the first bash on the PATH may be the Linux subsystem's, which has no part in this.
BASH = shutil.which("bash") if os.name != "nt" else next(
    (str(up / "bin" / "bash.exe") for up in Path(shutil.which("git") or "/").resolve().parents if (up / "bin" / "bash.exe").is_file()), None)


def run(hook, stdin, **more):
    """As Claude Code runs it: the session's ID in the input, and the same one in its own variable."""
    given = json.loads(stdin)
    given.setdefault("session_id", "s-1")
    return run_as_it_is(hook, json.dumps(given), **{"CLAUDE_CODE_SESSION_ID": given["session_id"], **more})


def run_as_it_is(hook, stdin, **more):
    env = {**os.environ, "PHOBOS_HOOK_PYTHON": sys.executable, **more}
    done = subprocess.run([NODE, str(HOOKS / hook)], input=stdin, capture_output=True, encoding="utf-8", timeout=30, env=env)
    return done.returncode, done.stdout


def ask(hook, command, cwd="D:/repo"):
    return run(hook, json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}))


@unittest.skipUnless(NODE, "node is not on the PATH")
class TheGuards(unittest.TestCase):
    def test_their_own_case_list_passes(self):
        done = subprocess.run([NODE, str(HOOKS / "test-guards.js")], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_the_shell_runner_refuses_each_shell_trap_as_a_session_runs_it(self):
        for command, words in [
            ("cat a.py | python -", "lone dash"),
            ("python - </dev/null; git stash", "git stash"),
            ("python scripts/check-all.py 2>&1 | tail -2 && git commit -m x", "after a pipe"),
            ("git checkout -- config/decisions.json", "git checkout or git restore"),
            ("git stash -u", "git stash"),
            ("git add -A && git commit -m x", "sweeps"),
            ("git push --force origin main", "force-push"),
            ("git commit --no-verify -m x", "--no-verify"),
            ('until claims take "PC heavy run" --by a; do sleep 9; done; gate', "claims run"),
        ]:
            with self.subTest(command=command):
                code, out = ask("shell-guards.js", command)
                self.assertEqual(code, 0)
                decision = json.loads(out)["hookSpecificOutput"]
                self.assertEqual(decision["permissionDecision"], "deny")
                self.assertIn("Blocked by the owner's guard", decision["permissionDecisionReason"])
                self.assertIn(words, decision["permissionDecisionReason"])

    def test_a_lone_dash_is_mended_and_the_rest_of_the_command_runs(self):
        """The changed input holds everything the tool was given, and no decision: the person's own permission rules still judge it."""
        for hook in ("shell-guards.js", "no-python-dash.js"):
            with self.subTest(hook=hook):
                given = {"command": "ls; python - 2>/dev/null </dev/null; ls", "description": "Look", "timeout": 5000}
                code, out = run(hook, json.dumps({"tool_name": "Bash", "tool_input": given, "cwd": "D:/repo"}))
                self.assertEqual((code, json.loads(out)["hookSpecificOutput"]),
                                 (0, {"hookEventName": "PreToolUse", "updatedInput": {**given, "command": "ls; true; ls"}}))

    @unittest.skipUnless(BASH, "bash is not on the PATH")
    def test_a_mended_heredoc_runs_the_same_script(self):
        script = "python - one 'two three' <<'E' || echo failed\nimport sys\nprint(sys.argv[1:], __name__, len('d\u00e9j\u00e0'))\nsys.exit(3)\nE\n"
        command = json.loads(ask("shell-guards.js", script)[1])["hookSpecificOutput"]["updatedInput"]["command"]
        done = subprocess.run([BASH, "-c", 'python() { "$PHOBOS_HOOK_PYTHON" "$@"; }\n' + command], capture_output=True, timeout=30,
                              stdin=subprocess.DEVNULL, env={**os.environ, "PHOBOS_HOOK_PYTHON": sys.executable.replace("\\", "/")})
        self.assertEqual(done.stdout.decode().split(), "['one', 'two three'] __main__ 4 failed".split(), done.stderr)

    def test_the_shell_runner_lets_the_safe_way_through(self):
        for command, cwd in [
            ("python script.py </dev/null", "D:/repo"),
            ("python scripts/check-all.py > g.txt 2>&1 && git commit -m x -- a.txt", "D:/repo"),
            ("git checkout -- a.txt && git add -A", "K:/phobos-rimworld/worktrees/x"),
            ("git push -q origin main && git tag v1.0.0 && git push origin v1.0.0", "D:/repo"),
        ]:
            with self.subTest(command=command):
                self.assertEqual(ask("shell-guards.js", command, cwd), (0, ""))

    def test_nothing_is_said_to_a_program_whose_hooks_are_not_known(self):
        """Every hook file here, given what it answers in Claude Code, as GitHub Copilot CLI (its session_id, no variable of Claude Code's), as
        Grok Build (conversation_id), and from a Claude Code terminal (another session's variable). Each ends with 0 and no word."""
        with tempfile.TemporaryDirectory() as tmp:
            at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            (Path(tmp) / "away.json").write_text(json.dumps({"pressed": at, "lastKey": at, "turned": []}), encoding="utf-8")
            repo = Path(tmp) / "repo"
            (repo / "config").mkdir(parents=True)
            (repo / ".git").mkdir()
            file = repo / "config" / "decisions.json"
            file.write_text(json.dumps({"schemaVersion": 1, "decisions": [{"id": "Bad.Id", "question": "q?"}]}), encoding="utf-8")
            (Path(tmp) / "Google Drive").mkdir()
            transcript = Path(tmp) / "t.jsonl"
            transcript.write_text("\n".join(json.dumps(line) for line in (
                {"timestamp": at, "message": {"content": [{"type": "tool_use", "id": "u1", "name": "Bash", "input": {"command": "python scripts/check-all.py"}}]}},
                {"message": {"content": [{"type": "tool_result", "tool_use_id": "u1", "content": "Command running in background with ID: bg1. Output is"}]}})),
                encoding="utf-8")
            before = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": str(repo)}
            traps = {"shell-guards.js": {**before, "tool_input": {"command": "git stash"}},
                     "no-python-dash.js": {**before, "tool_input": {"command": "python -"}},
                     "no-commit-on-pipe.js": {**before, "tool_input": {"command": "gate | tail && git push"}},
                     "no-shared-checkout.js": {**before, "cwd": "D:/repo", "tool_input": {"command": "git stash"}},
                     "no-history-rewrite.js": {**before, "tool_input": {"command": "git push -f"}},
                     "no-home-made-line.js": {**before, "tool_input": {"command": 'until claims take "PC heavy run" --by a; do sleep 9; done'}},
                     "ask-before-stopping-a-gate.js": {**before, "tool_name": "TaskStop", "transcript_path": str(transcript), "tool_input": {"task_id": "bg1"}},
                     "paths-as-written.js": {**before, "tool_name": "Read", "tool_input": {"file_path": (Path(tmp) / "Google Guide" / "a.txt").as_posix()}},
                     "check-decisions-file.js": {**before, "hook_event_name": "PostToolUse", "tool_name": "Write", "tool_input": {"file_path": str(file)}},
                     "note-edit.js": {**before, "hook_event_name": "PostToolUse", "tool_name": "Write", "tool_input": {"file_path": str(file)}},
                     "while-away.js": {**before, "tool_name": "AskUserQuestion"}}
            self.assertEqual(set(traps), {p.name for p in HOOKS.glob("*.js")} - {"test-guards.js"}, "a new hook needs a row here")
            traps["shell-guards.js"]["cwd"] = "D:/repo"
            where = {"PHOBOS_CLAIMS": str(Path(tmp) / "claims.json"), "PHOBOS_AWAY_AFTER": "never"}
            others = (({"session_id": "s-1"}, {"CLAUDE_CODE_SESSION_ID": ""}), ({"conversation_id": "s-1"}, {"CLAUDE_CODE_SESSION_ID": ""}),
                      ({"session_id": "s-1"}, {"CLAUDE_CODE_SESSION_ID": "s-2"}), ({"session_id": "s-1"}, {"CLAUDE_CODE_SESSION_ID": "", "CODEX_THREAD_ID": "s-1"}))

            def each(one):
                hook, data = one
                return hook, [run_as_it_is(hook, json.dumps({**data, **given}), **where, **env) for given, env in others], run(hook, json.dumps(data), **where)
            with ThreadPoolExecutor(6) as pool:
                for hook, said, known in pool.map(each, traps.items()):
                    self.assertEqual(said, [(0, "")] * len(others), hook)
                    if hook != "note-edit.js":
                        self.assertTrue(known[1], f"{hook} is not tried with what it answers in Claude Code")
            self.assertEqual([p.name for p in (Path(tmp) / "edit-notes").glob("*.jsonl")], ["s-1.jsonl"])
            self.assertEqual((Path(tmp) / "edit-notes" / "s-1.jsonl").read_text(encoding="utf-8").count("\n"), 1)       # Claude Code's alone

    def test_each_shell_guard_still_runs_alone(self):
        for hook, command in [("no-python-dash.js", "cat a.py | python -"), ("no-commit-on-pipe.js", "gate | tail && git push"),
                              ("no-shared-checkout.js", "git stash"), ("no-history-rewrite.js", "git push -f"),
                              ("no-home-made-line.js", 'until claims take "PC heavy run" --by a; do sleep 9; done')]:
            with self.subTest(hook=hook):
                self.assertEqual(json.loads(ask(hook, command)[1])["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_a_misspelt_folder_is_refused_with_the_right_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Google Drive" / "repo").mkdir(parents=True)
            wrong = (Path(tmp) / "Google Guide" / "repo" / "a.txt").as_posix()
            code, out = run("paths-as-written.js", json.dumps({"tool_name": "Read", "tool_input": {"file_path": wrong}}))
            self.assertEqual(code, 0)
            reason = json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]
            self.assertIn((Path(tmp) / "Google Drive" / "repo" / "a.txt").as_posix(), reason.replace("\\", "/"))
            right = (Path(tmp) / "Google Drive" / "repo" / "new.txt").as_posix()
            self.assertEqual(run("paths-as-written.js", json.dumps({"tool_name": "Write", "tool_input": {"file_path": right}})),
                             (0, ""))

    def test_stopping_a_gate_is_decided_without_asking(self):
        with tempfile.TemporaryDirectory() as tmp:
            transcript = Path(tmp) / "t.jsonl"
            lines = [
                {"timestamp": datetime.now(timezone.utc).isoformat(), "message": {"content": [{"type": "tool_use", "id": "u1", "name": "Bash",
                                          "input": {"command": "python scripts/check-all.py > g.txt 2>&1"}}]}},
                {"message": {"content": [{"type": "tool_result", "tool_use_id": "u1",
                                          "content": "Command running in background with ID: bg1. Output is"}]}},
            ]
            transcript.write_text("\n".join(json.dumps(line) for line in lines), encoding="utf-8")
            stop = {"tool_name": "TaskStop", "transcript_path": str(transcript), "tool_input": {"task_id": "bg1"}}
            decision = json.loads(run("ask-before-stopping-a-gate.js", json.dumps(stop))[1])["hookSpecificOutput"]
            self.assertEqual(decision["permissionDecision"], "deny")
            self.assertIn("Let it finish", decision["permissionDecisionReason"])
            stop["tool_input"]["task_id"] = "other"
            self.assertEqual(run("ask-before-stopping-a-gate.js", json.dumps(stop)), (0, ""))

    def test_a_refused_decisions_file_is_told_at_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "config"
            config.mkdir()
            file = config / "decisions.json"
            file.write_text(json.dumps({"schemaVersion": 1, "decisions": [{"id": "Bad.Id", "question": "q?"}]}), encoding="utf-8")
            code, out = run("check-decisions-file.js", json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(file)}}))
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["decision"], "block")
            other = config / "other.json"
            self.assertEqual(run("check-decisions-file.js", json.dumps({"tool_input": {"file_path": str(other)}})), (0, ""))

    def test_a_card_is_turned_back_only_while_they_are_away(self):
        with tempfile.TemporaryDirectory() as tmp:
            where = {"PHOBOS_CLAIMS": str(Path(tmp) / "claims.json"), "PHOBOS_AWAY_AFTER": "never"}
            card = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion", "session_id": "s-1", "cwd": tmp})
            asked = json.dumps({"hook_event_name": "PermissionRequest", "tool_name": "Bash", "session_id": "s-1", "cwd": tmp})
            self.assertEqual(run("while-away.js", card, **where), (0, ""))
            at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            (Path(tmp) / "away.json").write_text(json.dumps({"pressed": at, "lastKey": at, "turned": []}), encoding="utf-8")
            self.assertEqual(json.loads(run("while-away.js", card, **where)[1])["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertEqual(json.loads(run("while-away.js", asked, **where)[1])["hookSpecificOutput"]["decision"]["behavior"], "deny")

    def test_a_session_hears_of_a_clash_right_after_its_edit_and_once(self):
        """Two sessions, a worktree each, and one line of one file: the second to edit it is told, not the first, and not twice."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = Path(tmp).resolve()
            where = {**support.isolated_environ(base), "PHOBOS_CLAIMS": str(base / "claims.json"), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
            repo, trees = base / "my-mods", {name: base / name for name in ("one", "two")}
            git = lambda folder, *words: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.fsmonitor=false", "-C", str(folder),
                                                         *words], check=True, capture_output=True)
            git(base, "init", "-q", "--bare", "-b", "main", "origin.git")
            git(base, "init", "-q", "-b", "main", str(repo))
            (repo / "a.txt").write_text("sword\n", encoding="utf-8")
            git(repo, "add", ".")
            git(repo, "commit", "-qm", "first")
            git(repo, "remote", "add", "origin", str(base / "origin.git"))
            git(repo, "push", "-q", "origin", "main")

            def edits(who, text):
                (trees[who] / "a.txt").write_text(text, encoding="utf-8")
                code, out = run("note-edit.js", json.dumps({"hook_event_name": "PostToolUse", "session_id": f"s-{who}", "cwd": str(trees[who]),
                                                            "tool_input": {"file_path": "a.txt"}}), **where)
                self.assertEqual(code, 0)
                return out
            for tree in trees.values():
                git(repo, "worktree", "add", "-q", "--detach", str(tree), "main")
            self.assertEqual(edits("one", "a sharp sword\n"), "")
            said = json.loads(edits("two", "a blunt sword\n"))["hookSpecificOutput"]
            self.assertEqual(said["hookEventName"], "PostToolUse")
            self.assertIn("a.txt: ", said["additionalContext"])
            self.assertIn("Your edit stands", said["additionalContext"])
            told = base / "edit-notes" / "s-two.told.json"
            self.assertEqual(edits("two", "a very blunt sword\n"), "")        # asked just now
            os.utime(told, (1_700_000_000, 1_700_000_000))
            self.assertEqual(edits("two", "the bluntest sword\n"), "")       # asked again, and told already
            self.assertGreater(told.stat().st_mtime, 1_700_000_000)

    def test_a_fault_in_the_input_lets_the_tool_run(self):
        for hook in ("shell-guards.js", "no-python-dash.js", "no-commit-on-pipe.js", "no-shared-checkout.js",
                     "no-history-rewrite.js", "no-home-made-line.js", "paths-as-written.js", "ask-before-stopping-a-gate.js", "check-decisions-file.js",
                     "while-away.js", "note-edit.js"):
            with self.subTest(hook=hook):
                self.assertEqual(run_as_it_is(hook, "not json"), (0, ""))
                self.assertEqual(run(hook, json.dumps({"tool_input": {}})), (0, ""))


if __name__ == "__main__":
    unittest.main()
