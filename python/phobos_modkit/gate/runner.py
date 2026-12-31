"""Load a gate's steps, run them in stages and lanes, and build the report.

config/gate.json:

    {
      "schemaVersion": 1,
      "stages": [
        {"name": "Build and check", "steps": [
          {"name": "build {stem}", "each": "src/*/*.csproj", "lane": "dotnet", "parser": "msbuild",
           "run": ["dotnet", "build", "{path}", "--nologo", "-v", "q"], "requires": "dotnet"},
          {"name": "python tests", "parser": "unittest", "run": ["{python}", "-m", "unittest", "discover", "-s", "tests"]}
        ]},
        {"name": "Tests", "steps": [ ... ]}
      ]
    }

A step may say it "holds" a lock by name ("holds": "build", 1.103.0): its lane then runs inside the repository's lock of that name
(build_lock), so a gate and another tool building the same projects into the same folders never build at once; the second waits.

A step may name its "inputs" (glob patterns of the files it reads, 1.226.0): it then runs only when one of them, or its command,
changed since its last passing run, and otherwise passes saying its inputs are unchanged (inputs.py). Beside them it may name what git
does not keep (1.386.0): its "outputs", its "builtInputs", and a "state" command.

A step may be marked "quick" (1.384.0, slice sc-s11 of phobos-rimworld's list): one that needs seconds, no build and nothing set up. `--quick` runs
those alone, which `land start` does before it waits for the PC. The kit's own steps are quick.

A step may be run "atCommit" (1.235.0): true runs its own command again, a list runs that command instead (a quicker part of it). The
commit guard runs these with PHOBOS_TREE=staged, reading what the commit would hold through tree.py, whenever the commit leaves out
a file the passing run saw or HEAD moved since it ran; one that fails refuses the commit (cli.py).

**The kit adds its own steps** (1.281.0; the owner's answer of 18 Dec 2026, card gate-reads-decisions): a repository with a
config/decisions.json gets "decisions file", and one with a config/picks.json "picks file", in its first stage. Each runs the kit's
own reader on the file (`decisions check`, `picks check`) and fails with the reader's reason, and runs again at the commit on what is
staged, so a card the Companion's pages would refuse never reaches a commit. A step of the same name in the gate's list stands instead.
A repository with a config/designs folder gets "design progress" too (1.284.0, phobos-rimworld's slice dp-s2): `design-progress
check`, which holds its design lists to its changelogs.

Every step runs with git's file watcher off, and one past its "timeout" is ended with everything it started (1.321.0,
child_runs.py).

Placeholders in a step's name, run, cwd and env: {python} (this interpreter), {root}, {cargo_target} (where the kit's
Rust tools build), {env:NAME}; and for an "each" step {path} (relative, forward slashes), {name}, {stem} and {dir}.
A step whose "requires" program is not on the PATH is skipped and says so. A failed stage stops the stages after it,
unless the caller keeps going.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
import fnmatch
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from .. import build_lock, child_runs, native
from . import inputs as inputs_module
from .parsers import PARSERS, Parsed

CONFIG = "config/gate.json"
DEFAULT_TIMEOUT = 1800
LISTS = {"inputs": "a list of glob patterns", "builtInputs": "a list of glob patterns", "outputs": "a list of glob patterns",
         "state": "a run list"}
PLACEHOLDER = re.compile(r"\{(env:[A-Za-z_][A-Za-z0-9_]*|[a-z_]+)\}")


class GateError(ValueError):
    pass


@dataclass
class Step:
    name: str
    run: list
    stage: str
    lane: str
    parser: str = "text"
    cwd: str = ""
    env: dict = field(default_factory=dict)
    requires: str = ""
    timeout: int = DEFAULT_TIMEOUT
    holds: str = ""                   # a lock the step's lane holds while it runs (build_lock; 1.103.0)
    advisory: bool = False            # an error exit is a note in the report, never a failure (1.187.0)
    inputs: tuple = ()                # glob patterns of the files it reads: run again only when they change (1.226.0)
    built_inputs: tuple = ()          # the same for files other steps make, which git ignores (1.386.0)
    outputs: tuple = ()               # what it makes: skipped only while that is as its last pass left it (1.386.0)
    state: tuple = ()                 # a command whose answer counts as an input: programs, files outside the repository (1.386.0)
    at_commit: tuple = ()             # the command the commit guard runs on what is staged (1.235.0)
    quick: bool = False               # needs seconds and nothing built: `--quick` runs these alone (1.384.0)


@dataclass
class Result:
    step: Step
    state: str                        # passed, failed, noted (an advisory step's error exit), skipped
    seconds: float = 0.0
    parsed: Parsed = field(default_factory=Parsed)
    reason: str = ""                  # why a step was skipped
    log: str = ""                     # where a failed step's full output was kept
    fingerprint: str = ""             # its inputs' fingerprint when it has inputs (1.226.0)
    outputs: str = ""                 # a hash of what it made, when it names its outputs (1.386.0)
    unchanged: bool = False           # passed without running: the same inputs passed before


def substitute(value, values, environ):
    def one(match):
        key = match[1]
        if key.startswith("env:"):
            return environ.get(key[4:], "")
        if key not in values:
            raise GateError(f"Unknown placeholder {{{key}}} in {value!r}")
        return values[key]
    return PLACEHOLDER.sub(one, value)


def load(root, config=CONFIG, environ=None):
    """The gate's steps, with every "each" expanded over the files its globs find, in a stable order."""
    root, environ = Path(root), (os.environ if environ is None else environ)
    path = root / config
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise GateError(f"No gate at {config}; write one (docs/gate.md in phobos-modkit)") from None
    except ValueError as error:
        raise GateError(f"{config} is not valid JSON: {error}") from None
    if data.get("schemaVersion") != 1:
        raise GateError(f"{config}: schemaVersion must be 1")
    base = {"python": sys.executable, "root": str(root), "cargo_target": str(native.build_dir(environ))}
    stages = []
    for stage_index, stage in enumerate(data.get("stages", [])):
        stage_name = stage.get("name") or f"stage {stage_index + 1}"
        steps = []
        for spec in stage.get("steps", []):
            if not spec.get("name") or not isinstance(spec.get("run"), list) or not spec["run"]:
                raise GateError(f"{config}: every step needs a name and a run list ({spec!r})")
            if spec.get("parser", "text") not in PARSERS:
                raise GateError(f"{config}: unknown parser {spec['parser']!r}; one of {', '.join(sorted(PARSERS))}")
            for key, what in LISTS.items():
                if not isinstance(spec.get(key, []), list) or not all(isinstance(p, str) and p for p in spec.get(key, [])):
                    raise GateError(f"{config}: a step's {key} are {what} ({spec['name']!r})")
                if spec.get(key) and not spec.get("inputs"):
                    raise GateError(f"{config}: a step's {key} mean nothing without its inputs ({spec['name']!r})")
            at_commit = spec.get("atCommit", False)
            if at_commit is True:
                at_commit = spec["run"]
            if at_commit is not False and not (isinstance(at_commit, list) and at_commit and all(isinstance(p, str) for p in at_commit)):
                raise GateError(f"{config}: a step's atCommit is true or a run list ({spec['name']!r})")
            if not isinstance(spec.get("quick", False), bool):
                raise GateError(f"{config}: a step's quick is true or false ({spec['name']!r})")
            patterns = spec.get("each")
            patterns = [patterns] if isinstance(patterns, str) else patterns
            matches = [None]
            if patterns:
                found = {p.relative_to(root).as_posix() for pattern in patterns for p in root.glob(pattern) if p.is_file()}
                matches = sorted(found)
            for match in matches:
                values = dict(base)
                if match is not None:
                    p = Path(match)
                    values.update(path=match, name=p.name, stem=p.stem, dir=p.parent.as_posix())
                name = substitute(spec["name"], values, environ)
                steps.append(Step(
                    name=name, stage=stage_name,
                    run=[substitute(part, values, environ) for part in spec["run"]],
                    lane=substitute(spec.get("lane", name), values, environ),
                    parser=spec.get("parser", "text"),
                    cwd=substitute(spec.get("cwd", ""), values, environ),
                    env={k: substitute(v, values, environ) for k, v in spec.get("env", {}).items()},
                    requires=spec.get("requires", ""),
                    timeout=int(spec.get("timeout", DEFAULT_TIMEOUT)),
                    holds=str(spec.get("holds", "")),
                    advisory=bool(spec.get("advisory", False)),
                    inputs=tuple(substitute(p, values, environ) for p in spec.get("inputs", [])),
                    built_inputs=tuple(substitute(p, values, environ) for p in spec.get("builtInputs", [])),
                    outputs=tuple(substitute(p, values, environ) for p in spec.get("outputs", [])),
                    state=tuple(substitute(p, values, environ) for p in spec.get("state", [])),
                    at_commit=tuple(substitute(part, values, environ) for part in (at_commit or ())),
                    quick=spec.get("quick", False)))
        stages.append((stage_name, steps))
    return with_kit_steps(root, stages)


