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
- **A finding also holds commits to the mod it names** (1.236.0, the owner's choice of 13 Dec 2026, "Block commits to that mod
  only"): the commit guard ([gate](gate.md#the-commit-guard)) refuses a commit that changes the mod's files while the version its
  changelog names is the one the run loaded. **Raise the mod's version in the commit**, as its fix does, and it goes through; the
  upload waits for a clean run of the new version. A finding that names no mod holds no commit. **A finding that is right anyway is
  accepted** in `accepted` (below), with why, and then holds neither commits nor uploads.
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
| `standard` | Copies one of the player's saves, the newest by default, as the standard the screens run loads. Copies a save into the kit's cache; the save is only read. | writes, with `--apply` |
| `screens` | Each screen's last picture against the accepted one. | reads only |
| `accept` | Makes the last run's pictures of these screens the accepted ones. Writes the kit's cache only. | writes |
| `flag` | Notes that something is wrong with a screen, until it is accepted again. Writes the kit's cache only. | writes |
| `publish` | Accepted pictures to their docs paths, and offered on the Picks page for the Workshop. Copies pictures into the repository's docs and its Picks list. | writes, with `--apply` |
| `pictures` | The largest picture the game took at the last run, and what each size held in graphics memory. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository whose config/game-runs.json lists the runs. Required. |  |
| `--gate` | `list` | for an advisory gate step: one line per finding, and exit 1 when there is one |  |
| `--kind VALUE` | `take` | the kind of run | `startup` |
| `--mods VALUE` | `take` | our mods alone, or the player's whole list (default: the kind's first). One of `all`, `ours`. |  |
| `--stale` | `take` | only the runs of this kind that are due, with ours and with all |  |
| `--apply` | `take` | start the game; without it, what it would do |  |
| `--save VALUE` | `standard` | the save's name without its extension (default: the newest) |  |
| `--apply` | `standard` | copy it; without it, which it would copy |  |
| `--kind VALUE` | `screens`, `accept`, `flag`, `publish` | the kind of run | `screens` |
| `--screen VALUE` | `accept`, `flag` | a screen's key (accept: may be given more than once). Repeatable. |  |
| `--all` | `accept` | every screen the last run took |  |
| `--words VALUE` | `flag` | what is wrong with it |  |
| `--apply` | `publish` | copy and offer; without it, what it would do |  |
| `--kind VALUE` | `pictures` | the kind of run | `pictures` |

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
- **`accepted`** (1.236.0): findings that are right anyway, each `{"id": "fcba88f2", "mod": "PhobosRadioFramework", "why": "..."}`:
  the finding's id as `list` shows it, the mod folder it is accepted for, and why. It then holds neither that mod's commits nor its
  uploads. Written by hand, in its own commit, so the reason is in the history.

## What a run keeps

