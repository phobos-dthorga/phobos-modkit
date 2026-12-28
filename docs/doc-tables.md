# doc-tables: tables in a repository's docs, filled from its own files

Tables in a repository's own docs, filled from its own files, so they cannot drift from them: its .NET projects, the methods its
C# patches with Harmony, what each of its mods needs, and each mod's settings; and, in a table written by hand, the columns of facts
(a cost, a research project, a default) that a script can fill (1.183.0). Beside [command-docs](command-docs.md), which does the
same for the kit's own commands.

## Read this first

- **Change the files, never the table.** The next `--write` puts a table back as the files say. Everything outside the marks is
  the doc's own and is never touched.
- **A repository's gate fails when a table is out of date**, once it runs `doc-tables` as a step (phobos-rimworld: `python
  scripts/doc-tables.py`). After changing a project file, a patch or a mod's About.xml, run it with `--write` and commit the docs
  with the change.
- **A table marked `"advisory": true` never fails it** (1.187.0's advisory gate steps, for tables, 1.189.0): it follows something
  outside the repository, such as the game installed on the PC, which a Steam update changes without any commit. The check lists
  it as a note; `--advisory` reports only those tables, one line each, for a gate step marked advisory.
- **A game-version table is kept as written where the game is not found** (a contributor without the game, a machine in the
  cloud), so it fails nowhere; only a table never written yet, on a PC without the game, is a problem.
- **It reads text, never a build.** Project files are read as XML without running MSBuild, so a value set only in
  `Directory.Build.props` or by a condition is not shown. Harmony patches are read from the C# source, so a patch whose target the
  game no longer has still shows; whether targets exist is `rimworld-targets`' and `rimworld-upstream`'s question.
- **"Not read" is said, never guessed.** A HarmonyPatch attribute in a form the reader does not know (a constant for the method's
  name, a call) is listed with its file and line, in the table and in the command's report.
- **Mod requirements and mod settings need a game adapter.** RimWorld has both; a game without one gets a sentence in its table
  saying so, not an error.
- **In a fact-cells table only the columns named in the config are the script's**; the rest of the table is the writer's. In a
  filled cell, words after the first "; " are the writer's too and are kept ("30 steel; 60 for two"). Each row is matched to the
  things it describes by its key column's words, or by the config's `rows`; a row that matches nothing fails the check until it is
  named, or listed in `skip`.
- **A fact-cells table reads a game with only its own mods active**, unless it names more in `with`: a tie-in folder, or a
  `MayRequire` list item, that waits for another mod is left out, as the game leaves it out.
- **A settings table reads the window's code by habit, not by format.** A setting drawn by code the reader cannot follow (a label
  built by joining strings, a row drawn in a loop) is named under the table as saved but not found drawn, and a label or default
  it could not resolve shows as its key in backticks and is listed in the command's report: change the code or the language file,
  or accept it.

## Examples

```text
python -m phobos_modkit doc-tables --root REPO            check: which tables are missing or out of date (fails when any is)
python -m phobos_modkit doc-tables --root REPO --write    write them
python -m phobos_modkit doc-tables --root REPO --advisory   the advisory tables out of date, one line each (an advisory gate step)
```

Without `--root` it reads the current folder. A consumer calls it through a thin script that passes its own root.

## Reports and options

<!-- generated: options doc-tables -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

Effect: writes, with `--write`. Fails when a table or a filled cell is missing or out of date (a table marked advisory only noted), a filled table's row names nothing in the files, a catalogue's thing is in no group, a tied mod is not in the source register, or a page a settings table lists in listedIn misses a setting; with `--write`, writes only the generated tables in the docs config/doc-tables.json names, and the pictures a catalogue there asks to have cut.

| Option | What it does | Default |
| --- | --- | --- |
| `--root VALUE` | the repository (default: the current folder) |  |
| `--write` | write the tables that are missing or out of date; without it, only check |  |
| `--advisory` | only the tables marked advisory: one line each that is out of date, and exit 1 when one is (1.189.0) |  |

- It also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

### The config: `config/doc-tables.json`

```json
{
  "schemaVersion": 1,
  "run": "python scripts/doc-tables.py --write",
  "tables": [
    {"doc": "docs/development/building.md", "kind": "dotnet-projects",
     "options": {"folders": ["src"], "testFolders": ["tests"], "output": "mods/{ModFolder}/{TieInFolder}"}},
    {"doc": "docs/development/building.md", "kind": "harmony-patches", "options": {"folders": ["src"]}},
    {"doc": "docs/player-guide/getting-started.md", "kind": "mod-requirements",
     "options": {"game": "rimworld", "folders": ["mods"], "names": {"brrainz.harmony": "Harmony"}}},
    {"doc": "mods/ExampleMod/README.md", "kind": "mod-settings",
     "options": {"game": "rimworld", "sources": ["src/ExampleMod", "src/ExampleMod.*"], "mod": "mods/ExampleMod"}}
  ]
}
```

| Field | What it holds |
| --- | --- |
| `run` | The command the tables' first line tells a reader to run (default `python -m phobos_modkit doc-tables --write`) |
| `tables` | Each table: `doc` (relative to the repository), `kind`, `options`, and `name` when one doc holds two tables of a kind; `"advisory": true` for a table that follows something outside the repository (1.189.0) |

A table sits between `<!-- generated: table NAME -->` and `<!-- end generated -->`, NAME being its `name` or else its kind. A doc
without the marks gains the table in a section of its own at its end (`## Projects`, `## Harmony patches`, `## What each mod
needs`, `## Settings`, `## Other authors' mods and their sources`, `## The game installed`); move it anywhere afterwards and `--write` keeps it there. The marks, reading and writing are the same code as
command-docs' (`generated_blocks.py`), and a doc keeps its own line endings.

