# RimWorld mod settings

It captures the mod settings a player plays with, to help work out what causes an error: it reads the game's Config folder and says
which mod each settings file belongs to, whether that mod is active, and what the file holds.

## Read this first

- **A file lists only what the player changed.** RimWorld writes a value only when it differs from the default the
  mod's code names, and a key missing on load takes that default (Verse.Scribe_Values.Look, read in the 1.7 game code).
  "Every value is at its default" is a real answer, not a failure to read. A list (Scribe_Collections) is written even
  when empty, so it shows as "(empty)".
- **Defaults come from the mod's own source, not from here.** Pass a defaults file (`--defaults`) to see each value
  beside its default, the keys left at default, keys the mod no longer reads, and defaults that disagree between the
  field's starting value and the one a missing key loads as. phobos-rimworld writes its own from its C# source. The kit
  also reads a mod's keys, defaults and window labels from source, for [doc-tables](doc-tables.md)' `mod-settings` tables
  (`games/rimworld/mod_settings.py`).
- **Files outlive their mods.** The game never deletes a settings file: a mod removed, merged or renamed leaves one.
  They do no harm; the summary lists them so they are not mistaken for live settings.
- **HugsLib's one file is read too** (1.336.0): `ModSettings.xml` in the HugsLib folder beside Config holds the settings of every mod
  built on it. It names each by a name the mod chose, so a mod is matched by its name or package ID, and only when one mod fits.
- **Files of any other shape are named, not read**: a few mods write their own, such as `PrisonLabor_Prefs.xml`.
- **A value that looks like a key or a password is hidden** (1.336.0) everywhere but in a snapshot, until `--reveal` asks for it. It is
  judged by its name and its shape (`setting_secrets.py`), so it can miss one. AI programs are offered it only
  when you say so, by a stricter rule ([mcp](mcp.md)).

## Examples

```text
cd python
python -m phobos_modkit rimworld-settings                          counts, the mods with most values, files left behind
python -m phobos_modkit rimworld-settings --mod "dubwise.*"        the values of matching mods (name, package ID or folder)
python -m phobos_modkit rimworld-settings --mod X --defaults F     each value beside its default
python -m phobos_modkit rimworld-settings --list                   every mod with settings and every file left, uncut
python -m phobos_modkit rimworld-settings one 2023507013           one mod's values, by folder, Workshop number or package ID
python -m phobos_modkit rimworld-settings history --mod X          what changed, and when
python -m phobos_modkit rimworld-settings between 2026-12-01       what differs between that day and now, mod by mod
python -m phobos_modkit rimworld-settings put-back FILE --from T   what putting one file back would change (nothing is written)
python -m phobos_modkit rimworld-settings snapshot before.json     every value now, as JSON
python -m phobos_modkit rimworld-settings compare before.json      what changed since then (or between two snapshots)
```

## What changed, and when

`history` and `between` rebuild each file's past from the [safe copies](safe-copies.md) (sets `game-settings` and `hugslib`), so they need
those to have run.

- **A time is when a run found the file changed** and set the older copy aside, not when you pressed OK in the game.
- **A change made and undone between two runs is never seen.**
- `between` says which files no copy reaches back far enough for, and never guesses.

## Putting one file back

`put-back FILE --from TIME` takes a time `history` gives (or `newest`, the newest copy, when the file changed since the last run). Without
`--apply` it lists what would change.

- **`--apply` is the owner's alone**, on their press; never an agent, a test or CI on a real folder.
- **Refused while RimWorld runs**: the game writes its settings again as it closes.
- **The file it replaces is kept** as an earlier copy like any other, so putting back can itself be undone.
- `--expect` takes the preview's `current`, and refuses when the file has changed since.
- HugsLib's file goes back whole, with every mod in it.

## Reports and options

