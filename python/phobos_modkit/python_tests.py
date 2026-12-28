"""python-tests: a repository's Python tests, one test file a process, several at once (1.226.0).

`python -m unittest discover -s tests` runs every test file one after another on one processor; on phobos-rimworld that took
131 s of a 220 s gate, and on this kit about five minutes a run. This runs the same files, each in a process of its own as
`python -m unittest discover -s START -p FILE` would, several at once, the largest first, and prints one summary in unittest's own
words: each failure as unittest printed it, then "Ran N tests" and OK or FAILED with the counts, so the gate's unittest parser
reads it unchanged.

Each file in its own process also keeps one file's leftovers (a module-level cache, a changed working folder) from reaching the
next. It finds test files at the top of the start folder only, as both repositories keep them; a test file in a package below
it is refused by name rather than left out unseen.

Each runs with git's file watcher off, and one past the time limit is ended with everything it started and fails by name, so a hang
never holds the whole run (1.321.0, child_runs.py).
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from . import child_runs
from .manifest import RUNS
from .report import Bullets, Code, Report, envelope_text, home_redactor, render_markdown

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
RAN = re.compile(r"^Ran (\d+) tests? in", re.MULTILINE)
COUNTED = re.compile(r"(failures|errors|skipped|expected failures|unexpected successes)=(\d+)")
BLOCK_START = re.compile(r"^={20,}\s*$", re.MULTILINE)
BLOCK_END = re.compile(r"^-{20,}\s*\nRan \d+ tests? in", re.MULTILINE)
OWN_SUMMARY = re.compile(r"^(?:Ran \d+ tests? in .*|FAILED \(.*\)|NO TESTS RAN)\s*$")
DEFAULT_JOBS = max(1, min(8, os.cpu_count() or 1))
TAIL_LINES = 30
FILE_TIMEOUT = 600        # seconds: many times the slowest file of any repository so far, and under a gate step's own 1800
STOPPED = 124             # the exit code given to a file ended at the limit, as the timeout program gives


def build_parser():
    parser = argparse.ArgumentParser(prog="python-tests", description="python-tests: a repository's Python tests, a test file to "
                                     "a process, several at once, summed up in unittest's own words.")
    parser.add_argument("--root", help="the repository (default: the current folder)")
    parser.add_argument("--start", default="tests", help="the folder of test files, relative to the root (default tests)")
    parser.add_argument("--pattern", default="test*.py", help="which files are test files (default test*.py)")
    parser.add_argument("--jobs", type=int, help="test files run at once (default the processors, up to 8)")
    parser.add_argument("--file-timeout", type=int, default=FILE_TIMEOUT, metavar="SECONDS",
                        help="end a test file, and everything it started, after this long, and fail it by name "
                             f"(default {FILE_TIMEOUT}; 0 for no limit)")
    parser.add_argument("-W", dest="warnings", action="append", default=[], metavar="ACTION",
                        help="a warnings filter for each test process, as Python's own -W (such as error); repeatable")
    parser.add_argument("--json", action="store_true", help="print JSON instead of unittest's summary")
    parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return parser


def test_files(start, pattern):
    """The test files at the top of start, largest first (the slowest, roughly, so the last to finish is not a long one)."""
    start = Path(start)
    nested = sorted(p.relative_to(start).as_posix() for p in start.glob(f"*/**/{pattern}")
                    if (p.parent / "__init__.py").is_file())
    if nested:
        raise ValueError(f"test files in packages below {start.name} are not run by python-tests: {', '.join(nested[:5])}")
    found = [p for p in start.glob(pattern) if p.is_file()]
    return sorted(found, key=lambda p: (-p.stat().st_size, p.name))


def run_file(path, start, root, warnings, runner=child_runs.run, timeout=None):
    """(file name, return code, output, seconds) for one test file run as unittest's discover would."""
    command = [sys.executable, *[f"-W{w}" for w in warnings], "-m", "unittest", "discover", "-s", str(start), "-p", path.name]
    began = time.monotonic()
    note = ""
    try:
        done = runner(command, cwd=root, env=child_runs.without_watcher(os.environ), capture_output=True, timeout=timeout, check=False)
        code = done.returncode
    except subprocess.TimeoutExpired as expired:
        done, code = expired, STOPPED
        note = f"\nstopped after {timeout} s, with everything it had started"
    output = (done.stdout or b"").decode("utf-8", "replace") + (done.stderr or b"").decode("utf-8", "replace") + note
    return path.name, code, output, time.monotonic() - began