### The kinds

#### `dotnet-projects` (any game)

Every `*.csproj` under `folders`, by name, with what it builds into, the projects and other assemblies it references, whether its
own C# uses Harmony (`using HarmonyLib` or a `[HarmonyPatch]`), and which test projects reference it or compile its files.

| Option | What it does |
| --- | --- |
| `folders` | Where the projects are (default: the whole repository) |
| `testFolders` | Where the test projects are; they are left out of the rows and named in the last column |
| `output` | A template of where a project builds to, from its own properties: `mods/{ModFolder}/{TieInFolder}`. A property the file does not set is empty; when the first one is missing, the cell says "not set". Left out, the column is too |
| `outputLabel` | The column's heading (default "Builds into") |

#### `harmony-patches` (any game)

Per project under `folders`, a summary row (patched methods, patch classes that find their target by name, manual `.Patch(`
calls, attributes not read), then a folded list of each project's patched methods with their kinds and files. It reads:

- `[HarmonyPatch(typeof(T), "M")]` and `nameof(T.M)`, with `MethodType.Getter`, `Setter`, `Constructor` and the rest; argument
  types after the name choose an overload and are left out;
- attributes on the class and on its methods combined, as Harmony combines them (`[HarmonyPatch(typeof(T))]` on the class,
  `[HarmonyPatch("M")]` on the method);
- the kind from a method named `Prefix`, `Postfix`, `Transpiler` or `Finalizer`, or marked `[HarmonyPrefix]` and the like;
- a class with `TargetMethod()` or `TargetMethods()` as "by name in TargetMethod": its target is found at run time;
- manual `harmony.Patch(...)` calls, counted, never followed (`CreateClassProcessor(...).Patch()` is not one).

