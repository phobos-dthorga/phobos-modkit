"""The owner's command guards for Claude Code sessions (claude-hooks/): their own case list passes, and each guard, run as the
session runs it, refuses what it should, lets the rest through, and lets the command run when its input is not what it expects.
Needs Node.js; skipped where it is not on the PATH."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

HOOKS = Path(__file__).resolve().parent.parent / "claude-hooks"
NODE = shutil.which("node")


def run(hook, stdin):
    done = subprocess.run([NODE, str(HOOKS / hook)], input=stdin, capture_output=True, text=True, timeout=30)
    return done.returncode, done.stdout


def ask(hook, command, cwd="D:/repo"):
    return run(hook, json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}))


@unittest.skipUnless(NODE, "node is not on the PATH")
class TheGuards(unittest.TestCase):
    def test_their_own_case_list_passes(self):
        done = subprocess.run([NODE, str(HOOKS / "test-guards.js")], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_each_refuses_its_trap_as_a_session_runs_it(self):
        for hook, command in [
            ("no-python-dash.js", "python - <<EOF\nprint(1)\nEOF"),
            ("no-commit-on-pipe.js", "python scripts/check-all.py 2>&1 | tail -2 && git commit -m x"),
            ("no-shared-checkout.js", "git checkout -- config/decisions.json"),
        ]:
            with self.subTest(hook=hook):
                code, out = ask(hook, command)
                self.assertEqual(code, 0)
                decision = json.loads(out)["hookSpecificOutput"]
                self.assertEqual(decision["permissionDecision"], "deny")
                self.assertIn("Blocked by the owner's guard", decision["permissionDecisionReason"])

    def test_each_lets_the_safe_way_through(self):
        for hook, command, cwd in [
            ("no-python-dash.js", "python script.py </dev/null", "D:/repo"),
            ("no-commit-on-pipe.js", "python scripts/check-all.py > g.txt 2>&1 && git commit -m x", "D:/repo"),
            ("no-shared-checkout.js", "git checkout -- a.txt", "K:/phobos-rimworld/worktrees/x"),
        ]:
            with self.subTest(hook=hook):
                self.assertEqual(ask(hook, command, cwd), (0, ""))

    def test_a_fault_in_the_input_lets_the_command_run(self):
        for hook in ("no-python-dash.js", "no-commit-on-pipe.js", "no-shared-checkout.js"):
            with self.subTest(hook=hook):
                self.assertEqual(run(hook, "not json"), (0, ""))
                self.assertEqual(run(hook, json.dumps({"tool_input": {}})), (0, ""))


if __name__ == "__main__":
    unittest.main()
