# Installs: what updating or going back would change, and the moves themselves

D'thorga Companion's Mods page is its first consumer; deploy.py in phobos-rimworld still does the copying of an install.

## Read this first

- **What you would gain or lose is read from changelogs, not from the code.** Every installed copy and backup carries the
  `CHANGELOG.md` it was installed with. An entry one copy has and the other lacks is a gain or a loss. A changelog says what
  changed, never that it works in game.
- **restore and install refuse while the game runs.** backup only reads the install, so it works while the game runs.
- **Nothing is lost, but repeats go.** restore keeps the backup it put back, and the install it replaced becomes a new backup.
  **Then the mod's repeated backups are removed** (1.64.0, the owner's call of 20 Nov 2026), as `dedupe` does: a backup the
  same as the one before it, keeping the oldest of each run, so its contents are always still there. An install command does
  the same through `installs.tidy` (phobos-rimworld's deploy.py does). Other backups grow; the cleanup tool lists old ones, and
  deletes them only when the owner runs it with `--apply`.
- **A repository opts in** with `config/installs.json`. Without it, every report refuses.

## Examples

```text
python -m phobos_modkit installs status --root REPO              every mod
python -m phobos_modkit installs status --root REPO --mod NAME   one mod
python -m phobos_modkit installs backup --root REPO --mod NAME
python -m phobos_modkit installs restore --root REPO --mod NAME --backup NAME-20261118-200751
python -m phobos_modkit installs install --root REPO --mod NAME [--mod OTHER ...]
python -m phobos_modkit installs build --root REPO
python -m phobos_modkit installs dedupe --root REPO [--mod NAME] [--identical-only]
python -m phobos_modkit installs settings --root REPO
python -m phobos_modkit installs committed --root REPO                       what is committed, on GitHub and safe, and what waits
python -m phobos_modkit installs install-committed --root REPO --plan FINGERPRINT
```

## Reports and options

<!-- generated: options installs -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `status` | Every mod's installed copy, repository copy and backups, and what moving between them gains or loses. | reads only |
| `backup` | Copy the installed mod into the backups folder. Keeps an installed mod in the repository's backups folder, each file once. | writes |
| `restore` | Put a backup back as the installed mod; the replaced install becomes a backup first. Replaces an installed mod with a backup; the replaced install is kept as a backup, then the mod's backups that repeat the one before them are removed and the rest packed, each file kept once. | writes |
| `install` | Run the repository's own install command for one or more mods. Runs the repository's own install command, which builds and copies. | runs other programs |
| `build` | Run the repository's own build command; it writes only inside the repository. Runs the repository's own build command, which writes only inside it. | runs other programs |
| `dedupe` | Remove every backup that repeats the one before it (the same, or only rebuilt), keeping the oldest of each run. Deletes backups that repeat the one before them file for file; the oldest of each run is kept. | writes |
| `pack` | Keep each file of the backups still kept as folders once, each backup checked file for file before its folder goes. Keeps each file of the backups once, each checked file for file before its folder (or, with `--zips`, its zip) goes. | writes |
| `export` | Give a backup back as one zip, to keep elsewhere; the backup stays. Writes one backup as a zip where the owner names. | writes |
| `settings` | Every setting the repository's mods ever added, removed or gave a new default, with when, newest first. The history of the mods' settings; for a program to list. | reads only |
| `committed` | What installing only what is committed, on GitHub and safe would bring, and why each other update waits. | reads only |
| `install-committed` | Build and install the committed plan from a clean copy of the last pushed commit. Builds and installs the committed plan from a clean copy of the last pushed commit, in the kit's cache; its backups go to the repository's own folder. | runs other programs |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository (default: the current folder) |  |
| `--mod VALUE` | `status`, `dedupe`, `pack` | the mod's folder name (default: every mod) |  |
| `--settings VALUE` | all | a JSON settings file naming the game's folder (default: the one installs.json names) |  |
| `--top N` | all | entries shown per list in the summary (default 12) | `12` |
| `--mod VALUE` | `backup`, `restore`, `export` | the mod's folder name. Required. |  |
| `--backup VALUE` | `restore`, `export` | the backup's folder name, as status lists it. Required. |  |
| `--mod VALUE` | `install` | a mod's folder name (repeatable). Required. |  |
| `--identical-only` | `dedupe` | remove only backups that are the same file for file, not those only rebuilt |  |
| `--zips` | `pack` | the backups kept as zips (before 1.336.0) too, on the owner's word |  |
| `--to VALUE` | `export` | the zip to write, or the folder to write it in; a full path. Required. |  |
| `--plan VALUE` | `install-committed` | the plan's fingerprint, as committed gives it. Required. |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--settings`, `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

### The repository's config

```json
{"schemaVersion": 1, "game": "rimworld", "mods": "mods", "backups": ".local/deploy-backups",
 "settings": ".local/install-settings.json", "sharedSources": ["src"],
 "install": ["{python}", "scripts/deploy.py", "--build", "--apply", "{mod}"]}
```

| Key | What it says |
| --- | --- |
| `game` | The adapter: `games/<game>/installs.py` says where installed mods live, how to read a mod's name and version, and the game's process names |
| `mods` | The folder holding the repository's mods, one folder each with its `CHANGELOG.md` |
| `backups` | Where backups go, each a list named `<Mod>-YYYYMMDD-HHMMSS.list`, with their files kept once in `store/` beside them (1.336.0; older ones are `.zip` files or folders of that name) |
| `settings` | Optional: a settings file the adapter reads the game's folder from |
| `sharedSources` | Optional: folders shared by every mod, whose uncommitted changes count against each mod |
| `install` | The repository's own install command; `{python}` is the running Python, `{mod}` the mod's folder name (an element that is exactly `{mod}` becomes every mod named) |
| `installOnly` | Optional: files only an install has (patterns), left out of the file comparison; the install record always is. A pattern with no `/` matches a file's name; one with a `/` its path in the mod, such as `Textures/PhobosGuide/*` (1.266.0) |
| `build` | Optional: `projects` (a glob of C# projects), `modProperty` (the project property naming the mod it builds into), `shared` (root build files every project reads) and `command` (the repository's build command) |
| `settingsChanges` | Optional: a command printing, as JSON, the settings added, removed or given a new default since `{commit}`: `mod`, `key`, `label`, `what`, `before`, `after` |
| `settingsInputs` | Optional (1.314.0): the files the `settingsChanges` command reads, as patterns from the root (`src/**/*.cs`), its own script and the tools it calls included. Its answers are then kept until one of those changes, instead of until anything in the repository does. **Name every file it reads**: one left out is a change that is not seen. `obj` and `bin` folders are left out |
| `settingsHistory` | Optional (1.40.0): a command printing, as JSON, every setting change in the repository's history, oldest first: `time`, `commit` (null for what is not committed yet), `subject`, and the fields above. `installs settings` gives it newest first, with each mod's product name; `history timeline` adds the committed ones as facts |
| `settingsDefaults` | Optional (1.336.0): a command printing, as JSON, what each of its mods' settings is when nobody has changed it: `schemaVersion` 1 and `classes`, each settings class's keys with `default` and, where the window shows one, `label`. `rimworld-settings --defaults-of` reads it |

### The install record

`InstallRecord.json` in an installed copy says where it came from: the commit, the time, and any files with uncommitted changes
under the mod's folder and `sharedSources`. The repository's install writes it (`installs.record_for` and `write_record`), so a
backup made from that install carries it too. A copy installed before records began has none, and status says nothing of its commit.

## Outputs

### How gains and losses are read

- Each changelog is read forgivingly: `## [version]` or `## [Unreleased]` headings, `###` sections, and entries that start with
  `- `, continued on indented lines. A heading ending in "history" after the first version ends the mod's own log.
- Entries are matched by their text with spacing ignored, wherever they sit. An entry written under Unreleased and later given a
  version is in both copies, so it is neither gained nor lost.
- An entry lost and one gained under the same version and section are paired as **reworded**, the same change described again,
  when their openings match (the bold words, or a plain entry's first twelve). **From 1.259.0 two plain entries also pair when
  their words are alike** (at least half, by difflib's ratio over their words: `REWORDED_SIMILARITY`, the most alike first), **or
  when each is the only one left under that heading** of a version that still has an entry in common. The owner's screenshot of
  15 Dec 2026 showed why: trims inside plain entries' first words read as 14 entries taken away and 5 given, for a mod at the same
  version. **From 1.259.1 a bold opening reworded pairs too**, by the only-one-left rule or with three quarters of its words alike
  (`REWORDED_SIMILARITY_BOLD`), so "**Sails.** Boats have sails." and "**Oars.** Boats have oars." are never paired by likeness.
- **A line dropped from an older version both copies hold is `trimmed`, not lost** (1.259.0): the version is in both, has an
  entry in common, and is not the current copy's newest, where an entry taken away may be work taken out. It is what a sweep that
  takes a line out for players leaves ("New test row 194."). Installing and going back to a backup both trim.
- Entries under **Save compatibility** are also listed apart (`saveNotes`), so a program can put them first.
- **Installing from the repository sets aside what a changelog cannot call lost** (1.53.0, after the owner's screen note of 20 Nov
  2026, "Why is it showing me as taking away nine entries?"). Such entries go to `unlisted`, not `lose`, and `unlistedWhy` gives each
  version's reason: `reused`, when both copies have the version with no entry under it in common (the number now names other
  work: one session renumbered, another took it); `uncommitted`, when the install record says the copy was built with changes
  not yet committed and the version is newer than any the repository's changelog has. Either way the changelog is silent on
  whether the code went. Any move to a backup is never set aside, and an entry dropped from the newest version both copies share
  stays a loss.

### What else status compares

| Field | What it says |
| --- | --- |
| `files` | Files installing would add, change or remove, counted by kind (code, Defs, patches, textures, text, sounds, About, docs, other), with up to 60 paths. **`docs` is a mod's own docs, read by people and never by the game** (1.114.0): Markdown files, and a README, changelog or licence by any suffix, outside the game's folders; when every changed file is `docs`, nothing in play would change (D'thorga Companion can show such a mod quietly). Equal size and date is equal; otherwise bytes are compared. **A changed assembly whose project's own sources are unchanged since the installed commit is marked `rebuilt`** (1.26.0), and `rebuilt` counts them: it differs because it was built at another commit (.NET stamps the commit into an assembly unless told not to) or against newer code it uses. It still counts as a change, since an assembly built against older code it uses can fail against the new. **Any other changed assembly names the sources that changed** (`sources`, up to five, and `sourcesInAll`), so a reader sees why it differs when no entry says (1.27.0) |
| `build` | Per C# project of the mod: whether its sources are newer than the assembly it built. It counts the project's folder, its `Compile Include` files from elsewhere and the `shared` files, never referenced projects, whose changes need not rebuild it |
| `installedCommit` | The install record's commit (`exact`), or for older installs the commit that first gave the mod its installed version (approximate) |
| `settings` | The settings changes since that commit for this mod, from `settingsChanges`; read once per commit, only for mods not already in step: one whose files are all the same and whose projects need no build is in step, whatever is uncommitted elsewhere (1.310.1). Each read is a step of the progress line |
| `state` | `up-to-date`, `behind`, `ahead` or `differs` by the changelogs, or `unlisted` when the only difference is entries set aside (1.53.0), or `reworded` when it is only entries reworded or trimmed (1.259.0; before, that read as `unlisted`); when they agree but files differ, `rebuilt` (every changed file only rebuilt) or `unlogged` (1.26.0) |
| `lookOut` | Test-list rows still waiting whose named version of the mod lies after the installed version and no later than the repository's (its product's `inRows`, or test-pass's `versionNames`) |

### Answers kept by what they depend on (1.211.0)

**`status` keeps its slow answers in the kit's cache, each with what it depends on, and asks git once a run where it had asked
per mod** (the owner's choice by card, 7 Dec 2026, "remember by commit"). On phobos-rimworld (10 mods, 35 backups) a run took
about 14 s with the disk's own cache already warm; with nothing it depends on changed it takes about 3.3 s, and with nothing
kept yet about 12 s. The answers are in `installs/answers-<repository>-<tag>.sqlite` (`remembered.Answers`), started again
empty by a newer kit.

| Answer | Kept by | Asked of git |
| --- | --- | --- |
| `settings` (the repository's `settingsChanges` command, about 5.6 s) | the command, the installed commit, and every file `settingsInputs` names with its size and time (1.314.0); without `settingsInputs`, HEAD and every file `git status` names | without `settingsInputs` the command runs again after any commit or uncommitted change; files git ignores are not in the key |
| The commits behind each changelog entry (`changes.entry_commits`, git blame, about 0.3 s a changelog) | the newest commit that touched the changelog, and the changelog's size and time | one walk of the history for every changelog, stopped once each is found |
| `files`' `rebuilt` and `sources` | not kept: always read | one `git diff --name-status` per installed commit and one list of new files a run, for every project (it had been two calls per project, 74 in all) |
| `uncommitted`, `commitsSince` | not kept: always read | one `git status` a run, and one `git log` per installed commit |

Each shared answer is the one the per-mod question gives. Where it could differ, the per-mod question is asked instead: a path
git reads as a pattern, a name git quotes, a renamed file in the working tree, a merge in the range. On phobos-rimworld, 593
answers to the shared and the per-mod questions, over eight commits from 1 to 1,500 back, were the same, and so was the whole of
`status --json` (the free space left out) before and after.

## Effects

`build` runs the repository's build command; it writes only inside the repository, so it does not wait for the game to close.

### What each move does

| Move | Does | Refuses when |
| --- | --- | --- |
| backup | Keeps the installed mod as a new backup, each file once, checked file for file | Not installed; under 1 GB would be left free |
| pack | Keeps each file of the backups still kept as folders once (with `--zips`, the zips' too), each checked file for file before its old form goes | A check fails or under 1 GB would be left free: that backup stays as it is, named in `left` |
| export | Writes one backup as a zip where you name; the backup stays | The zip is there already, or would go in the backups folder itself |
| restore | Copies the backup beside the game's mods folder, renames the install aside, renames the copy in, then moves the replaced install to a new backup. The backup is kept | The game runs; the name is not one of that mod's backups; something holds the install open; under 1 GB would be left free |
| install | Runs the repository's install command in the repository, and returns its last 40 lines | The game runs; it runs over an hour (it is then stopped, and says to check the install) |

The 1 GB margin and the hour are agent defaults.

### Backups keep each file once

**Each backup is a list of its files, and each file is kept once** (1.336.0; the owner's choice of 23 Dec 2026, "Store each file
once", reversing "One zip per backup" of 23 Nov 2026: 28 zips held 1,041 MB, most of each repeating the one before).

- **`<name>.list`** names each file with its size and SHA-256; the files are in `store/` beside the lists, compressed
  (`packed.Store`). **Never delete `store/` by hand: every list needs it.** Deleting a list is safe; the next tidying lets go of the
  files no list names, and of nothing while any list cannot be read.
- **Zips made before stay, and read as before.** `installs pack --zips` turns them into lists, on your word only.
- **Each is read back and compared with its old form, file for file** (`content_digests`), before that form goes. One that fails, or
  would leave under 1 GB free, stays as it is and is named.
- **Every install and go-back packs** the folder it made, after removing repeats (`installs.tidy`).
- **`installs export`** gives a backup back as one zip, to keep elsewhere or open without the kit.
- **A backup's size is what it alone holds**: what removing it would free. `status` says in `data.space.backupsShared` what several
  share, and each backup's `form`: `list`, `zip` or `folder`.
- **A kept file found damaged** (after a power cut) is refused on going back, with its name, and is kept afresh by the next backup
  holding the same file, which mends every backup that names it.
- **Reading one**: its name, version, changelog and install record, and the changed pictures, textures and sounds `status` finds, are
  copied into the kit's cache (`installs/backup-peeks/<backup>`), which is the folder `status` names. Nothing else is copied out
  (1.149.0), and the peeks of backups that are gone are removed when a mod's backups are listed (1.149.1).

### Repeated backups

`status` marks each backup that repeats the one before it in time with `sameAs` (the oldest backup of its run, which is kept) and
`sameKind`:

| Kind | When |
| --- | --- |
| `identical` | The same file for file, the install record left out |
| `rebuilt` | The same version and every file but the assemblies the same, and none of the mod's own sources (its projects' inputs, from `build`) changed between the two commits their install records name: only a rebuild against newer code it uses tells them apart |

Only a run counts: A, A, B, A keeps the last A, since it is the newest backup from after B. `data.space` adds `duplicates` and
`duplicatesSize`. **`dedupe` deletes the repeats** (both kinds, or `--identical-only`), keeping the oldest of each run; each is
compared with the kept one again just before it goes, and the history log records `duplicates-removed`. Digests are kept in the
kit's cache (`installs/backup-digests.json`) by folder and size, so only new backups are read: the first `status` after this
reads every backup (about a minute for phobos-rimworld's 99, 5.5 GB).

**Every install and go-back removes them too** (1.64.0; the owner, 20 Nov 2026: removing repeated backups "should be part
of the normal process of install/updating mods"). `installs.tidy(where, mods)` runs `dedupe` with both kinds for the mods just
moved, and never raises, since the move has already succeeded: it returns what it removed and, if it could not finish, why.
`installs.tidy_lines` words both for a person. `restore` runs it and adds `removedRepeats` and `tidyProblem` to its data; the
repository's install command runs it itself (deploy.py in phobos-rimworld), so `install` does not run it a second time.
Removing a repeat keeps the oldest of its run, so the backup a go-back just made, or the one it put back, may be the one that
goes when an older twin holds the same files; the report says which.

### Installing only what is committed, on GitHub and safe (1.278.0)

**The owner, 17 Dec 2026**, for D'thorga Companion's Mods page: a press that "will only install/compile new updates ... that are
both safe and are fully committed", because agent sessions keep working in the repository while the owner waits to play. Their
choices by card the same day: build from **a clean copy of the last commit**; leave a mod out when **a session holds a claim on its
next version**, when **its commits are not on GitHub yet**, or when **its update warns about saves**; and **one yes** before it runs.
The code is `installs_committed.py`.

- **`committed` only reads.** The commit is the newest one both on the branch and on its upstream (`git merge-base HEAD
  @{upstream}`), as this checkout last saw the upstream: nothing is fetched, and a push from here keeps it current. A branch with no
  upstream is refused. For each **installed** mod it says `goes`, `waits` (with each reason) or `same`. A mod never installed is
  left out: this never installs one for the first time.
- **What is an update**: its install record names another commit, and a file the mod is built from changed between the two (its
  mod folder, its product's `paths` and its projects' inputs, read from the working tree's projects: a project added or moved
  since is missed, an agent's simplification). An install with no commit recorded is compared by its changelog.
- **Why one waits**: `claimed` (a claim on the board names its product at the commit's newest version or later, by any of its
  names, as `claims` matches them); `saves` (a Save compatibility entry that warns: a sentence saying not safe, a new save or
  colony, something lost or failing to load, unless it is about removing the mod, which an update never does; the agent's reading of
  phobos-rimworld's entries, where nearly all say "Safe ..."); `goes-back` (the installed copy has entries that commit lacks); and
  `unknown` (git lacks the commit it was installed from and the changelog shows nothing new).
- **The plan's fingerprint** covers the commit and each mod that goes with its installed and new versions. `install-committed`
  reads the plan again and refuses when the fingerprint differs, or while the game runs.
- **The clean copy** is a `git clone --shared` (it borrows the repository's stored history) in `cleanCopiesPath`
  (`PHOBOS_CLEAN_COPIES`), by default `clean-copies/<hash>/<repository>` in the kit's cache, so install records still name the
  repository. It is checked out at the commit, cleared of files git does not keep (ignored build output stays, so builds are
  incremental), and its submodules are cloned from the repository's own. **Two ignored paths are lent**: the local settings file is
  copied in, and the backups folder becomes a link (a junction on Windows) to the repository's own, refused when git does not ignore
  it. Then the repository's install command runs inside the copy. The repository itself is only read. On phobos-rimworld the copy
  took 10 seconds to make and 2 to reuse (17 Dec 2026), before its first build.

## Failures and exit codes

A refusal is still an envelope (with `--json`), with `data.ok` false and `data.refusal` saying why, and exit 1. What each move
refuses is in [What each move does](#what-each-move-does).

## Limits

- Matching by text cannot tell a reworded entry from a new one unless it stays under the same version and section, and keeps its
  opening or enough of its words (half, or three quarters with a bold opening), or is the only one left there. An entry swapped
  for another, alone under its heading in a version that still shares an entry, reads as reworded; both wordings are shown.
- A copy's version and name come from its own files; a hand-edited install is read as it stands.
- The install command's own safety (backing up what it replaces, refusing while the game runs) is the repository's; phobos-rimworld's
  deploy.py does both.