Comments are skipped (the kit's C# scanner, [code](code.md)). Harmony's attributes are its public API, documented by Andreas
Pardeike at [harmony.pardeike.net](https://harmony.pardeike.net/articles/annotations.html).

#### `mod-requirements` (through the game's adapter)

Per mod folder under `folders`: its name, package ID, what it needs, what it loads after and before, the game versions it supports,
and the optional mods that switch on extra content of it.

| Option | What it does |
| --- | --- |
| `game` | The game whose adapter reads the mods (`rimworld`) |
| `folders` | Where the mods are (default `mods`) |
| `names` | Other authors' mods' names by package ID, for mods none of the repository's own files name; an ID not given shows as written |

**RimWorld** (`games/rimworld/mod_list.py`, `mod_requirements`): About.xml as the game reads it for the newest version the mod
supports (a `loadAfterByVersion` list for that version replaces the plain one), with `forceLoadAfter` and `forceLoadBefore`
added; the optional tie-ins are LoadFolders.xml's folders for that version with `IfModActive` (any of them), `IfModActiveAll` (all
of them) or `IfModNotActive` (none of them), grouped by what they wait for. Needs are named by their `displayName`; other mods by
the repository's own About files, then the config's `names`.

**What a next game needs**: a `mod_requirements(folder)` in its adapter (`games/<game>/mod_list.py`, the module the mod-list check
already uses), returning `(Mod, [TieIn])` from the core `mod_list` module, or None for a folder that holds no mod. Project
Zomboid's adapter reads `mod.info` already and would need only that function; until then its table says it cannot be made.

#### `mod-settings` (through the game's adapter)

One mod's settings, in the order its settings window draws them: the label as the window shows it, what it does (its tooltip or
description), its default as a player sees it (On or Off, an option's label, a number), and the page and section it is drawn
under. The Page column appears when there is more than one page, the Section column when there are sections. Under the table: how
many, and the saved settings the reader did not find drawn.

| Option | What it does |
| --- | --- |
| `game` | The game whose adapter reads the settings (`rimworld`) |
| `sources` | The mod's source folders or glob patterns, relative to the repository (default: the whole repository). Pages group by the pattern that named their file, in this order, then by their own number |
| `mod` | The mod's folder, for its language files |
| `language` | The language whose text the table shows (default `English`) |
| `sectionCalls` | The names of the calls that draw a section heading (default `Section`) |
| `listedIn` | Hand-written pages that must name every setting the window shows, by its label (a path or a list, relative to the repository; 1.181.0). The check fails for each one a page leaves out |

**`listedIn` matches words, not rows.** A label is found when its words appear in the page in that order, whole words, case, Markdown marks and punctuation aside; a slider's label (`Take up to ... ms`) by any part of three words or more; and a cell such as `Tox gas: injures the eyes / burns the skin` names each setting it groups. So a short label passes wherever its words appear in the page, and the check is for a page that forgot a setting, not for where its row is.

**RimWorld** (`games/rimworld/mod_settings.py`, `mod_settings`): the saved keys and their defaults from each `ModSettings`
subclass's `ExposeData` (`Scribe_Values.Look(ref field, "key", default)`, the type's own default when none is named; a constant is
followed to its value, an enum member is named), as rimworld-settings explains. The window is the mod's own code, so the reader
follows the habit almost every mod has: a call whose first argument is `"Key".Translate()` and which names the setting's field among
its later arguments (`listing.CheckboxLabeled("Key".Translate(), ref settings.field, "Tip".Translate())`, or a mod's helper shaped the
same way). The label is the key's text in `Languages/<language>/Keyed/*.xml` under `mod`, placeholders shown as "...", colour tags and
line breaks dropped; a translated argument after the field is the tooltip, else the label key with `Desc`, `Tip`, `Tooltip` or
`Description` added. A label whose only mention of the field is inside its own arguments (a `Label` above a bare slider) counts when
nothing else draws that field. An option's label comes from `("Prefix" + option).Translate()` or `$"Prefix{option}"` in the same call.
Pages are calls that pass a translated label beside a drawing method (`new SettingsPage("id", 10f, () => "Key".Translate(),
DrawGeneral)`), a number among their arguments ordering them, and a drawing method's calls to other drawing methods are followed.

**What a next game needs**: a `mod_settings(root, options)` in `games/<game>/mod_settings.py` that returns a `SettingsRead` of
`Setting`s (the core `mod_settings` module). A game whose mods declare their settings as data (Project Zomboid's sandbox options in
`sandbox-options.txt`, for one) would read that file instead of code; until an adapter exists, the table says it cannot be made.

#### `fact-cells` (through the game's adapter, or from settings)