<!-- generated: options rimworld-settings -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `summary` | Mods with settings, values of chosen mods, files left behind. | reads only |
| `one` | One mod's saved values. | reads only |
| `history` | What changed in the mods' settings and when, newest first, from the safe copies. | reads only |
| `between` | What differs in the mods' settings between two dates, from the safe copies. | reads only |
| `put-back` | Put one settings file back as it was before a time history gives. Puts one file back from the safe copies and keeps the one it replaces; never an agent. | only on the owner's own press, with `--apply` |
| `snapshot` | Write every value now to a JSON file. Writes the snapshot file you name. | writes |
| `compare` | What changed since a snapshot, or between two. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--config VALUE` | all | the Config folder (else RIMWORLD_CONFIG_PATH, the settings file, the default) |  |
| `--hugslib VALUE` | all | HugsLib's folder (else RIMWORLD_HUGSLIB_PATH, the settings file, beside Config) |  |
| `--game VALUE` | all | the RimWorld folder, to name the mods (else RIMWORLD_PATH, settings, Steam's default) |  |
| `--workshop VALUE` | all | the Workshop content folder (else RIMWORLD_WORKSHOP_PATH, settings, beside the game) |  |
| `--settings VALUE` | all | a JSON settings file with rimworldConfigPath, rimworldPath, workshopPath |  |
| `--mod PATTERN` | all | only mods whose name, package ID or folder matches; repeatable |  |
| `--all` | all | show the values of every mod with a settings file |  |
| `--list` | all | list every mod with settings and every file left behind, uncut |  |
| `--reveal` | all | show values that look like a key or a password, hidden otherwise |  |
| `--for-ai` | all | as an AI program is shown them: only true or false, numbers and short plain words, whatever `--reveal` says |  |
| `--top N` | all | rows per table (default 15) | `15` |
| `--defaults VALUE` | all | a defaults file (schemaVersion 1) naming each settings class's keys and defaults |  |
| `--defaults-of REPOSITORY` | all | a repository whose mods' defaults and labels its own command gives (config/installs.json, settingsDefaults); repeatable |  |
| `WHICH` | `one` | its folder, Workshop number, package ID or settings file name |  |
| `--since DATE` | `history` | only changes from this day on (YYYY-MM-DD) |  |
| `FIRST` | `between` | the earlier day (YYYY-MM-DD, its end) or a time as history gives it (YYYYMMDD-HHMMSS) |  |
| `SECOND` | `between` | (optional) the later one (default: now) |  |
| `FILE` | `put-back` | the settings file's name, as history gives it |  |
| `--from TIME` | `put-back` | the time its copy was set aside (YYYYMMDD-HHMMSS), or newest for the newest copy, as history gives it. Required. |  |
| `--expect SHA256` | `put-back` | what the preview gave as `current`: refused when the file has changed since |  |
| `--apply` | `put-back` | put it back; without it, only what would change is said |  |
| `FILE` | `snapshot` | the JSON file to write |  |
| `BEFORE` | `compare` | a snapshot file to compare from |  |
| `AFTER` | `compare` | (optional) a later snapshot file (default: the settings now) |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- A path left out is looked for in the order [settings](settings.md) explains: an environment variable, the repository's own settings file, the central settings file, then the default.
- [Common options](common-options.md) explains `--game`, `--workshop`, `--config`, `--settings`, `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

Paths resolve as the other RimWorld tools do: `--config`, then `RIMWORLD_CONFIG_PATH`, then `rimworldConfigPath` in a
`--settings` file, then the platform default; the game and Workshop folders (to name the mods) likewise. Without the
game folder the files are still read, but none can be matched to a mod.

### How a file is matched to a mod

The game names a file `Mod_<folder>_<class>.xml` (Verse.LoadedModManager): `<folder>` is the folder the mod loaded from
(a Workshop item's number, or a local folder's name) and `<class>` its Mod class. Class names may hold underscores, so
the tool splits at the longest installed folder name the file starts with, and only falls back to the last underscore
for a folder no installed mod has. One mod may own several files, one per Mod class (Vanilla Expanded Framework has
three). Active means listed in ModsConfig.xml and resolved as the game resolves it (`loading.resolve_active`).

### The defaults file

```json
{"schemaVersion": 1, "classes": {
  "Phobos.Example.ExampleSettings": {
    "PhobosEx_Mode": {"default": "Operator", "initial": "Operator", "field": "displayMode"}
  }
}}
```

Keyed by the settings class the file names (`<ModSettings Class="...">`); each saved key has `default` (what a missing
key loads as: the third argument of `Scribe_Values.Look`, or the type's default) and optionally `initial` (the field's
starting value, which a player with no settings file gets) and `label`, what the settings window calls it. Booleans compare
without case, numbers as numbers.

**`--defaults-of REPOSITORY`** asks a repository's own command for this instead (`settingsDefaults` in its `config/installs.json`,
[installs.md](installs.md)). One that cannot say is named, and the values are shown all the same.

## Effects

It reads only, but for `snapshot`, which writes the file you name, and `put-back --apply`.

## Limits

- Values are shown as written. An enum is its name; a list of plain items is one value, "[3] a; b; c", cut after eight.
- A settings file left by a mod uploaded again under a new number names that mod as its likely owner, when one installed mod keeps
  settings of the same class.
- The saved date is the file's modification time, in UTC.
- A settings file whose name the game sanitised (a folder name with characters Windows refuses) may not match its mod.
