# The tool manifest and the JSON envelope

`manifest` describes every command, its reports and their effects, for a program to read; every command's `--json` prints the
envelope described here.

## Read this first

- **Every command's `--json` prints the same shape** since 1.0.0. Read `report` for what the tool found and `data` for
  anything extra it has.
- **`effect` is declared by hand** beside each command's parser, and a test checks it names real reports. It says what a
  report is for, not what the code proves. A program should still refuse anything marked `owner-only`.
- **`rimworld-log` takes a file name for `--json`**, with `-` for standard output. Every other command takes the flag alone.

## Examples

```text
python -m phobos_modkit manifest           a table of the commands
python -m phobos_modkit manifest --json    the whole description, in the envelope's data
```

## Reports and options

<!-- generated: options manifest -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

Effect: reads only.

- It takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

### Adding a command

Add it to `python/phobos_modkit/commands.py`, and give its module a `MANIFEST` beside its parser:

```python
MANIFEST = {"game": "rimworld", "parser": _parser, "effect": READS,
            "reports": {"snapshot": {"effect": WRITES, "note": "writes the snapshot file you name"}}}
```

`tests/test_manifest.py` fails if a command has no manifest, an effect is unknown, or a report named there does not exist.
Name its doc in `config/command-docs.json` and run `python -m phobos_modkit command-docs --write`, which adds the doc's table of
reports and options ([command-docs](command-docs.md)); the gate fails until it is there.

## Outputs

### The envelope

```json
{"envelope": 1, "tool": "rimworld-save", "kit_version": "1.0.0", "report": {}, "data": {}}
```

| Field | What it holds |
| --- | --- |
| `envelope` | The shape's version |
| `tool` | The command that made it |
| `kit_version` | The kit that made it |
| `report` | The report: `format`, `title`, `facts` (1.48.0: short labelled values, each `label` and `value`, saying where it came from, such as the save it read; a program shows them as a strip, Markdown as one line), `lines`, `blocks` and `sections`. A block's `type` is `text`, `bullets`, `table` (with `values`, the number each cell sorts by, and from 1.152.0 `refs`), `code`, `chart`, `globe` or `findings` (1.152.0) |
| `data` | Anything else the tool offers; empty when it has nothing. `rimworld-save` and `rimworld-defs` give `index` and `built` (`rimworld-save` also `elements`, how many of each kind the index holds when it was built just now), `rimworld-log` gives every signature |

Redaction reaches every string in `report` and `data`.

**A chart block** (1.5.0) pictures numbers the report also states in a table or a line, so a program may draw it and a
reader without it loses nothing. Markdown shows it as text bars, or as a table when a category has several values.

| Field | What it holds |
| --- | --- |
| `kind` | `bar` (one bar per category, running sideways), `line` (along the categories in order) or, from 1.204.0, `flame` (below) |
| `title`, `description` | A name, and one sentence saying what it shows, for reading in place of the picture |
| `categories` | The labels along the category axis |
| `series` | Each has `label`, `role` and `values`: one number or null per category |
| `lines` | Reference lines across the value axis, such as thresholds: `label`, `value`, `role` |
| `unit`, `value_label`, `stacked` | The unit after each value (`%`, `ms`), what the value axis measures, and whether series stack |

A `role` says what a series means, never its colour: `accent`, `observed`, `comparison`, `risk`, `success` or `neutral`.
A program colours each role from its own theme.

**A flame graph** (1.204.0) is a chart of kind `flame`: call paths from a thread's start as stacked boxes, each as wide as the
time in it and in everything it called. Its `categories`, `series` and `lines` are empty, so an older program's chart reader
stays whole; `root` holds the tree. Each box has `label`, `value`, `role` (as above), and where they apply `ref` (a Ref, as for a
table row: a method with who owns it), `smaller` (true for the one box that gathers those too narrow to show apart) and
`children`, widest first. A box's children never add up to more than its `value`; the gap is time spent in the box itself.
Markdown shows the widest paths as an indented list, and the report lists the boxes in a table as well.

