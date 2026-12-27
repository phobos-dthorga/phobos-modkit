# Safe copies: what cannot be made again, kept apart by kind

Copies what cannot be made again, at the owner's request ("Should we add backup functionality for our training sets, models,
etc.?"); the design and the owner's answers are in phobos-rimworld's `docs/development/art-backups-handoff.md`.

## Read this first

- **Called *safe copies*, never *backups***, so it is not mixed up with the install backups of `installs` (the owner's choice).
- **In use**: phobos-rimworld's training sets and style models; this repository's own list (`config/safe-copies.json`: Claude
  Code's notes about the owner, shown under D'thorga Companion's Tools game); and the lists it keeps for each game's saves and
  settings (`config/safe-copies/`: RimWorld, Ostranauts, Kenshi, Project Zomboid). D'thorga Companion's Home shows each list.
- **Copy what cannot be made again, not what is big.** A repository lists its sets in `config/safe-copies.json`. Caches are left
  out by pattern, and base models stay with the tool that downloads and hash-checks them.
- **A game's own files have a list of their own** (1.71.0): its saves and settings belong to the game, not to one of its mod
  repositories, so any repository may keep that game's list as `config/safe-copies/<game>.json` (this kit keeps the owner's:
  RimWorld, Ostranauts, Kenshi and Project Zomboid). **A new game needs that one file**, and a row in `game_folders.py` for
  where it keeps them. Commands read it with `--game GAME`; D'thorga Companion and the daily run find every such list
  through the repositories on the owner's games list.
- **Other authors' mods are kept too** (1.267.0, the owner's choices of 15 Dec 2026, after a power cut left Steam deleting every
  RimWorld Workshop mod): each game's list has a `workshop-mods` set, one unit per Workshop item, from the game's Workshop folder
  (found by its Steam app ID, in the Steam library that holds the game: `game_folders.steam_workshop`), and, where the game's
  own mods folder is known, a `local-mods` set that leaves our own (`Phobos*`, `Dthorga*`) to git. **Three earlier copies of
  each changed file**, so a broken update, or a mod taken off the Workshop, can be stepped back from. They are `game-derived`:
  K: only, never a repository. A Workshop folder that is missing, as Steam leaves it mid-download, is a note, and every copy
  stays. **One mod back**: `safe-copies restore --root KIT --game rimworld --set workshop-mods --unit 3014915404 --to FOLDER`.
