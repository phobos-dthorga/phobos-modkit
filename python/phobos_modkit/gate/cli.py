"""The gate command: run a repository's checks and print a short report of what failed."""
from __future__ import annotations

import argparse
from dataclasses import replace
import os
from pathlib import Path
import sys
import time

import subprocess

from .. import cache, filepieces
from ..report import Bullets, Code, Report, Table, envelope_text, home_redactor, render_markdown
from . import inputs, stamp, tree
from .runner import CONFIG, GateError, load, run, run_step, select
from ..manifest import RUNS

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
PROBLEMS_PER_STEP = 12
WARNINGS_SHOWN = 15


def build_parser():
    parser = argparse.ArgumentParser(prog="gate", description="gate: run a repository's checks and report what failed.")
    parser.add_argument("--root", help="the repository (default: the current folder)")
    parser.add_argument("--config", default=CONFIG, help=f"the step list, relative to the root (default {CONFIG})")
    parser.add_argument("--only", action="append", default=[], metavar="PATTERN",
                        help="run only steps whose name matches (wildcards * and ?); repeatable")
    parser.add_argument("--skip", action="append", default=[], metavar="PATTERN", help="leave out matching steps; repeatable")
    parser.add_argument("--quick", action="store_true",
                        help="run only the steps the list marks quick: seconds, before a wait for the whole gate, which still decides")
    parser.add_argument("--jobs", type=int, default=min(4, os.cpu_count() or 1), help="lanes run at once (default up to 4)")
    parser.add_argument("--keep-going", action="store_true", help="run later stages even when a stage failed")
    parser.add_argument("--fresh", action="store_true",
                        help="run every step, even one whose inputs are unchanged since it last passed")
    parser.add_argument("--list", action="store_true", help="show the steps, expanded, without running them")
    parser.add_argument("--verify-staged", action="store_true",
                        help="run nothing: exit 0 only when a full passing run saw every staged file as it is staged (a pre-commit hook)")
    parser.add_argument("--verbose", action="store_true", help="list every step, not only the failed ones")
    parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return parser


def list_report(stages):
    report = Report("Gate: steps")
    count = sum(len(steps) for _, steps in stages)
    report.lines.append(f"{count} steps in {len(stages)} stages; steps sharing a lane run one after another.")
    for name, steps in stages:
        report.section(name, Table(["Step", "Lane", "Parser", "Command"],
                                   [[s.name, s.lane, s.parser, " ".join(s.run)] for s in steps], widths={3: 140}))
    return report


def totals_line(results):
    counts = {}
    for r in results:
        if r.state == "skipped":
            continue
        tests = r.parsed.counts.get("tests", 0)
        if tests:
            kind = {"dotnet-test": ".NET", "unittest": "Python", "cargo": "Rust"}.get(r.step.parser, r.step.parser)
            counts[kind] = counts.get(kind, 0) + tests
    return ", ".join(f"{n} {kind}" for kind, n in counts.items())


def result_report(results, seconds, verbose=False):
    failed = [r for r in results if r.state == "failed"]
    skipped = [r for r in results if r.state == "skipped"]
    passed = [r for r in results if r.state == "passed"]
    noted = [r for r in results if r.state == "noted"]
    title = "Gate: passed" if not failed else f"Gate: failed ({len(failed)} of {len(results)} steps)"
    report = Report(title)
    line = (f"{len(passed)} of {len(results)} steps passed" + (f", {len(noted)} with a note" if noted else "")
            + f" in {seconds:.0f} s")
    tests = totals_line(results)
    report.lines.append(line + (f"; tests run: {tests}." if tests else "."))
    unchanged = [r.step.name for r in results if r.unchanged]
    if unchanged:
        more = len(unchanged) - UNCHANGED_SHOWN
        report.lines.append(f"Not run again, their inputs unchanged since they last passed: {', '.join(unchanged[:UNCHANGED_SHOWN])}"
                            + (f" and {more} more" if more > 0 else "") + " (`--fresh` runs them; `--verbose` names each).")
    for r in failed:
        problems = r.parsed.problems
        shown = problems[:PROBLEMS_PER_STEP]
        more = len(problems) - len(shown)
        blocks = [Code(shown + ([f"... and {more} more"] if more > 0 else []))]
        if r.log:
            blocks.append(f"Full output: {r.log}")
        report.section(f"Failed: {r.step.name} ({r.parsed.summary})", *blocks, level=2)
    for r in noted:
        problems = r.parsed.problems[:PROBLEMS_PER_STEP]
        report.section(f"Note: {r.step.name} (never fails the gate)", Code(problems), level=2)
    warnings = [(r.step.name, w) for r in results for w in r.parsed.warnings]
    if warnings:
        unique = list(dict.fromkeys(w for _, w in warnings))
        report.section(f"Warnings ({len(unique)})", Bullets(unique[:WARNINGS_SHOWN] + (
            [f"... and {len(unique) - WARNINGS_SHOWN} more"] if len(unique) > WARNINGS_SHOWN else [])))
    if skipped:
        reasons = {}
        for r in skipped:
            reasons.setdefault(r.reason, []).append(r.step.name)
        report.section("Skipped", Bullets([f"{len(names)} because {reason}: {', '.join(names[:6])}"
                                           + (" ..." if len(names) > 6 else "") for reason, names in reasons.items()]))
    if verbose:
        report.section("Steps", Table(["Step", "Result", "Seconds", "Summary"],
                                      [[r.step.name, r.state, f"{r.seconds:.1f}", r.parsed.summary or r.reason] for r in results]))
    return report