A table written by hand, whose named columns a script fills. Wrap it in the marks yourself, or give `find` and the first `--write`
wraps the table whose heading row starts so (never one already between another block's marks). The block's first line is a comment saying which columns are filled, hidden on the
rendered page.

```json
{"doc": "docs/player-guide/radio.md", "kind": "fact-cells", "name": "radio-build",
 "options": {"game": "rimworld", "find": "Thing | Cost", "types": ["ThingDef"], "columns": {"Cost": "cost"},
             "rows": {"Hand-held radio": ["Radio_HandheldVHF", "Radio_HandheldUHF"]}}}
```

| Option | What it does |
| --- | --- |
| `game` | The game whose adapter reads the data files (`rimworld`) |
| `source` | `settings` to fill from the mods' settings windows instead: every `mod-settings` table's options in the config, or those whose `mod` is in `mods` |
| `find` | The start of the table's heading row, to find and wrap it the first time |
| `columns` | Heading -> the fact that fills it; or `{"fact": ..., "missing": "keep"}` to leave a cell alone where the files say nothing; or `{"facts": [...]}` for several, joined with ", "; `"format": "{} chemfuel tank, {} a day"` places each fact (1.184.0); `"each": true` shows each thing's value in turn, joined with ", ", where several would be combined (1.184.0). A heading matches by its words, so `Great dish` names a `**Great dish**` column |
| `cells` | Row's key words -> column -> `{"thing": ...}` (or `"things"`) with the spec a column takes: single cells, for a "Fact \| Figure" table or one laid on its side (1.184.0). A row with cells is filled by them only; with no `columns`, rows without cells stay as written |
| `key` | The column whose words name each row (default the first) |
| `rows` | A row's key words -> the thing, or things, it describes, where its words are not a label |
| `skip` | Rows that describe nothing in the files, left as written |
| `types` | Match row words only against labels of these types |
| `labels` | Templates a label may take around a row's words: `"synthesize a batch of {}"` |
| `together` | Let one row describe every thing that has its label; their facts are combined |
| `with` | Other mods counted as active, by package ID, for their tie-in folders and `MayRequire` items; `"*"` for every one |
| `folders` | Where the mods are (default `mods`) |
| `names` | The names of things the repository's files do not label: a dict, or a JSON file of `{"names": {...}}`; a label, or `[one, many]` for a thing counted in units. Defaults to the config's `factNames` |
| `covers` | `{"types": [...], "match": "Prefix_*"}`: every such thing must have a row |
| `empty` | What an empty list shows (default `none`) |

**How several things in one row are worded**: one value when they agree; a range for one counted thing or a number (`5 to 30
steel`, `1,000 to 3,000 W`); a list of names, without the row's own things (`after` for a group of research projects); otherwise each
different value, joined with " / ". A key such as `A / B` or `A, B and C` names each thing when every part is a label. A setting's
`(default)` mark is dropped from its default.

**RimWorld** (`games/rimworld/def_facts.py`, `def_facts`): the Defs and patches in the load folders LoadFolders.xml lists for the
newest version, with `ParentName` merged in, `MayRequire` and `MayRequireAnyOf` honoured, Defs added by a patch read like any other,
and a patch's add or replace at `Defs/T[defName="X" or defName="Y"]/path` applied to X and Y in load order, so another mod's Def
holds what our patches set in it and nothing else. Defs are keyed by type and name, as the game keys them; a name two types share
is `Type/name` in `rows`. **An upgrade tree's nodes** (a Def whose `nodes` hold `li` with a `key`: Vehicle Framework's
UpgradeTreeDef) are things of type `UpgradeNode`, named `<tree>.<key>`, with the tree's parents and our patches applied, but only to a
table whose `types` names `UpgradeNode` (1.184.0). The facts:

| Fact | What it reads |
| --- | --- |
| `label` | The Def's label |
| `cost` | `costList` (a fitting's `materials`), then `costStuffCount` of a material |
| `ingredients` | A ProcessDef's or RecipeDef's ingredients (a thing, a thing category, or a filter of one thing); a ThingDef's cost |
| `products`, `count` | A ProcessDef's results or a RecipeDef's products; `count` is how many all together |
| `time`, `work` | A ProcessDef's ticks, a RecipeDef's workAmount, a ThingDef's WorkToMake or WorkToBuild, an upgrade's work |
| `research` | `researchPrerequisites`, `researchPrerequisite`, and a recipeMaker's |
| `after` | A research project's prerequisites |
| `skill` | A recipeMaker's skillRequirements, `constructionSkillPrerequisite`, an upgrade's `constructionSkill` |
| `benches` | A recipeMaker's or RecipeDef's recipeUsers |
| `power` | A power comp's `basePowerConsumption`, in W |
| `mass` | `statBases/Mass`, in kg |
| `size` | `size`, as `3 x 7` (1.184.0) |
| `icon` | The picture file its `iconPath`, `icon`, `graphicData` or `overlay` names, from these mods' own `Textures` (1.343.0); for an upgrade with none, what its building shows with it fitted (1.346.0) |
| `field:PATH` | The text at PATH inside the Def: an ElementTree path, so `.//Range` and `li[def='X']/value` work |
| `field:PATH\|UNIT` | The number at PATH, in UNIT (`kg`, `W`, or nothing); `km/1000` divides by 1,000 first (1.184.0) |
| `refs:PATH` | The names at PATH (each `li` under it, or its own text), shown as their labels (1.184.0) |

Read from the repository's files only: a value another mod's Def holds and our patches leave alone is not known, and the cell says
the files do not say it rather than guess. A patch inside a conditional is read whether or not its condition would hold.

**What a next game needs**: a `def_facts(root, options)` in `games/<game>/def_facts.py` returning the core's `FactsRead`: each thing's
type, label and file, and a function from (thing, fact) to `Amounts`, `Refs`, `Number` or `Text` (`fact_cells.py`). Project Zomboid's
item and recipe scripts would be read there; until an adapter exists, the table says so and fills nothing.

#### `catalogue` (through the game's adapter; 1.343.0)

Every thing of the types named, as rows of picture, name and one plain line, in groups with a heading each. Made for a player guide's
list of everything a mod offers (the owner, 27 Dec 2026: "the full catalogue in the guide would be better"). **Nothing in a row is
typed**: the name and picture are the thing's own, and the line is a sentence picked from its own description, so it changes when the
description does.

```json
{"doc": "docs/player-guide/fittings.md", "kind": "catalogue", "name": "fittings",
 "options": {"game": "rimworld", "folders": ["mods/ExampleMod"], "with": ["*"], "types": ["KettleFittingDef"],
             "heading": "Fitting", "sentence": 2, "lines": {"Fit_Whistle": "1 to :"}, "notes": {"Fit_Lid": "with Other Mod"},
             "groups": [{"title": "Pouring", "things": ["Fit_Spout"]}, {"title": "The rest", "things": ["Fit_Lid", "Fit_W*"]}]}}
```

| Option | What it does |
| --- | --- |
| `game`, `folders`, `with`, `types` | As for `fact-cells`; `types` is needed |
| `groups` | In order, each with a `title`, its `things` (names, or patterns with `*`), and optionally `words` under the title, a `heading` of its own for the name column, and `fits`, the heading of a last column naming what each goes on (1.345.0) |
| `sentence` | Which sentence of a description is usually the line (default 1). A shorter description gives its last |
| `lines` | Thing -> its own pick: a sentence's number, `"2 to :"` for the part before that sentence's first colon, or `"2 from ;"` for the part after its first semicolon (`:`, `;` or `,`) |
| `notes` | Thing -> words in brackets after its name |
| `leave` | Thing -> why it is not shown |
| `pictures` | Thing -> a picture file in the repository, where only a mod's code ties one to it (1.346.0) |
| `cuts` | `{"folder": "docs/images/kettles", "things": [...]}`: things whose picture is a small part on a large see-through canvas. It is cut to what is drawn, kept there and shown instead (1.346.0) |
| `from` | Shows only things whose file is under these folders, when `folders` names another mod only for its pictures (1.345.0) |
| `holders` | What each thing goes on, for a group with `fits`: thing -> the thing whose name is shown (or a list of them, 1.351.0), or one fact to read from each (`"refs:buildings"`) (1.345.0) |
| `heading`, `lineHeading`, `pictureHeading` | The columns' headings (default Name, What it does, Picture) |
| `pictureWidth`, `level` | Pixels (default 48), and how deep a group's heading is (default 2, `##`) |

- **A thing in no group fails the check**, so a new one cannot be missed; so do one in two groups, a name the files do not have, and a
  pick its description has no sentence for. The page is left as it was until each is put right.
- **A thing with no picture of its own shows an empty cell**, and the report names it. A group where nothing has one has no picture column
  (1.346.0).
- **One upgrade that many things offer is one row** in a group with `fits` (1.345.0): those with the same name, picture, line and note are
  joined, and the last column names what they go on, in the order `holders` lists them. One whose line
  differs keeps a row of its own, so pick the sentence they share.
- **`lines`, `notes`, `leave` and `holders` take patterns too** (`"Tree_*.Cab"`; 1.345.0). A thing's exact name wins, then the first pattern
  listed; one that matches nothing fails the check.
- **The pictures are the files the mods ship**, linked from the page, so there is nothing to draw again. One more than twice as tall as
  it is wide is held to twice the width.
- **A cut is made only by `--write`, and needs Pillow** (1.346.0). It is never redrawn or resized. It carries its source's SHA-256, so the
  check needs no Pillow and fails once the source changes. A file in the folder that no thing uses fails too: delete it.

**RimWorld** reads an upgrade tree's nodes with `"types": ["UpgradeNode"]`, each named `<tree>.<key>`, and the picture from the
fact `icon`: the file in these mods' own `Textures` that the Def's `iconPath`, `icon`, `graphicData` or `overlay` names, or its `_south` or `_north` side.
For an upgrade with none, it is what a building shows while that is fitted (1.346.0): a `texPath` in any building's Def beside a `with` list that
names the upgrade. One that needs no other upgrade wins, then the building the upgrade's own `buildings` lists first. **What a next game needs**: the facts `label`, `icon` (a file's path in the repository) and
`field:description` from its `def_facts`.

