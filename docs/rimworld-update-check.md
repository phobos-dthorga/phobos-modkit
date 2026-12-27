# rimworld-update-check: the game or mods updated; what does it mean for ours?

**One run answers five questions after an update**, for an agent session and for D'thorga Companion's "Since you last played",
where an agent had answered them by hand with five tools.

## Read this first

- **It keeps the new builds itself** (1.300.0): before `temporary` or `updates` compare anything, the archive keeps each watched
  file that changed since the last snapshot, as `rimworld-archive snapshot` does, and the report says how many. When it can't (a
  mod still downloading, say), the report says in bold that an update may be missing. `--no-keep` leaves the archive as it is.
- **An update counts from when it was kept, not when Steam brought it**: a first check in weeks dates everything to that moment.
- **Two updates in one window are both counted** (1.300.0): the newest build is compared with the last one kept before the window.
  A full run took 1 min 46 s on the
  owner's game (366 mods), most of it decompiling new builds once; later runs reuse the decompiles.

## Examples

```text
python -m phobos_modkit rimworld-update-check --root REPO                     all five, for updates kept in the last 7 days
python -m phobos_modkit rimworld-update-check --root REPO --since 2026-11-19T10:00:00Z   updates kept since a moment
python -m phobos_modkit rimworld-update-check --root REPO --only names,xml    some of them
```

## Reports and options

<!-- generated: options rimworld-update-check -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

Effect: runs other programs. Runs ilspycmd on archived assemblies and the kit's assembly reader, reading them, never loading them. Keeps new builds in the assembly archive first, never writing to the game or Workshop.