REFUSED = ("**Commit refused: the gate has not passed on these files as they are staged.** Run the gate and chain the commit on "
           "it (`gate && git commit ...`). A run narrowed with --only, --skip or --quick does not count.")


AT_COMMIT_SHOWN = 10
UNCHANGED_SHOWN = 6


def at_commit(root, config, environ, git, runner=subprocess.run, which=None):
    """
    (lines for the report, the failed results) of the steps marked "atCommit", run on what is staged, when the commit is not what the
    passing run saw: it leaves out a file the run saw, or HEAD moved since (1.235.0). Nothing runs when the commit is that tree.
    """
    entry = stamp.covering(root, git)
    if entry is None:
        return [], []
    left, moved = stamp.left_out(root, entry, git)
    if not left and not moved:
        return [], []
    try:
        marked = [s for _, steps in load(root, config, environ) for s in steps if s.at_commit]
    except GateError as error:
        return [f"The atCommit steps could not be read: {error}"], []
    if not marked:
        return [], []
    env = tree.staged_environ(environ, root)
    options = {"runner": runner} if runner is not subprocess.run else {}
    if which is not None:
        options["which"] = which
    results = [run_step(replace(s, run=list(s.at_commit), inputs=()), root, env, None, **options) for s in marked]
    why = []
    if left:
        why.append(f"it leaves out {len(left)} file{'s' if len(left) != 1 else ''} the run saw ("
                   + ", ".join(left[:AT_COMMIT_SHOWN]) + (" ..." if len(left) > AT_COMMIT_SHOWN else "") + ")")
    if moved:
        why.append("HEAD moved since the run")
    lines = [f"The commit is not the tree the run checked ({'; '.join(why)}), so {len(results)} step"
             f"{'s' if len(results) != 1 else ''} ran again on what is staged: "
             + ", ".join(f"{r.step.name} {r.state}" for r in results) + "."]
    return lines, [r for r in results if r.state == "failed"]


def _holds(root, git, environ):
    """The game runs' holds on this commit (1.236.0), for a repository that has game runs; none for one that does not."""
    from .. import game_runs
    if not (Path(root) / game_runs.CONFIG).is_file():
        return []
    staged = tree.Staged(root, environ)
    paths = sorted(stamp.staged_state(root, git))

    def read(name):
        return staged.read_text(name, "utf-8-sig") if staged.is_file(name) else None
    return game_runs.commit_holds(root, paths, read, environ)


def upload_records(root, git=subprocess.run):
    """The upload records a commit holds when its one staged file is the Workshop catalogue and they are all it changes there
    (steam/publish/record_shape.py), else None (1.301.0). An upload writes its record after the gate last ran, so without this
    the guard refused every one (phobos-rimworld, 15-22 Dec 2026)."""
    from ..steam.publish import record_shape
    try:
        staged = stamp.staged_state(root, git)
    except stamp.StampError:
        return None
    blob = staged.get(record_shape.CATALOGUE)
    if list(staged) != [record_shape.CATALOGUE] or blob == stamp.DELETED or blob.startswith("commit:"):
        return None
    old, new = stamp.text_at(root, f"HEAD:{record_shape.CATALOGUE}", git), stamp.text_at(root, blob, git)
    if old is None or new is None:
        return None
    return record_shape.records_only(old, new) or None