KIT_PYTHON = Path(__file__).resolve().parents[2]      # the folder `python -m phobos_modkit` runs from
KIT_STAGE = "Kit checks"
# (step name, the kit command that reads the file, the file): the readers the Companion's pages use (1.281.0).
KIT_READERS = (("decisions file", "decisions", "config/decisions.json"), ("picks file", "picks", "config/picks.json"),
               # 1.284.0 (phobos-rimworld's slice dp-s2, DP7): the design lists, held to the changelogs.
               ("design progress", "design-progress", "config/designs"))


def kit_steps(root, taken=()):
    """The kit's own steps for a repository (1.281.0): one for each card file it has, unless a step of that name is taken."""
    root = Path(root)
    found = []
    for name, command, file in KIT_READERS:
        if name in taken or not (root / file).exists():
            continue
        run = [sys.executable, "-m", "phobos_modkit", command, "check", "--root", str(root)]
        # No inputs: a pin that brings a stricter reader must read an unchanged file again, and a reading takes a moment.
        found.append(Step(name=name, run=run, stage=KIT_STAGE, lane=name, cwd=str(KIT_PYTHON), at_commit=tuple(run), quick=True))
    return found


def with_kit_steps(root, stages):
    """The stages with the kit's own steps in the first one (a stage of their own when there is none)."""
    added = kit_steps(root, {s.name for _, steps in stages for s in steps})
    if not added:
        return stages
    if not stages:
        return [(KIT_STAGE, added)]
    (first, steps), rest = stages[0], stages[1:]
    return [(first, steps + [replace(s, stage=first) for s in added]), *rest]


