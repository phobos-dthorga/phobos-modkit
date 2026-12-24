"""Running a check in a process of its own: with git's file watcher off, and with a time limit that ends all of it (1.321.0).

**The watcher.** With `core.fsmonitor = true` in a PC's git config, every repository a test makes starts a `git fsmonitor--daemon`
of its own. Now and then one hangs, and the git command that asked it waits for ever (phobos-rimworld, 23 and 24 Dec 2026).
`without_watcher` turns the setting off through git's own environment variables, which reach every git the process starts and
stand above every config file; only a `git -c` of a command's own stands above them.

**The limit.** `subprocess.run(timeout=...)` ends only the process it started, then waits for its output pipe to close. A program
further down that still holds the pipe keeps it waiting for as long as it lives, so the limit never bites. `run` ends the whole
tree, and takes output through files, which nobody has to close.
"""
from __future__ import annotations

import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

WATCHER = "core.fsmonitor"


def without_watcher(environ):
    """A copy of environ in which git's file watcher is off, after any settings its GIT_CONFIG_COUNT already carries."""
    env = dict(environ)
    try:
        count = int(env.get("GIT_CONFIG_COUNT") or 0)
    except ValueError:
        return env                    # git refuses such a count itself, and says so better than a guess here would
    if count < 0:
        return env
    said = [env.get(f"GIT_CONFIG_VALUE_{i}") for i in range(count) if env.get(f"GIT_CONFIG_KEY_{i}", "").lower() == WATCHER]
    if said and said[-1] == "false":
        return env                    # a gate has already said so to the python-tests it started
    env.update({f"GIT_CONFIG_KEY_{count}": WATCHER, f"GIT_CONFIG_VALUE_{count}": "false", "GIT_CONFIG_COUNT": str(count + 1)})
    return env


def _descendants(pid):
    """The processes below pid, from ps (macOS and Linux)."""
    listed = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True, check=False).stdout
    children = {}
    for line in listed.splitlines():
        child, parent = line.split()
        children.setdefault(int(parent), []).append(int(child))
    found, waiting = [], [pid]
    while waiting:
        below = children.get(waiting.pop(), [])
        found += below
        waiting += below
    return found


def end_tree(process):
    """End a process this program started and everything below it, while it still runs (its children are found through it)."""
    try:
        if sys.platform == "win32":
            tool = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32" / "taskkill.exe"
            subprocess.run([str(tool), "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False)
        else:
            for pid in _descendants(process.pid):
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
    except OSError:
        pass                          # no such tool here: the process itself is still ended below
    process.kill()
    process.wait()


def run(command, *, cwd=None, env=None, timeout=None, capture_output=True, check=False):
    """subprocess.run for a check, its output always captured as bytes: past timeout, everything it started is ended, and
    subprocess.TimeoutExpired carries what it had printed."""
    if not capture_output or check:
        raise ValueError("child_runs.run always captures output and never raises on an exit code")
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        def printed():
            for stream in (out, err):
                stream.seek(0)
            return out.read(), err.read()

        process = subprocess.Popen(command, cwd=cwd, env=env, stdout=out, stderr=err)
        try:
            process.wait(timeout)
        except subprocess.TimeoutExpired:
            end_tree(process)
            stdout, stderr = printed()
            raise subprocess.TimeoutExpired(command, timeout, output=stdout, stderr=stderr) from None
        except BaseException:         # Ctrl+C: leave nothing running behind
            end_tree(process)
            raise
        return subprocess.CompletedProcess(command, process.returncode, *printed())