def verify_report(root, git, config=CONFIG, environ=None, runner=subprocess.run, which=None):
    """(report, exit code) for --verify-staged."""
    environ = os.environ if environ is None else environ
    try:
        covered, missing, when = stamp.verify(root, git)
        lines, failed = at_commit(root, config, environ, git, runner, which) if covered and when else ([], [])
    except stamp.StampError as error:
        return Report("Gate: cannot check the commit", [str(error)]), EXIT_FAILED
    records = None if covered else upload_records(root, git)
    if records:
        from ..steam.publish.record_shape import words
        return Report("Gate: commit covered", [
            f"**Upload records only** ({words(records)}): the commit's one file is the Workshop catalogue, changed only as an "
            "upload records it, so it needs no full run (1.301.0; the owner's choice of 22 Dec 2026)."]), EXIT_OK
    holds = _holds(root, git, environ) if covered else []
    if covered and holds:
        report = Report("Gate: commit refused", ["**Commit refused: a night game run found a problem in a mod this commit changes**, "
                                                  "with the version it still has (the owner's choice of 13 Dec 2026). Fix it in a new "
                                                  "version of that mod (raise its version in this commit), or accept the finding in "
                                                  "config/game-runs.json's accepted, with its id, the mod and why.", *lines])
        for hold in holds:
            report.section(f"{hold['mod']} {hold['version']}: the {hold['kind']} run ({hold['mods']}) of {hold['finished']}",
                           Bullets([f"{f['id']}: {f['headline'][:200]}" for f in hold["findings"][:5]]
                                   + [f"changed here: {', '.join(hold['files'])}"]), level=2)
        return report, EXIT_FAILED
    if covered and failed:
        report = Report("Gate: commit refused", ["**Commit refused: a check fails on what is staged**, though it passed on the "
                                                  "working tree. Stage what it needs, or leave out what needs it.", *lines])
        for r in failed:
            report.section(f"Failed on what is staged: {r.step.name} ({r.parsed.summary})",
                           Code(r.parsed.problems[:PROBLEMS_PER_STEP]), level=2)
        return report, EXIT_FAILED
    if covered:
        return Report("Gate: commit covered", [f"A passing run{' at ' + when if when else ''} checked every staged file."
                                                if when else "Nothing staged.", *lines]), EXIT_OK
    report = Report("Gate: commit refused", [REFUSED])
    report.lines.append(f"The newest passing run was at {when}." if when else "No passing run is noted in this clone yet.")
    report.section("Staged files no passing run saw like this", Bullets(missing[:20] + ([f"... and {len(missing) - 20} more"]
                                                                                         if len(missing) > 20 else [])))
    return report, EXIT_FAILED


def main(argv=None, out=None, environ=None, runner=None, which=None, git=subprocess.run):
    out = out or sys.stdout
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    root = Path(args.root or ".").resolve()
    environ = os.environ if environ is None else environ
    redact = None if args.no_redact else home_redactor()
    if args.verify_staged:
        report, code = verify_report(root, git, args.config, environ, runner or subprocess.run, which)
        print(envelope_text("gate", report, redact) if args.json else render_markdown(report, redact), file=out)
        return code
    options = {}
    if runner is not None:
        options["runner"] = runner
    if which is not None:
        options["which"] = which
    try:
        stages = select(load(root, args.config, environ), args.only, args.skip, args.quick)
        if not any(steps for _, steps in stages):
            if args.quick and not (args.only or args.skip):
                report = Report("Gate: no quick steps", [f"{args.config} marks no step quick, so there is nothing to run before the whole gate."])
                print(envelope_text("gate", report, redact) if args.json else render_markdown(report, redact), file=out)
                return EXIT_OK
            raise GateError("No steps match")
        if args.list:
            report, code = list_report(stages), EXIT_OK
        else:
            full = not (args.only or args.skip or args.quick)
            before = _state(root, git) if full else None
            started = time.monotonic()
            logs = cache.folder("gate-logs", environ=environ) / root.name
            remembered_at = inputs.state_file(root, environ)
            remembered = inputs.load(remembered_at)
            options["remembered"] = {} if args.fresh else dict(remembered)
            if git is not subprocess.run:
                options["git"] = git
            # Every step reads afresh too: nothing a tool kept of a file stands in for reading it (filepieces.py, 1.314.0).
            asked = {**environ, filepieces.FRESH: "1"} if args.fresh else environ
            # A quick run says every fault at once: stopping at the first stage would save no time and cost another round.
            results = run(stages, root, asked, args.jobs, args.keep_going or args.quick, logs, **options)
            try:
                inputs.save(remembered_at, remembered, results)
            except OSError as error:
                report_note = f"Could not remember which steps' inputs passed: {error}"
            else:
                report_note = ""
            report = result_report(results, time.monotonic() - started, args.verbose)
            if report_note:
                report.lines.append(report_note)
            code = EXIT_FAILED if any(r.state == "failed" for r in results) else EXIT_OK
            if code == EXIT_OK and before is not None:
                after = _state(root, git)
                try:
                    if after is not None:
                        noted = stamp.record(root, before, after, git)
                        report.lines.append(f"Noted for the commit guard: {noted} changed files as checked.")
                except (stamp.StampError, OSError) as error:
                    report.lines.append(f"Could not note this pass for the commit guard: {error}")
    except GateError as error:
        report, code = Report("Gate: error", [str(error)]), EXIT_USAGE
    print(envelope_text("gate", report, redact) if args.json
          else render_markdown(report, redact), file=out)
    return code


def _state(root, git):
    """The working tree's changed files, or None when root is not the top of a git repository (the guard has nothing to note)."""
    try:
        if not stamp.is_top(root, git):
            return None
        return stamp.working_state(root, git)
    except stamp.StampError:
        return None


MANIFEST = {"game": None, "parser": build_parser, "effect": RUNS,
            "note": "builds the repository and runs its tests"}