**Refs** (1.152.0) say what a table row or a finding is about, so a program can link it to its own pages without reading the
words. A table's `refs` hold one list per row (present only when the tool gave any): each ref has `column` (which cell it is
about), `kind`, `id`, and where known `of` and `of_kind` (who owns a method or a type: a mod's name and `mod`, or `game`,
`engine`, `runtime`, `library`) and `package` (a mod's package ID). A program ignores a kind it has no page for.

| `kind` | `id` is |
| --- | --- |
| `mod` | The mod's name as the tool knows it |
| `method` | `Namespace.Type.Method` |
| `type` | A type's full name |
| `thread` | The thread's name in the report |
| `recording` | A recording's ID |
| `signature` | A log message's group, as the log reader names it (1.153.0) |
| `thing` | A thing in a save, by its ID, such as `Human200` (1.155.0) |
| `place` | A part of a save, by its element path, such as `savegame/game/maps/li` (1.155.0) |
| `def` | A Def by its name, such as `Steel` (1.158.0) |
| `day` | `YYYY-MM-DD` |

**A findings block** (1.152.0) holds the few things that matter most, most important first, for a program to show before
anything else: `items`, each with `text` (one sentence), `role` (as for charts: `risk` for something to act on), `value` and
`unit` (the figure it was ranked by, or null) and `refs`. Markdown shows them as bullets. Every finding is also stated in a table
or a line of the report.

**A globe block** (1.7.0) is a planet of tiles a program can draw and explore; Markdown says what it holds in one line, and
the report's tables list what it shows. Arrays are objects of `dtype` (`u8`, `u16`, `i32`, `f32`), `count` and `data`
(little-endian bytes in base64).

| Field | What it holds |
| --- | --- |
| `title`, `description`, `tiles` | A name, one sentence, and the number of tiles |
| `positions` | `f32`: x, y, z of each tile's point on the unit sphere. y is up; longitude is atan2(x, -z) and latitude asin(y) of the mean of the tile's corners, as RimWorld reckons them |
| `ring_start`, `ring` | `i32`: each tile's neighbours, `ring[ring_start[t]:ring_start[t + 1]]`, in order round it, anticlockwise seen from outside. A tile's corners are the normalised sums of the tile and each pair of neighbours next to each other in its ring |
| `layers` | One value per tile each: `key`, `label`, `description`, `kind`, `values`, `categories` (`label`, `colour`, `description`; from 1.161.0 `water`, a sea or lake, and `texture`, the game's picture for it by the game's own path or `""`), `unit`, `scale`, `offset`, `precision`, `ramp`, `missing`, `missing_label`, `overlay`, `bands` (`label`, `low`, `high`) |
| `places` | `tile`, `label`, `kind`, `group` (which list it belongs in), `role` (as for charts), `detail`, `priority` (higher is labelled first); from 1.161.0 `colour` (`#rrggbb`, the map's own, such as its faction's, or `""`), `icon` (the game's icon by its own path, or `""`) and `icon_size` (1 is the game's usual size) |
| `lines` | Tile centre to tile centre: `key`, `label`, `description`, `style` (`river` or `road`), `pairs` (`i32`, two tiles a piece), `widths` (`u8`, 1 to 4), `names` and `kinds` (`u16`, an index into names); from 1.161.0 `styles`, one per name or none (below) |
| `tags` | Short notes, several per tile allowed: `key`, `label`, `names`, `tiles` (`i32`) and `tags` (`u16`, an index into names) |
| `labels` | Named regions where the game draws their names: `label`, `kind`, `position` (on the unit sphere) and `size` in tiles |
| `sprites` | (1.161.0) Pictures scattered over a categories layer's tiles, as a game scatters hills: `key`, `label`, `layer` (its key), `textures` and `nudge` (one per category: the game's path or `""`, and how far off the tile's centre it may sit, in tiles), `cells` (each texture is a sheet of cells x cells pictures, one chosen per tile), `size` (smallest and largest across, in tiles) and `seed` |
| `light` | (1.161.0) `sun` (a unit vector from the planet to the sun, or null for even light), `day_night` (whether the game shows the night side; a person may still turn it either way) and `surface` (a picture laid over all land at a large scale, by the game's path, or `""`), or null |
| `handedness` | (1.161.0) `left` when positions are a left-handed game's (as Unity's are): a right-handed drawing mirrors them, or the planet shows as its mirror image. `right` otherwise |
| `labels_shown` | (1.161.0) Whether the game shows region names, as the save says |
| `textures` | (1.162.0) The game's path of each picture the globe names, to a file on this PC that draws it (DDS or PNG), for those found |

**A line style** (1.161.0) draws a kind of line as the game does: ribbons from a tile's centre to the middle of each edge
it crosses, soft at their sides. `passes` (`colour`, `width`, `layer`) are drawn lowest `layer` first across every kind, so
a wide dark pass makes an outline; `width` is a half-width as a share of the edge crossed (0.5 fills it). Each point is
bent by noise of `bend_frequency` waves per planet radius and at most `bend` planet radii (`bend_squashed`: squeezed so it
never passes `bend`; else added as it comes). `pointed` narrows a line's end to a point; two kinds with different `group`
meeting in a tile never blend into one; `over_water: false` leaves water tiles undrawn.

Paths such as `World/Biomes/TemperateForest` are the game's own names for its pictures, never files: a program that wants
the pictures asks a tool that reads them from the person's own install.

A layer's `kind` is `categories` (each value indexes `categories`, whose `colour` is the map's own, such as a biome's look),
`measure` (shown value = raw x `scale` + `offset`, in `unit`, coloured by `ramp`: `temperature`, `rainfall`, `elevation`,
`sequential` or `pollution`) or `names` (each value indexes `categories`, shown as text and never as a colour). A raw value
equal to `missing` means nothing is there, and `missing_label` says why (`water`). An `overlay` layer is drawn over the
chosen view, clear where its raw value is 0 or missing. The first `categories` layer is the view to open with.

### The manifest

`data` holds `manifest` (the format's version) and `commands`. Each command has `name`, `summary`, `game` (null for core)
and `reports`. Each report has:

| Field | What it holds |
| --- | --- |
| `name` | The word after the command, or null when the command has no reports of its own |
| `help` | One line on what it does |
| `effect` | One of the effects below |
| `when` | The flag that brings the effect on; null when it always applies |
| `note` | Anything else a caller should know, or null |
| `question` | The report as a person would ask for it, or null |
| `surface` | What the report mostly is, when a program should give it a page of its own: `globe` (1.7.0), `textures` (1.21.0), `changes` (1.24.0), `timeline` and `settings` (1.30.0), `connections` (1.33.0), `log` (1.35.0), `patch-targets` (1.37.1), `memory-watch` (1.47.0), `other-code` and `updates` (1.49.0; rimworld-archive's `snapshot` joins `updates` in 1.51.0), `mod-list` (1.72.0), `repo-status` (1.89.0), `feeds` (1.90.0), `definitions` (1.140.0: rimworld-defs' `who`, `show` and `patched`, one definition looked up by name), `performance` (1.152.0: rimworld-perf's `record`, `report`, `list`, `callers`, `mod`, `compare`, `trend` and `reindex`, for D'thorga Companion's Performance page), `save` (1.155.0: rimworld-save's `schema`, `search`, `find` and `thing`, from 1.158.0 `mods` and from 1.159.0 `diff`, for its Save explorer), `search` (1.214.0: the game-free `search`, for D'thorga Companion's Search page; from 1.394.0 `record-search` and `private-search` too), `plans` (1.290.0: rimworld-save's `plans`, plans of attack and what each side knows, for D'thorga Companion's Plans page), `works` (1.347.0: rimworld-save's `works`, what is built in stages and what wears), `known` (1.394.0: what two records say together about one thing), or null |
| `waits` | The name, under the report's JSON `data`, of the count of what waits on the person, when the report has one: `waiting` on `rimworld-save checks` (1.129.0), so D'thorga Companion shows it beside its Reports page and on Home; else null |
| `scope` | `machine` when the report reads this PC as a whole, not one repository, so a program may offer it beside any game's own reports with no repository named: `crash-dump`, `windows-dumps` and `zeroed` (1.139.0); else null |
| `options` | `name`, `positional`, `kind` (`flag`, `integer`, `number` or `text`), `required`, `repeatable`, `choices`, `default`, `metavar` (1.106.0: the placeholder its usage shows, such as `KEY=VALUE`, or null) and `help`, read from the command's own parser |
| `exclusive` | Groups of options that cannot be used together |

| Effect | Meaning |
| --- | --- |
| `reads` | Reads only. It may keep derived data in the kit's cache |
| `reads-online` | Also reads public pages, slowly and with a cache |
| `writes` | Changes files outside the kit's cache |
| `runs` | Builds and runs a repository's own code |
| `owner-press` | A program may run it only on the person's own press and yes, in a window they see (1.98.0: the Workshop uploader, for D'thorga Companion's Publish page). Never an agent, a test or CI |
| `owner-only` | Only the owner runs it, in their own console. Never a program or an agent |

### Progress

A program that wants to show progress sets `PHOBOS_MODKIT_PROGRESS=1` and reads the command's standard error line by line while it
runs (1.24.0). Each progress line is one JSON object; every other line of standard error is the command's own, as before. Standard
output is untouched: the envelope arrives whole at the end.

```json
{"progress": 1, "label": "Building PhobosFramework", "step": 3, "of": 23}
{"progress": 1, "label": "Reading the save"}
{"progress": 1, "detail": "  copied 412 files"}
{"progress": 1, "holder": 4120, "detail": "waited 6 s for another run to finish"}
```

| Field | What it holds |
| --- | --- |
| `label` | What is being done now, in words a person can read. A line without one keeps the last label |
| `step`, `of` | How far along, when the command can count its work (`step` from 1). Without them the work cannot be counted: show that it is working, not how far |
| `detail` | A line of the work's own output, as a second, quieter status |
| `holder` | While the run waits for another to let go of a lock (1.309.0): that run's process number, every few seconds, then `null` once the wait is over. A program can then tell a run that waits from one that is stuck, and which run is in the way. `null` throughout when the lock names no process |

A command adds progress with `phobos_modkit.progress.Progress(environ)`, called like a function. **A repository's own command can
speak the same lines**: `installs build` and `install` run it with the variable set, pass its progress lines on, and turn its
ordinary output lines into details (`progress.run_streaming`).

## Limits

- A table's `values` give the number each cell sorts by, read from its text: `null` for every cell in a column that isn't all numbers
  in one unit. A table's cells themselves stay as written.
- Most commands report nothing while they work. Those that do (installs, rimworld-textures, rimworld-save, changes) write
  progress lines to standard error only when asked: see [Progress](#progress).
- The manifest describes the kit. A game repository's own scripts are not in it.