def counts_of(output):
    """{"tests": N, "failures": N, ...} from one unittest run's summary."""
    ran = RAN.search(output)
    counts = {"tests": int(ran.group(1)) if ran else 0}
    tail = output[ran.end():] if ran else ""
    for name, value in COUNTED.findall(tail):
        counts[name] = counts.get(name, 0) + int(value)
    return counts


def failure_blocks(output):
    """The failure and error blocks unittest printed, each from its ===== line to before the summary."""
    first = BLOCK_START.search(output)
    if not first:
        return ""
    end = BLOCK_END.search(output, first.start())
    return output[first.start():end.start() if end else len(output)].rstrip() + "\n"


def summary(results, seconds):
    """unittest's own words for the whole run, and the totals."""
    totals, parts = {"tests": 0}, []
    for name, code, output, _ in results:
        counts = counts_of(output)
        for key, value in counts.items():
            totals[key] = totals.get(key, 0) + value
        blocks = failure_blocks(output)
        if blocks:
            parts.append(blocks)
        if code == STOPPED or (code != 0 and not blocks):      # an import error, a crash before unittest's summary, or the limit
            totals["errors"] = totals.get("errors", 0) + 1
            # A file ended at the limit can still print a summary of its own as it goes: a reader would take it for the whole run's.
            said = [line for line in output.strip().splitlines() if not OWN_SUMMARY.match(line)]
            tail = "\n".join(said[-TAIL_LINES:])
            parts.append(f"{'=' * 70}\nERROR: {Path(name).stem} (the test file itself)\n{'-' * 70}\n{tail}\n")
    bad = {k: v for k, v in totals.items() if k in ("failures", "errors", "unexpected successes") and v}
    notes = {k: v for k, v in totals.items() if k in ("skipped", "expected failures") and v}
    detail = ", ".join(f"{k}={v}" for k, v in {**bad, **notes}.items())
    verdict = f"FAILED ({detail})" if bad else ("OK" + (f" ({detail})" if detail else ""))
    text = "".join(parts) + f"{'-' * 70}\nRan {totals['tests']} tests in {seconds:.3f}s\n\n{verdict}\n"
    return text, totals, bool(bad)


def main(argv=None, out=None, runner=child_runs.run):
    out = out or sys.stdout
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    root = Path(args.root or ".").resolve()
    start = root / args.start
    redact = None if args.no_redact else home_redactor()
    try:
        if args.file_timeout < 0:
            raise ValueError("--file-timeout is a number of seconds, or 0 for no limit")
        if not start.is_dir():
            raise ValueError(f"no test folder at {args.start}")
        files = test_files(start, args.pattern)
        if not files:
            raise ValueError(f"no test files match {args.pattern} in {args.start}")
    except ValueError as error:
        report = Report("Python tests: cannot run", [str(error)])
        print(envelope_text("python-tests", report, redact) if args.json else render_markdown(report, redact), file=out)
        return EXIT_USAGE
    jobs = max(1, args.jobs or DEFAULT_JOBS)
    began = time.monotonic()
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        results = list(pool.map(lambda path: run_file(path, start, root, args.warnings, runner, args.file_timeout or None), files))
    results.sort(key=lambda r: r[0])
    text, totals, failed = summary(results, time.monotonic() - began)
    if args.json:
        report = Report("Python tests: " + ("failed" if failed else "passed"),
                        [f"{totals['tests']} tests in {len(files)} files, {jobs} at once."])
        slowest = sorted(results, key=lambda r: -r[3])[:5]
        report.section("Slowest files", Bullets([f"{name}: {seconds:.1f} s" for name, _, _, seconds in slowest]))
        if failed:
            report.section("Failures", Code(text.splitlines()[-200:]))
        print(envelope_text("python-tests", report, redact,
                            data={"totals": totals, "files": [{"file": n, "exit": c, "seconds": round(s, 2)}
                                                               for n, c, _, s in results]}), file=out)
    else:
        print(text, end="", file=out)
    return EXIT_FAILED if failed or any(code != 0 for _, code, _, _ in results) else EXIT_OK


MANIFEST = {"game": None, "parser": build_parser, "effect": RUNS,
            "note": "runs the repository's Python test files, several at once"}
