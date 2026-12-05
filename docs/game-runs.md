# Game runs: the game started by the tools to check itself

The tools start the game on their own, with a repository's mods, let it load to its main menu and close itself, and read its log
for what went wrong on the way. The first kind of run is the start-up check (GR1, phobos-rimworld's
`docs/development/game-runs.md`): errors that only a full start shows, such as a Def that will not load or a patch whose target is
gone.

## Read this first

- **It starts the game, so it uses the graphics card**: `take --apply` only from the night queue or on the owner's word, never while
  they play. It is refused while the game runs.
- **It never writes the player's saves, settings, mod list or log.** The game runs on a data folder of its own in the kit's cache
  (the player's mod list and every settings file copied in, mods' own included, the sound off). RimWorld writes Player.log in the player's folder whatever it is
  started with, and moves the one before to Player-prev.log, so the **log guard** copies the player's logs aside first and puts them
  back exactly afterwards, keeping the run's own log with its result. If the tools stop half-way, the next guard puts them back
  first. `pictures take` uses the same guard.
- **A finding never fails a gate** (the owner's card: "a note and a refused release"). `list --gate` is for a step marked
  `"advisory": true`, and a Workshop upload (`steam-publish`) of a mod is refused while the last run that loaded that version of it
  has findings naming that mod, or naming none; a Private upload with `--acknowledge-hold` still may not pass it, as with every blocker that is not a hold.
- **Our mods alone each time, the full list weekly** (the owner's card). A run of `ours` is due when the game's build or an
  installed mod of ours changed since its last run (each install's record); a run of `all` when its last run is older than
  `fullEveryDays` (7) or the game's build changed. `take --stale` takes only what is due.
- **The game must answer the run argument.** In phobos-rimworld, D'thorga Framework's `GameRuns` does: started with
  `-dthorga-run=KIND:FOLDER`, it waits at the main menu, writes `FOLDER/run.json` and closes. A Framework older than the one that
  added it loads, never writes `run.json`, and never closes: the run is then closed after its timeout and both are findings.

## Examples

```text
python -m phobos_modkit game-runs list --root ../phobos-rimworld                          # each run: fresh or due, and its findings
python -m phobos_modkit game-runs list --root ../phobos-rimworld --gate                   # one line per finding, for an advisory gate step
python -m phobos_modkit game-runs take --root ../phobos-rimworld --kind startup           # what a run of ours would start
python -m phobos_modkit game-runs take --root ../phobos-rimworld --kind startup --stale --apply   # the night queue's step
python -m phobos_modkit game-runs take --root ../phobos-rimworld --mods all --apply       # the player's whole list, now
```

## Reports and options

<!-- generated: options game-runs -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | Each run's last result: fresh or due, and what it found. | reads only |
| `take` | Starts the game for a run and reads its log. Starts the game on a data folder of its own in the kit's cache; the player's logs are put back. | runs other programs, with `--apply` |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository whose config/game-runs.json lists the runs. Required. |  |
| `--gate` | `list` | for an advisory gate step: one line per finding, and exit 1 when there is one |  |
| `--kind VALUE` | `take` | the kind of run | `startup` |
| `--mods VALUE` | `take` | our mods alone, or the player's whole list. One of `all`, `ours`. | `ours` |
| `--stale` | `take` | only the runs of this kind that are due, with ours and with all |  |
| `--apply` | `take` | start the game; without it, what it would do |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

### The repository's list: `config/game-runs.json`

```json
{
  "game": "rimworld",
  "argument": "-dthorga-run={kind}:{folder}",
  "always": ["brrainz.harmony"],
  "fullEveryDays": 7,
  "marks": {
    "assembly": ["Phobos*"],
    "namespace": ["Phobos"],
    "caller": ["Phobos"],
    "source": ["D'thorga *"],
    "headline": ["[D'thorga *"],
    "category": ["D'thorga *"]
  },
  "kinds": [{"name": "startup", "what": "The game loads with our mods and reaches its main menu.", "timeout": 1800}]
}
```

- **`argument`**: what starts a run in the game's own code; `{kind}` and `{folder}` are filled in. The folder is in the kit's cache.
- **`always`**: mods a run of `ours` loads besides the game, its expansions, the repository's mods (`config/products.json`) and
  everything they need, such as a loader.
- **`marks`**: what makes a log message ours, by the kind of clue the log reader found (`source`, `assembly`, `namespace`,
  `caller`; shell patterns, no case), plus `headline` patterns and `category` patterns (the logger's category, as the log
  writes it before the message). A file in one of the repository's mod folders, or its Workshop item,
  is always ours. A clue that a mod only patches a method on the stack never is: it is involved, rarely the cause.
- **`kinds`**: each kind of run, with an optional `timeout` in seconds (default 1800).

## What a run keeps

In the kit's cache, `game-runs/<repository>/<kind>-<ours|all>/`: `data` (the game's data folder for the run), `run` (what the game
wrote, `run.json` last), `logs` (the run's own logs, from the log guard) and `result.json`; each run also adds a line to
`game-runs/<repository>/history.jsonl`. The guard's aside copies are in `game-runs/log-guard/<game>/` only while a run goes on.

## What counts as a finding

- An **error or a warning with one of our marks**, in either run (1.195.0; the owner, 6 Dec 2026: counting any error "is going to
  fail 100% of the time otherwise", with a mod list as large as theirs).
- **A run that never reached the main menu** (no `run.json`), and **one that did not close itself** within its timeout.

**Which mod a finding is about**: the mod whose folder a file in the message lies in, whose installed copy ships an assembly the
message's stack names (`PhobosRadio.dll` is the Radio Framework's), or whose package ID the message names (1.195.1). A file the game
lists under "Possible Matches" for a name it could not resolve only mentions the name, and never makes a message ours. An upload of a mod is refused by a finding that names it, and
by one that names no mod at all (the owner's choice of 6 Dec 2026: work the mod out from the code first, and hold every upload only
for what cannot be put on one).

Errors that are not findings are counted as "others' errors", for a glance, never listed.

## For a new game

A game's adapter answers `log_folder`, `run_mods`, `prepare_run`, `run_arguments`, `run_logs` and `parse_log` (RimWorld's, in
`games/rimworld/mod_list.py`, is the first), and the game's own code answers the run argument and writes `run.json`.
