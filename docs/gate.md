# The gate: every check before a commit, and only what failed

The gate runs a list of builds, tests and checks the repository keeps, finds repeated steps by glob, and prints a few lines: made
at the owner's request for tools that keep agent sessions lean.

## Read this first

- **Commit only on its exit code**: `python -m phobos_modkit gate && git commit ...` ([the codes](#failures-and-exit-codes)).
- **Use it, not a shell loop of your own.** A session that checks its work before a commit used to type a long shell loop of
  builds, tests and checks, then read pages of their output for the one line that mattered; phobos-rimworld's loop had quietly
  missed four of its seven test projects.
- **A passing run prints three lines.** A failing one names each failed step with its errors, failed tests and their
  messages (at most 12 each), and where its full output was kept: the kit's cache folder, `gate-logs/<repository>/`.
  Open that file only when the summary is not enough.
- **A failed stage stops the stages after it** (tests are pointless when the builds failed); `--keep-going` runs
  them anyway. Steps inside a stage all run.
- **A slow step can name its inputs, and then runs only when they change** (`inputs`, 1.226.0): when its files and its command
  are as they were at its last passing run, it passes without running, and the report names it under "Not run again".
  `--fresh` runs every step, and has each of the kit's tools read every file afresh, whatever it keeps of one (1.314.0:
  `PHOBOS_MODKIT_FRESH=1`, for the steps' own programs to heed too). A clone with no runs remembered, CI's included, runs everything.
- **A quick check can run again on what the commit holds** (`atCommit`, 1.235.0): when a commit leaves out a file the passing run
  saw, or HEAD moved since it ran, the commit guard runs the marked steps on what is staged, and one that fails refuses the commit.
  A check sees what is staged only if it reads through `phobos_modkit.gate.tree` ([below](#checks-that-read-what-the-commit-holds)).
- **A step whose program is missing is skipped, and says so** ("requires"), so a machine without Rust can still run
  the Python checks. The report lists what was skipped and why.

## Examples

```text
python -m phobos_modkit gate                       every step
python -m phobos_modkit gate --list                the steps, expanded, without running them
python -m phobos_modkit gate --only "test *"       only steps whose name matches; --skip leaves them out
python -m phobos_modkit gate --verbose             a row for every step, with its time
python -m phobos_modkit gate --fresh               every step, even those whose inputs are unchanged since they passed
python -m phobos_modkit gate --json                the same report as JSON
```

Run it from the kit's `python` folder with `--root` naming the repository (`--root ..` for the kit itself), or through
a consumer's thin script (phobos-rimworld: `python scripts/check-all.py`).

## Reports and options

<!-- generated: options gate -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

Effect: runs other programs. Builds the repository and runs its tests.

| Option | What it does | Default |
| --- | --- | --- |
| `--root VALUE` | the repository (default: the current folder) |  |
| `--config VALUE` | the step list, relative to the root (default config/gate.json) | `config/gate.json` |
| `--only PATTERN` | run only steps whose name matches (wildcards \* and ?); repeatable |  |
| `--skip PATTERN` | leave out matching steps; repeatable |  |
| `--quick` | run only the steps the list marks quick: seconds, before a wait for the whole gate, which still decides |  |
| `--jobs N` | lanes run at once (default up to 4) | `4` |
| `--keep-going` | run later stages even when a stage failed |  |
| `--fresh` | run every step, even one whose inputs are unchanged since it last passed |  |
| `--list` | show the steps, expanded, without running them |  |
| `--verify-staged` | run nothing: exit 0 only when a full passing run saw every staged file as it is staged (a pre-commit hook) |  |
| `--verbose` | list every step, not only the failed ones |  |

- It also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--config`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

### The step list: config/gate.json

```json
{
  "schemaVersion": 1,
  "stages": [
    {"name": "Build and check", "steps": [
      {"name": "build {stem}", "each": "src/*/*.csproj", "lane": "dotnet", "parser": "msbuild", "requires": "dotnet",
       "run": ["dotnet", "build", "{path}", "--nologo", "-v", "q"]},
      {"name": "python tests", "parser": "unittest", "run": ["{python}", "-m", "unittest", "discover", "-s", "tests"]}
    ]}
  ]
}
```

| Field | Meaning |
| --- | --- |
| `stages` | Run in order. A failed stage skips the rest unless `--keep-going` |
| `name` | The step's name in the report; `--only` and `--skip` match it |
| `run` | The program and its arguments, never through a shell |
| `each` | A glob, or a list of them, relative to the root: the step repeats for every file found, in sorted order |
| `lane` | Steps sharing a lane run one after another; lanes run side by side (`--jobs`, default up to 4). Give builds that share output folders one lane. Default: the step's own name |
| `parser` | `msbuild`, `dotnet-test`, `unittest`, `cargo` or `text` (the default: the exit code, and the output's last lines on failure) |
| `requires` | A program that must be on the PATH, else the step is skipped |
| `cwd`, `env` | A folder relative to the root; extra environment variables |
| `timeout` | Seconds before the step is ended, with everything it started (default 1800) |
| `advisory` | `true` for a step that reports and never fails (1.187.0): an error exit shows its last lines under "Note" in the report, the step counts as "noted", and the gate still passes. For a report the owner wants to see at every run, such as [pictures](pictures.md) older than their code |
| `holds` | A lock the step's lane holds while it runs, by name, such as `build` (1.103.0): the lane waits while another tool builds the same repository (an install script, another session's gate) and fails, naming the holder, after 15 minutes. Give every step that builds into the repository's own output folders `"holds": "build"`; see [the build lock](#the-build-lock) |
| `quick` | `true` for a step that needs seconds, builds nothing and needs nothing set up (1.384.0). `--quick` runs those alone, and `land start` does so before it waits for the PC. The kit's own steps are quick |
| `inputs` | Glob patterns of the files the step reads, relative to the root, such as `["src/**/*.cs", "docs/reference/**"]` (1.226.0). The step runs only when one of them, a new one, or the step's own `run`, `cwd`, `env` or `inputs` changed since its last passing run; otherwise it passes saying its inputs are unchanged. In a git repository the files are those git tracks or would track, so ignored build output never counts; a submodule is one entry to git, so name its folder itself, and it counts by the commit it has checked out (1.226.2). **List everything the step reads**, its own script included: a file left out is a change the gate cannot see. Fingerprints are kept in the kit's cache folder, `gate-inputs/`; a failed run is never remembered. For a step slow enough to matter and whose inputs are few and known, such as a documentation site's build |
| `outputs` | What the step makes, ignored files too (1.386.0). **Name it on every build that has `inputs`**: it is skipped only while they are byte for byte as its last pass left them, so a file cleaned away, or built since by another tool, makes it run |
| `builtInputs` | Files the step reads that other steps make, which `inputs` never sees, since git ignores them (1.386.0). They count by their bytes, whoever made them |
| `state` | A run list whose answer counts as an input (1.386.0): program versions, or files outside the repository, such as a library an update replaces. Asked once in a gate run, from the root |
| `atCommit` | `true`, or a run list (1.235.0): the commit guard runs the step again, or this command instead (a quicker part of it), on what is staged, whenever the commit is not the tree its passing run saw. For a quick check whose answer depends on which files exist or what they say, such as links between documents; it must read through `phobos_modkit.gate.tree` to see what is staged ([checks that read what the commit holds](#checks-that-read-what-the-commit-holds)) |

The three beside `inputs` need it. A pattern of theirs that finds nothing, or a `state` command that fails, never excuses a step: it runs, and
is not remembered.

Placeholders work in `name`, `run`, `cwd`, `env`, `inputs` and those three: `{python}` (the interpreter running the gate), `{root}`,
`{cargo_target}` (where the kit's Rust tools build, outside any repository), `{env:NAME}`; and in an `each` step
`{path}` (relative, forward slashes), `{name}`, `{stem}` and `{dir}`. Every step runs with `PYTHONIOENCODING=utf-8`,
`DOTNET_CLI_UI_LANGUAGE=en` and `DOTNET_NOLOGO=1` unless the step sets them, so the parsers see English, UTF-8 output.
Git's file watcher (`core.fsmonitor`) is off for every git a step starts (1.321.0): it is added through `GIT_CONFIG_COUNT`, after any
settings already there. A repository a test makes would otherwise start a watcher of its own, and one that hangs holds the gate.

## Outputs

### What each parser keeps

| Parser | Keeps | Summary |
| --- | --- | --- |
| `msbuild` | `file:line: CODE message` for each error and warning, once (MSBuild prints each twice), paths relative to the root | "built", "built, 2 warnings", "3 errors" |
| `dotnet-test` | Compile errors as above; each failed test with the first line of its message | "56 passed", "1 of 42 failed", "did not build: 2 errors" |
| `unittest` | Each FAIL and ERROR as `Class.test: last line of the traceback` (Python 3.10 and later) | "236 passed", "2 of 236 failed" |
| `cargo` | Errors and warnings with their `-->` location; failed tests, each with where it panicked and what it said; files `cargo fmt --check` would change | "12 passed", "1 of 3 failed", "2 files not formatted" |
| `text` | The last 15 lines when the step fails | "ok", "failed" |

The formats are the tools' console output as their authors print it (Microsoft's MSBuild and VSTest, the Python
project's unittest, the Rust project's cargo); the tests use outputs written by hand in those shapes. Anything a
parser does not recognise still fails the step by its exit code, with the output's tail.

## Effects

It runs what it is told to: it never commits or pushes, and writes only to the cache and, after a full pass, to its note
for the commit guard inside the repository's `.git` folder.

### The commit guard

A gate that passes is only useful if the commit that follows is the thing it checked. Chained with `&&` it is; piped through
`tail`, or followed by another edit, it is not (a broken commit went in that way). So:

- **After a full passing run** (no `--only` or `--skip`), the gate notes every file that differs from HEAD, by the blob git
  would store for it, in `.git/phobos-gate/passes.json` (the last 20 passes). A file that changed while the gate ran is left
  out, since the gate may have read either version.
- **`gate --verify-staged`** runs nothing. It exits 0 only when one noted pass saw every staged file exactly as staged; else
  it names the files and exits 1. A repository makes it its pre-commit hook:

  ```sh
  #!/bin/sh
  exec python scripts/check-all.py --verify-staged
  ```

  and each clone turns hooks on once with `git config core.hooksPath .githooks`.
- Sessions sharing a tree: one session's failing run does not undo another's earlier pass, and a pass covers any file it
  saw, whoever commits it. A commit of paths (`git commit -- a b`) is judged on those paths alone, as git stages them.
- **It cannot pass a commit that stages only part of a file** (`git add -p`, or a patch applied to the index): the gate
  checked the whole file as it stood. When another session has uncommitted changes in a file you need, wait for its
  commit, or agree to commit the file together.
- The guard is no stronger than the gate's list: it proves the files were checked, not that the checks are enough.
- **One commit passes with no run: Workshop upload records** (1.301.0, the owner's choice of 22 Dec 2026). When the only staged
  file is `config/workshop-publishing.json` and its change from HEAD is upload records and nothing else (a version sent, its date
  and visibility, a new item's number, in a catalogue whose layout sets `commitRecords`), the guard says "Upload records only" and
  lets it through. An upload writes its record after any gate run, so without this the guard refused every upload's own commit
  (phobos-rimworld, 15-22 Dec 2026). What counts is narrow, and anything else is refused as before:
  [workshop-publishing.md](workshop-publishing.md#records-committed-by-the-upload).
- **A commit that is not the tree the run checked** (it leaves out a file the run saw, such as a picture nobody staged or another
  session's work, or HEAD moved since the run) runs the steps marked `atCommit` again, on what is staged. One that fails refuses the
  commit, naming the files left out; stage what it needs, or leave out what needs it. When the commit is the tree the run saw, nothing
  runs. phobos-rimworld's CI failed 9 times in a week on links and keys that held on the PC only because of files never committed
  (7-12 Dec 2026).

- **A game run's finding holds commits to its mod** (1.236.0, the owner's choice of 13 Dec 2026): in a repository with game runs,
  a commit that changes a mod's files (its folder and its `paths` in `config/products.json`) is refused while the last run that
  loaded the version its changelog still names found a problem naming it. Raise the mod's version in the commit, or accept the
  finding in `config/game-runs.json` with why ([game runs](game-runs.md)).

### Checks that read what the commit holds

`phobos_modkit.gate.tree.at(root)` gives the tree a check should read: the working tree, or, when the commit guard runs it
(`PHOBOS_TREE=staged`), what is staged, read from git's index without touching the working tree, by the hook's own
`GIT_INDEX_FILE` so that `git commit <paths>` is read as it will commit.

| Call | Gives |
| --- | --- |
| `files()` | Every file, sorted, as forward-slash paths from the root: those git tracks or would track, never an ignored one |
| `exists(name)`, `is_file(name)` | Whether it is a file, or a folder holding one (a submodule counts as a folder) |
| `glob(*patterns)` | The files matching any pattern; `**` crosses folders, `*` and `?` stay inside one |
| `read_text(name)`, `read_bytes(name)` | Its content; on the staged tree, `prefetch(names)` first reads many in one git process |

The staged tree holds what git stores, so its line endings are git's (LF where `core.autocrlf` converts them), as CI checks out.
`tree.one_text(root, name)` reads one file the same way, straight from disk outside the commit guard (1.281.0).

### The kit's own steps: the card files

**A repository with a `config/decisions.json` gets a step "decisions file", and one with a `config/picks.json` a step "picks
file"**, added to the first stage of its gate without a line in `config/gate.json` (1.281.0; the owner's answer of 18 Dec 2026,
card `gate-reads-decisions`). Each runs the kit's own reader on the file (`decisions check`, `picks check`), the reader D'thorga
Companion's pages use, and fails with its reason; it is marked atCommit, so the commit guard reads what is staged too. A card the
reader refuses (an option id `x1.5`) is refused at the commit, where it would otherwise have emptied the whole repository from the
Decisions page. A step of the same name in `config/gate.json` stands instead of the kit's; `--skip "decisions file"` leaves it out
of one run.

**A repository with a `config/designs` folder gets a step "design progress"** the same way (1.284.0, phobos-rimworld's slice
dp-s2): `design-progress check`, which reads the design lists and holds them to the changelogs (`docs/design-progress.md`). Since
then the card steps also refuse a card's or a pick's `slices` naming a slice no list holds.

### The build lock

**One build at a time in a repository** (1.103.0; the owner's report of 23 Nov 2026: an install failed with "being used by another
process" because another session's gate was building the same projects at the same moment). `phobos_modkit.build_lock.held(root,
purpose)` holds the repository's lock while a block runs; another holder makes it wait, saying who holds it and since when, then go on.
It gives up after 15 minutes (`BuildBusy`, naming the holder), and a lock a stopped run left behind is broken
on sight: one whose process has ended (1.363.0), or one older than an hour. The lock files live in the kit's cache (`locks/`), one per repository and name, never in a repository.

- **The gate** takes it for every lane with a step that `holds` it; a wait shows as a warning on the lane's first step.
- **A repository's own build scripts** take it around their builds: `with build_lock.held(ROOT, "an install", log=print): ...`.
- It guards only builds that go through these tools. A build run by hand, or by an editor, can still meet one.

## Failures and exit codes

- **0** means every step passed; **1** means one failed; **2** means the list itself is wrong or nothing matched.
- With `--verify-staged`, **0** only when one noted pass saw every staged file exactly as staged, and every `atCommit` step it ran
  passed; else **1**, naming the files or the failed steps.
- A lane that waits 15 minutes for the [build lock](#the-build-lock) fails, naming the holder.

## Limits

- The gate runs on the PC before a commit; GitHub's checks after a push run on GitHub's machines. Running those on the owner's PC
  instead, once the repositories are private, is planned in [self-hosted-runner.md](self-hosted-runner.md).
- Lanes share the machine: four lanes of builds would compete for the same processor. Give heavy steps one lane.
- The parsers read console output, which tools may change between versions; a change shows as a failed step whose
  problems are the output's tail rather than tidy lines. The fix is the parser, here.
- Steps never see the terminal, so a program that asks a question will wait until its timeout.