- **Every mod back into the Workshop folder** (1.269.0; the owner's answer of 16 Dec 2026, "Yes: restore straight into the Workshop
  folder, on my press and yes"): `safe-copies restore-workshop --game rimworld` says what it would copy; with `--apply`, and Steam
  closed, it copies the game's whole `workshop-mods` set into its Workshop folder, making the folder if Steam deleted it. A file
  there that differs from the copy (a newer download, say) is left as it is and counted; nothing is deleted. It is refused while
  Steam runs, and when the copies hold none of the game's mods. Steam's own record (`appworkshop_<app id>.acf`) is not copied, so
  Steam may still download again or remove mods it has no record of. D'thorga Companion's Home offers it as a button after a cut.
- **A save that is a folder is copied, kept and let go whole** (1.71.0): `units` with `newest` takes the newest few folders,
  each dated by its newest file; `unitExclude` leaves autosave folders out by name; `status` offers a save that left the
  rotation as one copy, and `let-go` removes all of it.
- **Two rules for three kinds.** `own` may go anywhere the owner chose. **`game-derived` and `personal` go only to a folder
  marked private and local, never to a repository, and never to a folder that looks synced or shared**, even one marked private
  before a sync tool arrived. `personal` (1.67.0) is the owner's own but private: notes about them, a game's settings.
- **The walk skips folders the list could never take a file from** (1.67.0), so a list that takes `projects/*/memory/**` from
  Claude Code's folder never reads its gigabytes of transcripts, logs and caches.
- **A training is ours only when proven.** A `proven` set's unit is ours only when every picture in it is listed by hash in its
  manifest, and its marker file is there. One picture that is not listed makes the whole unit game-derived. A model follows the
  training it was made from (`unitOf`); a model no training explains is game-derived.
- **Nothing at a source is ever deleted, and no copy in use.** A changed file's earlier copy moves to
  `_safe-copies/earlier/<time>/`; git keeps the repository's. A file gone from its source keeps its copy, marked gone.
- **The one thing that goes** (1.68.0, the owner's word of 22 Nov 2026): **a set that names `keepEarlier` keeps that many earlier
  copies of each file** in the plain folder, and lets the oldest beyond them go, each named in the run's record. Without
  `keepEarlier`, every earlier copy stays.
- **Earlier copies of saves are packed, never the newest** (1.336.0; the owner's card of 23 Dec 2026). A set says so with
  `packEarlier`. **Nothing is packed until you run `safe-copies pack --apply` once**; after that the daily run keeps up. See
  [Packing: the rules](#packing-the-rules).
- **`newest` takes only the newest few files** a set matches, by when each was last written (a save rotation: the owner keeps
  the two newest saves up to date). A file that falls out of them keeps its copies, and is never called gone.
- **Copies of files the list no longer takes are kept until asked** (1.69.0). `status` lists them with their sizes: a file
  gone from its source, or a save that left the newest pair. `let-go` removes one, named, or `--all` of them, with their earlier
  copies and their records, and only with `--apply`. It refuses any copy the list still takes.
- **A list speaks only for its own sets** (1.71.0). Every copy records which list made it (`from`). A run marks gone, and `status`
  offers to let go, only copies of the sets its own list names, so two lists of one game (two repositories of one game, or a
  game's saves kept apart from its repository's art) never take each other's copies away. **Two lists naming the same set of one
  game are refused** until one is renamed, since they would overwrite each other's copies.
- **A push that failed stays counted** (1.69.0): `status` says how many commits the repository's copy holds that its remote has
  not had yet (`data.destinations[].unsent`), until a run sends them.
- **Restore never writes over a different file unasked**: `--overwrite` replaces files older than the copy, and
  `--overwrite-newer` newer ones too. It never writes inside the copies themselves.
- **No graphics card, no game**: disk and git only, so it can run at any time, even mid-game.
- **A failed push is reported, never lost.** The copy is committed; the next run pushes whatever the remote does not have yet.

## Examples

```text
python -m phobos_modkit safe-copies plan --root REPO           what a run would copy, where each kind may go, what is refused
python -m phobos_modkit safe-copies run --root REPO            copy what changed; commit and push the repository's copy
python -m phobos_modkit safe-copies run --root REPO --set trainings --no-push
python -m phobos_modkit safe-copies status --root REPO         each set: copied, changed since, never copied
python -m phobos_modkit safe-copies run --root KIT --game kenshi    a game's own list: its saves and settings
python -m phobos_modkit safe-copies verify                     hash every copy again against its record
python -m phobos_modkit safe-copies restore --root REPO --set trainings --unit house-v1 --to D:\restored\house-v1
python -m phobos_modkit safe-copies let-go --root REPO --file rimworld/saves/PG15.rws           what would go (a preview)
python -m phobos_modkit safe-copies let-go --root REPO --all --apply                              remove every copy no longer taken
python -m phobos_modkit safe-copies pack                       what packing earlier copies would free, of every list (a preview)
python -m phobos_modkit safe-copies pack --apply               pack them, and let the daily run keep up from now on
python -m phobos_modkit safe-copies small                      what large files take on the disk, and what could be kept small
python -m phobos_modkit safe-copies restore --root KIT --game rimworld --set saves --earlier 20261222-040003 --to D:\restored
python -m phobos_modkit safe-copies mark --to K:\phobos-modkit\safe-copies\local --private-local
python -m phobos_modkit safe-copies mark --to K:\phobos-modkit\safe-copies\dthorga-safe-copies --repository
```

### Every day, everything

```text
python -m phobos_modkit safe-copies run-all --settle --verify      every list on the games list, then every copy checked
python -m phobos_modkit safe-copies schedule                        whether the daily run is set, when, and how the last went
python -m phobos_modkit safe-copies schedule --at 04:00             set or move it
python -m phobos_modkit safe-copies schedule --at 04:00 --times 4   four runs a day: 04:00, 10:00, 16:00, 22:00
python -m phobos_modkit safe-copies schedule --off                  remove it (the copies stay)
```

- **`run-all` reads the owner's games list** (`companionGamesPath`, `PHOBOS_COMPANION_GAMES`, else D'thorga Companion's own
  folder; `--games` names one) and runs, for every repository on it, its own list and every game's list it keeps. **A new game
  or repository joins by being on the list.** A refused list, or a repository not on this PC, is a row with its reason; the rest
  still run. What it did is kept for the Companion in its folder, `safe-copies/last-run-all.json`.
- **`--settle` leaves files written in the last two minutes for the next run**, and a save that is a folder waits whole: the
  daily run may start while a game is saving. A set that left a file waiting says nothing is gone that run.
- **`schedule --at` sets one Windows scheduled task of the owner's own**, "D'thorga Safe Copies": no administrator and no
  password; daily at that time, **caught up at the next sign-in when the PC was off**, never two at once, stopped after three
  hours, at low priority and with no window (`pythonw.exe`). It runs `run-all --settle --verify` with the copy of the kit and
  the Python that set it, so set it from D'thorga Companion, whose kit moves with its updates. Windows only; elsewhere, run
  `run-all` from cron.
- **Several runs a day, if you want** (1.270.0; the owner, 16 Dec 2026: "there needs to be a sub-setting for it to run multiple
  times a day, for if the user desires"): `--times N` (1, 2, 3, 4, 6, 8 or 12; agent defaults, each a whole number of hours apart)
  repeats the run every 24/N hours from `--at`, through the task's own repetition. Each run copies what changed; the check of every
  copy runs once a day only (`run-all --verify-daily`: when the last check is 20 hours old or more), as hashing every copy takes long
  once the Workshop sets are kept. `schedule` says `times` in its JSON, and `next` is the next of the day's runs.
- **No graphics card**: it reads and writes disks and pushes to GitHub, so it may run mid-game, as the owner's runs do.

## Packing: the rules

A save is copied whole each time it changes, so its earlier copies fill a disk: 27.8 GB for RimWorld on 23 Dec 2026, of which zstd
keeps about a twenty-fifth.

- **What is packed**: earlier copies of the sets that say `packEarlier` (every game's saves, in the kit's lists), each alone, so
  one bad file never spoils another; and the runs' own records past the newest 100.
- **What stays plain**: the newest copy of every file, which `restore`, `restore-workshop` and the look after a power cut read in
  place; `state.json`, which every run reads and writes; other authors' mods, mostly pictures and assemblies that hardly shrink.
- **A plain copy goes only when its packed twin is on the disk and reads back the same.** Each one's size, time and SHA-256 go in
  `_safe-copies/earlier.json`, and `verify` holds it to them.
- **When**: in the daily run, after the copying, for 20 minutes at most; one file at a time, at low priority; never while a game
  the kit knows runs, and never on battery. A run that stops early leaves the rest to the next.
- **Then old performance recordings** (1.336.0), by the same rules on when ([rimworld-perf.md](rimworld-perf.md)).
- **To open one by hand**: `restore --earlier TIME`, or any program that opens `.zst`; a note in the folder says how.
- **To put one mod settings file of RimWorld back**: `rimworld-settings put-back` ([rimworld-settings](rimworld-settings.md)).
- **No new codec.** Files kept for good are packed by `packed.py` alone: zstd, a window of at most 2^27 bytes so the plain `zstd`
  program opens them, one file in place or its store of files kept once.

## Kept small in place

`safe-copies small` has the disk itself keep large files small, and every program reads them as before (1.341.0; the owner's cards of
23 and 27 Dec 2026). It is weaker than packing, for files that must stay readable where they are.

- **What**: files of 1 MB and more among the tools' indexes, game runs, and the newest copies of sets that say `packEarlier`. The
  places and file systems are rows of `python/phobos_modkit/small-files.json`.
- **Nothing happens until you run it once with `--apply`.** Then the daily run keeps up, for 10 minutes at most, by packing's rules on
  when. `--off` stops it.
- **Never** a Workshop folder, one that looks synced, or a file open for writing. One that shrinks by less than a quarter stays plain.
- **Windows needs an NTFS disk.** On btrfs and bcachefs the folder is marked, and new files are kept small. Elsewhere it says why not.
  The Linux ways come from their documentation and have run on no Linux disk yet.

Two earlier choices were reversed by the owner on 23 Dec 2026 (phobos-rimworld's `docs/development/companion-seven-things.md`):

| Before | Now | Why |
| --- | --- | --- |
| 28 Nov 2026: saves' safe copies left plain | Earlier copies packed, the newest plain | 11 GB then, 36.5 GB now |
| 23 Nov 2026: one zip per install backup ([installs.md](installs.md)) | Each file kept once, in the same store (1.336.0) | Most of each zip repeats the one before |

## Reports and options

<!-- generated: options safe-copies -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `plan` | What a run would copy, where each kind may go, and what is refused. | reads only |
| `run` | Copies what changed, then commits and pushes the repository's copy. Copies what changed to the chosen destinations, then commits and pushes the repository's copy; lets go only earlier copies beyond a set's keepEarlier. | writes |
| `status` | Each set's copies, what changed since, and anything never copied. | reads only |
| `verify` | Hashes every copy again against its record. | reads only |
| `restore` | Copies a set back out into a folder you name. Copies a set into a folder the owner names; never over a different file unasked. | writes |
| `restore-workshop` | Copies a game's Workshop mods back into its Workshop folder, only with Steam closed and `--apply`; never over a different file. Copies a game's Workshop mods from the safe copies into its Workshop folder, only with Steam closed; never over a different file, never deletes. | writes, with `--apply` |
| `mark` | Marks a folder as a destination, on the owner's word. Writes .safe-copies.json in the folder named, on the owner's word. | writes |
| `let-go` | Removes copies the list no longer takes, on request; a preview without `--apply`. Removes copies the list no longer takes, each named, from the plain folder; never a source and never a copy in use. | writes, with `--apply` |
| `pack` | Packs the earlier copies of sets that say so, such as saves; a preview without `--apply`. Packs earlier copies of the sets that say so, each checked before its plain file goes; never the newest copy, and never while a game runs. | writes, with `--apply` |
| `small` | Keeps the tools' large indexes and the newest save copies in less room, by the disk's own compression, read as before; a preview without `--apply`. Has the file system keep them small in place, every program reading them as before; never a game's or a Workshop folder, a synced one, or a file open for writing. | writes, with `--apply` or `--off` |
| `run-all` | Runs every list of every repository on the games list (the daily run). Runs every list of every repository on the games list, as run does, then checks every copy with `--verify`. | writes |
| `schedule` | The daily run: how it stands, or set it with `--at`, or remove it with `--off`. Sets, moves or removes the daily run, a Windows scheduled task of the owner's own; without `--at` or `--off` it only says how it stands. | writes, with `--at` or `--off` |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | `plan`, `run`, `status`, `verify`, `restore`, `let-go` | the repository whose config/safe-copies.json to read | `.` |
| `--game VALUE` | `plan`, `run`, `status`, `let-go` | read the list the repository keeps for this game's saves and settings, config/safe-copies/GAME.json, instead of its own |  |
| `--set VALUE` | `plan`, `run` | only this set (repeatable) |  |
| `--no-push` | `run`, `run-all` | commit the repository's copy but do not push it |  |
| `--set VALUE` | `restore` | the set to restore. Required. |  |
| `--unit VALUE` | `restore` | one unit of the set (a training) |  |
| `--game VALUE` | `restore` | the game the set belongs to (default: the repository's) |  |
| `--to VALUE` | `restore` | the folder to copy into (a new or empty one is safest). Required. |  |
| `--from VALUE` | `restore` | which copy to restore from. One of `local`, `repository`. | `local` |
| `--earlier TIME` | `restore` | the copy set aside at this time instead of the newest, named as in the earlier folder (a time that is not there lists those that are) |  |
| `--overwrite` | `restore` | replace files there that are older than the copy |  |
| `--overwrite-newer` | `restore` | with `--overwrite`, replace newer files too |  |
| `--games VALUE` | `restore-workshop`, `pack`, `small`, `run-all`, `schedule` | the games list (default: as D'thorga Companion finds it) |  |
| `--game VALUE` | `restore-workshop` | the game whose Workshop mods to copy back, such as rimworld. Required. |  |
| `--apply` | `restore-workshop` | copy them; without it, only say what would be copied |  |
| `--to VALUE` | `mark` | the folder to mark. Required. |  |
| `--local` | `mark` | a plain folder for our own files only |  |
| `--private-local` | `mark` | a plain folder on a local, unsynced disk: game-derived too |  |
| `--repository` | `mark` | a clone of a private git repository: our own files only |  |
| `--file VALUE` | `let-go` | a copy as status lists it, such as rimworld/saves/PG15.rws (repeatable) |  |
| `--all` | `let-go` | every copy status lists as no longer taken |  |
| `--apply` | `let-go` | remove them; without it, only say what would go |  |
| `--root VALUE` | `pack` | only the lists of this repository (default: every repository on the games list) |  |
| `--game VALUE` | `pack` | only this game's lists |  |
| `--apply` | `pack` | pack them, and let the daily run keep up from now on; without it, only say what it would do |  |
| `--apply` | `small` | keep them small, and let the daily run keep up from now on; without it, only say what it would do |  |
| `--off` | `small` | the daily run leaves them alone again; files already small stay so until they are written again |  |
| `--settle` | `run-all` | leave files written in the last two minutes for next time |  |
| `--verify` | `run-all` | then hash every copy again against its record |  |
| `--verify-daily` | `run-all` | hash every copy again only when the last check is 20 hours old or more |  |
| `--at VALUE` | `schedule` | set or move the daily run to this time of day, HH:MM |  |
| `--off` | `schedule` | remove the daily run; the copies stay |  |
| `--times N` | `schedule` | with `--at`, runs a day, evenly from that time. One of `1`, `12`, `2`, `3`, `4`, `6`, `8`. | `1` |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--game`, `--json` and `--no-redact`, which many commands share.
- Only one of `--local`, `--private-local`, `--repository` at a time (`mark`).
- Only one of `--apply`, `--off` at a time (`small`).
- Only one of `--at`, `--off` at a time (`schedule`).
<!-- end generated -->

## Inputs

### Destinations

| Setting | Environment | What it is |
| --- | --- | --- |
| `safeCopiesPath` | `PHOBOS_SAFE_COPIES` | A plain folder. Marked `--local` it takes our own files; marked `--private-local` (refused when the folder looks synced) it takes game-derived files too |
| `safeCopiesRepositoryPath` | `PHOBOS_SAFE_COPIES_REPOSITORY` | The top folder of a clone of a private git repository, marked `--repository`. Our own files only, and no file over 95 MB (GitHub's limit is 100 MB) |
| `claudeHomePath` | `CLAUDE_CONFIG_DIR` | Not a destination: Claude Code's own folder, which this repository's list reads for the notes about the owner. Defaults to `~/.claude` (1.67.0) |
| `rimsortPath`, `rimworldHugsLibPath`, `ostranautsDataPath`, `kenshiDataPath`, `zomboidDataPath` | `PHOBOS_RIMSORT`, `RIMWORLD_HUGSLIB_PATH`, `PHOBOS_OSTRANAUTS_DATA`, `PHOBOS_KENSHI_DATA`, `PHOBOS_ZOMBOID_DATA` | Not destinations: where each game (and RimSort) keeps the player's own files, read by the games' lists (1.71.0). Each defaults to where it is on Windows, so nothing needs setting |

Set them on the Companion's Settings page or with `settings set`. A destination not chosen, not reachable or not marked is skipped,
and `status` says why. **Looks synced** means one of `.SynologyWorkingDirectory`, `.git`, `.dropbox`, `.sync` or `.stfolder` is in
the folder or above it, or a folder on the way is named like a sync service's (SynologyDrive, OneDrive, Dropbox, Google Drive,
iCloud Drive, Nextcloud, ownCloud).

### The list: `config/safe-copies.json`

```json
{"schemaVersion": 1, "game": "rimworld",
 "sets": [
  {"name": "lora-trainings", "root": "loraWorkPath", "units": true, "kind": "proven",
   "proof": {"marker": "dataset/own-art.json", "manifest": "manifest.json", "hashKey": "sha256",
             "files": ["**/*.png", "**/*.jpg", "**/*.jpeg", "**/*.webp"]},
   "exclude": ["**/_t_e_cache", "**/_latent_cache", "**/.aitk_size.json"],
   "localOnly": ["output/**/*_0*.safetensors", "**/optimizer.pt"]},
  {"name": "style-models", "root": "comfyUiPath", "folder": "ComfyUI/models/loras",
   "include": ["phobos-private-*.safetensors"],
   "kind": {"unitOf": "lora-trainings", "pattern": "phobos-private-{unit}.safetensors"}},
  {"name": "art-notes", "root": "@repository", "folder": ".local/art", "include": ["*.json", "*.md"], "kind": "own"}],
 "provenance": [{"name": "ai-toolkit", "root": "aiToolkitPath"}, {"name": "base models", "file": "scripts/art/models.json"}]}
```

| Field | What it says |
| --- | --- |
| `game` | The first folder of every copy |
| `name` | The set's folder in every copy: letters, digits, dots and dashes |
| `root`, `env`, `folder` | Where the set is: a settings key (read in the usual order: argument, environment, the repository's settings file, the central file, then the default the kit knows for it, such as `claudeHomePath`'s `~/.claude` or RimWorld's Config folder), or `@repository`; then a folder under it. A root not set, with no default, is a note, not a failure |
| `include`, `exclude` | Globs on the path under the set (or under each unit): `*` and `?` stay in one folder, `**` crosses folders. An excluded folder is not even walked |
| `units` | Each folder directly under the set's folder is a unit of its own: a training, proven on its own; or a save that is a folder |
| `unitExclude` | 1.71.0, with `units`: units left out by name (globs, any case), such as `autosave*` |
| `newest` | 1.68.0: only the newest this many files the set matches, by when each was last written; with `units` (1.71.0), the newest this many units, each dated by its newest file. Its copies of what falls out stay, and it never marks a file gone |
| `keepEarlier` | 1.68.0: how many earlier copies of each file the plain folder keeps; the oldest beyond them are let go, each named in the run's record. Without it, every earlier copy stays |
| `packEarlier` | 1.336.0: `true` packs the set's earlier copies; the newest stays plain |
| `kind` | `own`, `game-derived`, `personal`, `proven`, or `{"unitOf": SET, "pattern": "...{unit}..."}` |
| `proof` | For `proven`: the marker file, the manifest (a list of entries, or `{"files": [...]}`), the field holding each hash, and the globs it covers |
| `localOnly` | Files kept in the plain folder only, never the repository: checkpoints and resume files |
| `provenance` | What rebuilds the copies, recorded with every run: a folder's git commit (`root`) or a file's hash (`file`). This repository's own commit is always recorded |

## Outputs

`run` prints `report: <path>` to its run record, which phobos-rimworld's night summary picks up. With `--json`
([common options](common-options.md)), `status` has `data.sets` (each with `kind`, `why` and, for each destination, `state`:
copied, changed since, never copied, refused or not ready; the plain folder's also has `bytes` and `disk`, the room taken) and `data.destinations`; `plan` has `data.units` and, for each
destination, what it would copy and refuse.

### What a destination holds

Each destination holds copies at `<game>/<set>/[<unit>/]<path>`, and its own record in `_safe-copies/`: `state.json` (every file's
size, source time, SHA-256, kind, set, unit and when it was copied), `runs/<time>-<game>.json` (each run: what it copied, left,
refused and why, what failed, what is gone, what rebuilds it, and git's answer), `earlier/`, and `earlier.json` for the packed ones. In the repository a run's record
is kept only when the run changed something, so a quiet night makes no commit.

## Failures and exit codes

0 done; 1 problems (a failed copy or push, a damaged copy, a warning); 2 usage; 3 refused, with the reason in `data.refusal`.

## Limits

- **A proof is only as good as its manifest.** It shows every picture is one we listed; the listing itself is the art tools'
  (`lora_experiment.py picks` writes it from the owner's picks on `art-masters`).
- **It reads files as they stand.** A file changing while it is copied is refused and tried again next run.
- **One copy per destination, plus earlier versions.** Without `keepEarlier` nothing is let go, so K: grows with every changed
  file, and the cleanup tool does not list earlier copies yet.
- **It cannot take a file back out of the repository.** A training found unproven after its files were pushed is warned about
  in every run until the owner looks; removing it from git history is the owner's call.