def select(stages, only=(), skip=(), quick=False):
    """Keep the steps whose name matches any --only pattern (all when none) and no --skip pattern; with `quick`, only those marked so."""
    def wanted(step):
        if quick and not step.quick:
            return False
        if only and not any(fnmatch.fnmatchcase(step.name, p) for p in only):
            return False
        return not any(fnmatch.fnmatchcase(step.name, p) for p in skip)
    return [(name, [s for s in steps if wanted(s)]) for name, steps in stages]


def _log_name(step):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", step.name).strip("-")[:80] + ".txt"


def run_step(step, root, environ, logs=None, which=shutil.which, runner=child_runs.run, clock=time.monotonic, remembered=None,
             git=subprocess.run, known=None):
    if step.requires and not which(step.requires):
        return Result(step, "skipped", reason=f"{step.requires} is not on the PATH")
    fingerprint = ""
    if step.inputs and remembered is not None:
        fingerprint = inputs_module.fingerprint(root, step, git, known, environ)
        before = remembered.get(step.name) or {}
        same = bool(fingerprint) and before.get("fingerprint") == fingerprint
        if same and (not step.outputs or before.get("outputs") == inputs_module.made(root, step.outputs, known)):
            return Result(step, "passed", parsed=Parsed(summary=f"inputs unchanged since its pass at {before.get('at', '?')}"),
                          fingerprint=fingerprint, unchanged=True)
    result = _run_step(step, root, environ, logs, runner, clock)
    result.fingerprint = fingerprint
    if fingerprint and step.outputs and result.state == "passed":
        result.outputs = inputs_module.made(root, step.outputs, known)
        if not result.outputs:
            result.fingerprint = ""       # what it says it makes is not there, so nothing could show that it still is
    return result


