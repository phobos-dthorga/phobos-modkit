"""The owner's guards for Claude Code sessions (claude-hooks/): their own case list passes, and each guard, run as a session
runs it, refuses (or asks, or tells) what it should, lets the rest through, and lets the tool run when its input is not what it
expects. None of them asks: a question waits for ever while the owner sleeps. Needs Node.js; skipped where it is not on the PATH."""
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


def run(hook, stdin, **more):
    env = {**os.environ, "PHOBOS_HOOK_PYTHON": sys.executable, **more}
    done = subprocess.run([NODE, str(HOOKS / hook)], input=stdin, capture_output=True, text=True, timeout=30, env=env)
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
            ("python - <<EOF\nprint(1)\nEOF", "lone dash"),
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

    def test_the_shell_runner_lets_the_safe_way_through(self):
        for command, cwd in [
            ("python script.py </dev/null", "D:/repo"),
            ("python scripts/check-all.py > g.txt 2>&1 && git commit -m x -- a.txt", "D:/repo"),
            ("git checkout -- a.txt && git add -A", "K:/phobos-rimworld/worktrees/x"),
            ("git push -q origin main && git tag v1.0.0 && git push origin v1.0.0", "D:/repo"),
        ]:
            with self.subTest(command=command):
                self.assertEqual(ask("shell-guards.js", command, cwd), (0, ""))

    def test_each_shell_guard_still_runs_alone(self):
        for hook, command in [("no-python-dash.js", "python -"), ("no-commit-on-pipe.js", "gate | tail && git push"),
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
                self.assertEqual(run(hook, "not json"), (0, ""))
                self.assertEqual(run(hook, json.dumps({"tool_input": {}})), (0, ""))


if __name__ == "__main__":
    unittest.main()