In the kit's cache, `game-runs/<repository>/<kind>-<ours|all>/`: `data` (the game's data folder for the run), `run` (what the game
wrote, `run.json` last), `logs` (the run's own logs, from the log guard) and `result.json`; each run also adds a line to
`game-runs/<repository>/history.jsonl`. The guard's aside copies are in `game-runs/log-guard/<game>/` only while a run goes on.

## What counts as a finding

- An **error or a warning with one of our marks**, in either run (1.195.0; the owner, 6 Dec 2026: counting any error "is going to
  fail 100% of the time otherwise", with a mod list as large as theirs).
- **A run that never reached the main menu** (no `run.json`), and **one that did not close itself** within its timeout.

**Which mod a finding is about**: the mod whose folder a file in the message lies in, whose installed copy ships an assembly the
message's stack names (`PhobosRadio.dll` is the Radio Framework's), whose package ID the message names (1.195.1), or whose name
(any of its names in `config/products.json`, old ones included) stands in the message as a whole phrase, the longest name first
(1.233.1: a mod's own note that an error "passed through D'thorga code: Method (D'thorga Radio Framework)" named no mod before,
and held every upload). A file the game
lists under "Possible Matches" for a name it could not resolve only mentions the name, and never makes a message ours. An upload of a mod is refused by a finding that names it, and
by one that names no mod at all (the owner's choice of 6 Dec 2026: work the mod out from the code first, and hold every upload only
for what cannot be put on one).

Errors that are not findings are counted as "others' errors", for a glance, never listed.

## Screens: pictures of each screen, on a copy of a save (1.197.0)

GR3 and GR4 (phobos-rimworld's design record; the owner's go of 6 Dec 2026). The game loads a copy of the player's save, opens each
screen a list names, and saves a picture of each; the tools compare each with the last one the owner accepted.

- **The standard save** is a copy of one of the player's saves, kept in the kit's cache (`game-runs/<repository>/standard/`), never
  committed. `standard --apply` copies the newest (the owner's choice: "the very latest save should be good enough"), or `--save
  NAME`. The player's save is only read. Before each run the copy is put in the run's own data folder (RimWorld: `Saves/DthorgaRun.rws`),
  so the game never opens the player's saves, and an autosave lands in the run's folder.
- **A kind with `"save": true` and `screens`** loads it. A save made with the player's whole list loads only with it, so such a kind
  says `"mods": ["all"]`; it is due as a run of ours is, when an install of ours or the game's build changed.
- **Each screen is one line**: `key` (small letters, digits and dashes; the picture's name), what the game opens (`select`, `tab`,
  `mainTab`, `open`, passed to it in the run's `request.txt`, one line each, fields apart by tabs; since 1.347.0 also `thing`, put down
  for its picture alone, with `stage`, how many of its stages stand), and the tools' own fields:
  `code` (globs of the files that draw it), `docs` (where an accepted picture goes in the repository) and `workshop` (a Workshop
  picture it may replace, offered on the Picks page). The game says what it took and what it passed over, and why, in
  `screens.json`. A screen passed over (nothing on the save to select, no such tab) is listed, never a finding; a save that did not
  load is.
- **`screens`** compares each picture with the accepted one: the share of pixels that differ by more than `threshold` (default 24 of
  255) in any colour, against `tolerance` (default 0.5%), so font smoothing and a blinking caret pass (the owner's card 5). **Where
  scikit-image is installed (1.207.0), its SSIM decides instead**, shown in the Alike column: a screen is the same while its likeness
  (SSIM on grey copies a quarter the size) is at least `likeness` (default 0.99). It forgives smoothing and brightness the pixel
  count calls 9% changed, and catches a panel gone that the pixel count passes at 0.35%; a one-pixel shift of a whole screen still
  counts as changed. The measurements are in `png.likeness`. A changed
  screen is **"changed, code changed"** when a file its `code` names changed since it was accepted (committed or not), and **"changed,
  code did not"** when none did: the one to look at. The kit reads PNG pictures itself (`png`), so nothing need be installed;
  with both Pillow and numpy installed (1.202.0) it uses them, by the same measure, about twenty times faster (0.19 s against
  3.9 s for a 2560×1440 picture).
- **`accept`** makes the last run's pictures the accepted ones, at the repository's commit, and clears their flags; **`flag`** notes
  that something is wrong with one, until it is accepted again. Both are the owner's (D'thorga Companion's Game runs page).
- **`publish --apply`** copies each accepted picture, flagged ones left alone, to its `docs` path when it differs, for the caller to
  commit through the gate (the owner's card 7: docs pictures are replaced by themselves), and offers it on the Picks page for its
  `workshop` path, never replacing a Workshop picture by itself.

```text
python -m phobos_modkit game-runs standard --root ../phobos-rimworld --apply                  # copy the newest save as the standard
python -m phobos_modkit game-runs take --root ../phobos-rimworld --kind screens --apply       # load it and take every screen
python -m phobos_modkit game-runs screens --root ../phobos-rimworld                           # each against the accepted one
python -m phobos_modkit game-runs accept --root ../phobos-rimworld --all                      # accept them all
python -m phobos_modkit game-runs publish --root ../phobos-rimworld --apply                   # into the docs, and onto Picks
```

In the cache: the run's pictures in `game-runs/<repository>/<kind>-all/pictures/`, the accepted ones and `accepted.json` (when, at
which commit, and any flags) in `game-runs/<repository>/accepted/<kind>/`.

## Round trips: places put away and brought back, on a copy of a save (1.274.0)

A kind with `"save": true` may list `trips`, each `{"key", "select", "times"}` (times 100 when left out, at most 1,000). The request
gains a line for each (`trip KEY select=... times=N`); the game puts every place `select` names away and brings it back that many
times, writing a print before and after each trip into `trips.jsonl`; the tools compare them with [place-trips](place-trips.md). A
trip that came back changed, a refused trip, a run whose first and last prints differ, a select that found nothing, and a missing or
unreadable `trips.jsonl` are findings, so they hold the mod's commits and uploads. The result keeps each place's tally under `trips`.
First for phobos-rimworld's rooms that close (step 5, RL8: "a hundred times, on a copy of the owner's save").

## Test pictures: the largest a game takes, and what each holds (1.362.0)

A kind may list `pictures`: `{"sizes": [4096, 8192, 16384], "forms": ["png", "packed", "raw"], "cells": 16, "settle": 8, "hold": 10}`.
The tools draw each size (Pillow) and keep it in each form, in a mod-shaped folder of its own in the kit's cache, never in a mod or a
repository, and take them away after the run. In RimWorld `png` is a plain PNG, `packed` a DDS alone, by todds with RimSort's preset, and
`raw` a PNG the engine is told to leave unpacked.

- The game holds one at a time, a building on a new colony's map, and writes what it came to in `pictures.jsonl` (the module's
  docstring gives the lines). It names each picture before trying it, so one that closes the game is still known.
- **Graphics memory is read from outside**, by Windows' own counter of each program (`GPU Process Memory`), twice a second. Nothing is
  attached to the game. A picture's cost is the middle reading while it was held, less that just before (Rose by) and just after (Fell by).
  The report states the measuring's own cost. Off Windows it says why there are no figures.
- **It measures the game and checks nothing of ours**: it holds no commit and no upload, and is due only until it has run to its end,
  or when the game's build changes.

```text
python -m phobos_modkit game-runs take --root ../phobos-rimworld --kind pictures --apply      # in the night queue
python -m phobos_modkit game-runs pictures --root ../phobos-rimworld                          # what the last run found
```

## For a new game

A game's adapter answers `log_folder`, `run_mods`, `prepare_run`, `run_arguments`, `run_logs` and `parse_log` (RimWorld's, in
`games/rimworld/mod_list.py`, is the first), and the game's own code answers the run argument and writes `run.json`. For screens,
the adapter also answers `saves` (the player's saves, newest first) and `place_run_save` (the standard save into a run's data
folder, and the name the game loads it by), and the game's code reads `request.txt` and writes `screens.json` and the pictures. For test pictures, the adapter answers `picture_forms` and `place_test_picture`.