def _run_step(step, root, environ, logs, runner, clock):
    env = dict(environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("DOTNET_CLI_UI_LANGUAGE", "en")
    env.setdefault("DOTNET_NOLOGO", "1")
    env.update(step.env)
    env = child_runs.without_watcher(env)
    cwd = Path(root) / step.cwd if step.cwd else Path(root)
    started, stopped = clock(), False
    try:
        done = runner(step.run, cwd=cwd, env=env, capture_output=True, timeout=step.timeout, check=False)
        output = (done.stdout or b"").decode("utf-8", "replace") + (done.stderr or b"").decode("utf-8", "replace")
        ok = done.returncode == 0
    except FileNotFoundError:
        return Result(step, "failed", parsed=Parsed(summary="could not start", problems=[f"{step.run[0]} was not found"]))
    except subprocess.TimeoutExpired as expired:
        output = "".join(part.decode("utf-8", "replace") for part in (expired.stdout, expired.stderr) if isinstance(part, bytes))
        ok, stopped = False, True
        output += f"\n(stopped after {step.timeout} s)"
    seconds = clock() - started
    parsed = PARSERS[step.parser](output, ok, root)
    if stopped and not any("(stopped after" in p for p in parsed.problems):      # a parser may keep only its tool's own words
        parsed.problems.append(f"stopped after {step.timeout} s, with everything it had started")
    if not ok and not parsed.problems:
        parsed.problems = ["exited with an error and printed nothing the gate recognises"]
    result = Result(step, "passed" if ok else "noted" if step.advisory else "failed", seconds, parsed)
    if not ok and logs is not None:
        logs.mkdir(parents=True, exist_ok=True)
        target = logs / _log_name(step)
        target.write_text(output, encoding="utf-8")
        result.log = str(target)
    return result


def run_locked(lane_steps, locks, root, work, lock_options=None):
    """
    Runs a lane's steps inside the repository's locks it names (1.103.0), one after another in name order so two gates never wait on
    each other crosswise. A wait shows as a warning on the lane's first step; a lock held past its wait fails every step of the lane,
    saying who held it.
    """
    options = dict(lock_options or {})
    waits = []

    def nest(index):
        if index == len(locks):
            return work()
        lane = lane_steps[0].lane
        with build_lock.held(root, f"a gate ({lane})", name=locks[index], **options) as taken:
            if taken.waited_for is not None:
                waits.append(f"waited {taken.waited_s:.0f} s for {build_lock.describe(taken.waited_for)} to let go of the "
                             f"{locks[index]} lock")
            return nest(index + 1)

    try:
        results = nest(0)
    except build_lock.BuildBusy as busy:
        return [Result(s, "failed", parsed=Parsed(summary=str(busy), problems=[str(busy)])) for s in lane_steps]
    if waits and results:
        results[0].parsed.warnings.extend(waits)
    return results


def run(stages, root, environ=None, jobs=4, keep_going=False, logs=None, lock_options=None, **step_options):
    """Every stage in order; inside one, each lane's steps in order and the lanes side by side. Returns all results."""
    environ = os.environ if environ is None else environ
    results, stopped = [], False
    step_options.setdefault("known", inputs_module.Known())
    for _, steps in stages:
        if stopped:
            results += [Result(s, "skipped", reason="an earlier stage failed") for s in steps]
            continue
        lanes = {}
        for step in steps:
            lanes.setdefault(step.lane, []).append(step)

        def run_lane(lane_steps):
            locks = sorted({s.holds for s in lane_steps if s.holds})
            if not locks:
                return [run_step(s, root, environ, logs, **step_options) for s in lane_steps]
            return run_locked(lane_steps, locks, root, lambda: [run_step(s, root, environ, logs, **step_options) for s in lane_steps],
                              lock_options)

        with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
            done = list(pool.map(run_lane, lanes.values()))
        order = {id(s): i for i, s in enumerate(steps)}
        stage_results = sorted((r for lane in done for r in lane), key=lambda r: order[id(r.step)])
        results += stage_results
        if any(r.state == "failed" for r in stage_results) and not keep_going:
            stopped = True
    return results