#### `third-party-sources` (through the game's adapter; 1.305.0)

The other authors' mods this repository's mods tie into, the most used first: how many of ours use each and which, where its
source is, its licence, when it was last updated, where to report a fault, and its guides and notes. Made for one page to look at
before reading, patching or reporting another author's mod (the owner, 22 Dec 2026).

| Option | What it does |
| --- | --- |
| `game` | The game whose adapter reads the mods (`rimworld`) |
| `folders` | Where the mods are (default `mods`) |
| `register` | The source register (default `config/source-repos.json`, which [rimworld-sources](rimworld-sources.md) writes) |
| `exclude` | Package ID openings to leave out, as the game's own content (`["Ludeon."]`) |
| `names` | Names by package ID, for mods the register has no name for |
| `howToRecord` | What the failure tells a reader to run |

**It fails for a tied mod the register does not name**, so a new tie-in is looked up when it is added. A mod named only for load
order is not counted as used.

**The Licence column** (1.308.0) gives a licence noted by hand, else GitHub's name for it, else what the author's own words say and
where they say it ([rimworld-sources](rimworld-sources.md#the-licence-where-github-names-none)). "Read its terms" and "read it" mean a
person must read the words, kept in the register's `licence_read`. "None found" means every place was read and none says anything,
which is not leave to reuse the work; "not read yet" waits for a later run, and "not all read" names a place that could not be read.

**What a next game needs**: a `mod_requirements(folder)` in its adapter, as `mod-requirements` does, and a register of the same
shape, which can be written by hand.

#### `game-version` (through the game's adapter; 1.189.0)

The game installed on the PC that last wrote the table: its name, its version as the game gives it, and its own content (for
RimWorld, Core and the expansions in its `Data` folder), read through the game's mod-list adapter (`game_version()` and the
installed mods whose source is the game). Made for a reference page that says which build its facts were checked against (the
owner, 6 Dec 2026: such a row went stale for weeks; "perhaps that previously stale row can be updated alongside our own version
numbers"). Mark it advisory:

```json
{"doc": "docs/development/rimworld-modding-reference.md", "kind": "game-version", "advisory": true, "options": {"game": "rimworld"}}
```

and give the repository's gate an advisory step, `doc-tables --advisory`, so a game update shows as a note until `--write` is run.
Where the game is not found, the table is kept as written.

**What a next game needs**: nothing more than its mod-list adapter, which every game the kit reads has (`game_version()`,
`installed()`); Project Zomboid's gives the version from its own files.

## Limits

- **The tables say what the files say.** A project's property set elsewhere, a patch whose target has gone, a mod whose About
  file is wrong: each shows as written.
- **One version of a mod's lists**: the newest it supports. A mod whose lists differ by version shows the newest version's.
- **Settings shown only in some games are listed all the same.** A row the window draws only while another mod is active or
  another setting is on is read like any other; the table cannot say when. Keep such a sentence as the doc's own note under it.
- **Line numbers appear only for attributes not read**, so ordinary edits above a patch do not make a table stale; moving a patch
  to another file, or adding or removing one, does.