| Option | What it does | Default |
| --- | --- | --- |
| `--root VALUE` | the repository holding our C#, our mods and config/update-check.json | `.` |
| `--only VALUE` | some of names, temporary, updates, xml, steam, by commas (default: all five) |  |
| `--since VALUE` | count updates the archive kept since this moment (ISO, UTC unless it says otherwise) |  |
| `--days N` | without `--since`: the last N days (default 7) | `7` |
| `--game VALUE` | the RimWorld folder (else RIMWORLD_PATH, the settings file, Steam's default) |  |
| `--workshop VALUE` | the Workshop content folder (else RIMWORLD_WORKSHOP_PATH, settings, beside the game) |  |
| `--config VALUE` | the folder holding ModsConfig.xml (else RIMWORLD_CONFIG_PATH, settings, default) |  |
| `--archive VALUE` | the assembly archive (else PHOBOS_ASSEMBLY_ARCHIVE, the settings file, the default) |  |
| `--no-keep` | compare only what the archive already holds, without keeping new builds first |  |
| `--decompiler VALUE` | ilspycmd (else PHOBOS_MODKIT_ILSPYCMD, ilspycmdPath in the settings file, the PATH) |  |
| `--cache VALUE` | the kit's cache folder |  |
| `--settings VALUE` | a JSON settings file |  |
| `--top N` | rows per table (default 25) | `25` |

- It also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- A path left out is looked for in the order [settings](settings.md) explains: an environment variable, the repository's own settings file, the central settings file, then the default.
- [Common options](common-options.md) explains `--root`, `--game`, `--workshop`, `--config`, `--settings`, `--cache`, `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

### What the repository says

`config/update-check.json` in the repository named by `--root` (project policy, so it lives there):

```json
{
  "ourPackageIds": ["Author.*"],
  "targets": {"sources": ["src/**/*.cs"], "assemblies": ["mods/*/1.7/Assemblies/*.dll"], "typeLookups": ["OptionalMods.TypeNamed"]},
  "temporaryPatches": "config/temporary-patches.json",
  "patchedDefsHow": "In the game, with Development mode on: Options, Mod Settings, D'thorga Framework, tick Write every Def ..."
}
```

`patchedDefsHow` (1.137.0) says, in the repository's own words, how to have the game write the patched-Defs file again: the
check shows it when the file is missing or was written before the window began, since the writer is the repository's own mod.

The temporary patches file lists, under `patches`, `{"row", "patch", "mod", "file", "members": ["Type.Member"]}`: `mod` and `file`
as the archive names them (`rimworld-archive list`), and a member may end in `.*` for a whole type. An added member counts as a
change (a fix can be a new constructor). **A row may add `"packageId"`** (1.337.0): it then decides which mod's file is meant, and
`mod` is only for people. A mod's name changes when its author renames it; a fork usually changes both.

## Outputs

### The five parts

| Part | The question | How | What it cannot say |
| --- | --- | --- | --- |
| `names` | Does every member our C# names by string still exist? | [rimworld-targets](rimworld-targets.md)' check, with the repository's own sources, fresh build and type lookups | Whether the code still behaves |
| `temporary` | Did an update touch the method a temporary patch's fault lives in? | The archive's newest build of the file against the last kept before the window (or a later one already read), for the members listed | Whether the fault is fixed: a change is a reason to read it |
| `updates` | How big was each update, and what new types did it bring? | Every file the archive kept a new build of in the window, compared whole | What the new types do |
| `xml` | Do our XML patches still find their Defs, and the node inside? | The [Def index](rimworld-defs.md), then the patched-Defs file for what an earlier patch adds | An xpath past the simple form, or a Def selected other than by defName |
| `steam` | Does the game's Steam library still have what uploading through the Steam client needs? | Its file's name table, never loaded: each accessor version it offers against the newest an upload has gone through with (`client.READ_WITH`), and every function the uploader binds, learned from the uploader itself ([steam/library_check.py](../python/phobos_modkit/steam/library_check.py), 1.275.0) | Whether an upload through a newer version works: the first upload confirms it |

### Reading the answers

- **Temporary patches**: `changed` or `removed` means **read whether the fault is fixed** before taking the patch out; `unchanged`
  means the patch stays; `no-update` and `one-build` mean there is nothing new to compare. **`not-found`** (1.337.0) means the
  row was never compared: the archive has no such file from the mod it names. The report's lead counts these rows, and each names
  the mods the archive has that file from (`archiveHas`), or the members in neither build compared (`missingMembers`: misspelt, or
  gone since an earlier update): **correct the row**. Members are looked for only when an update is compared. **Once the update is read**, add
  `"reviewed": {"build": "...", "on": "YYYY-MM-DD", "note": "what was found"}` to the row in the temporary patches file, its
  `build` copied from the row (the start of the newest build's SHA-256): the row reads `reviewed` until a newer build arrives,
  and is then compared again. **The owner can mark a row read without touching the repository** (1.137.0): D'thorga
  Companion's **I've read it**, or [`reviews mark --kind temporary-patch`](reviews.md), keeps the mark in the Companion's folder.
  The repository's own note is read first; `reviewedBy` says whose was used (`repository` or `owner`).
- **XML patches** are checked against the Defs as written, before any patch, as the game applies them. A Def a patch adds whole
  (an Add at `Defs`) counts as defined. A node not there as written is looked for in the patched-Defs file (every patch applied),
  when one exists: found there is `patched`, a pass; the file is only as fresh as the last time the game was asked to write it.
  Failing that, each earlier Add, Insert or AddModExtension on the same Def (a Conditional's `nomatch` Add included) is read: when
  its value makes the node, the row is `found` with `addedBy` naming that patch's file. A patch inside a Conditional's `match` whose
  question is that very node is `found` too when the Conditional has a `nomatch` (1.165.1): the game runs the `nomatch` instead, and
  its own row is checked. **`loads-late`** (1.276.0) is a patch that needs a node only a patch loading after it adds, named by
  `addedLate` and `addedLateBy`: in the game it runs too soon and finds nothing, though the patched-Defs file shows the node,
  added late, so this is looked for before that file is read. Earlier and later follow the order the installed game reads files
  in, which RimWorld 1.7.5041 changed ([rimworld-defs](rimworld-defs.md), the game's rules); an update that changes it is how a
  patch that worked comes to load late. `node-missing` names how many earlier
  patches name the Def. Conditional, Test and FindMod xpaths are questions, so they are not
  checked; nor are patches inside a FindMod or MayRequire whose mod is not active. **A patched-Defs file written before the
  window began** (`patchedDefsStale`) may miss what changed since: the lead says so, with `patchedDefsHow` when the repository
  gives it.
- **The kit that ran the check** (1.137.0): `kit` {runs, repositoryPins, older}. When the kit running is older than the one the
  repository pins (as D'thorga Companion's own copy was on 27 Nov 2026), the report says so first: it may lack fixes the
  repository already has.

### JSON

`--json` prints the kit's envelope; `data` holds `since`, `parts`, `kit` {runs, repositoryPins, older}, `archive` {watched, kept
[{mod, file, first}]} or {error} when new builds were to be kept first, and per part: `names`
{found, failing, notChecked, atRunTime, assemblies}, `temporary` [rows with status, detail, build and, when reviewed,
reviewedBy, or, when not-found, archiveHas [{mod, packageId}]; missingMembers when
a member is in neither build], `updates` [rows with added, removed, signatures, bodies, newTypes, newTypeCount, keptAt], `xml` {checked, skipped,
rows, patchedDefs, patchedDefsStale, patchedDefsHow}.

## Effects

It writes to the assembly archive (new builds, unless `--no-keep`) and the kit's cache, never to the game, the Workshop folder or
the repository. Assemblies are read as metadata or decompiled, never loaded or run.

## Failures and exit codes

**Exit code** is 0 whatever is found, so a program can read the answers; 1 only when the check could not run.
