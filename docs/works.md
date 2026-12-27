# Works in stages: how far each is, and what one really costs

Some things a game's mods build take a season: a hull on the blocks, a power station out on the world map. Two reports read them:

- **`rimworld-save works`**: where each work in one save is up to and the one thing it waits for, and what wears and is due a refit.
- **`bills`**: what a work really costs, every stage's goods opened down to raw goods and days at each bench.

First built for phobos-rimworld's strategic submarine (its `docs/development/strategic-submarine-yard.md`, YD30; slice sub-yd-s8,
1.347.0), for any game whose mods build in stages.

## Read this first

- **One file names the works for both**: the repository's `config/works.json`. A work left out of it is in neither report.
- **`bills` is sums, never a measurement.** It adds up the repository's own figures; how long people really take is not known.
- **Goods made by the game's own recipes, or bought, count as raw.** Steel and components are where the opening stops.
- **`works` reads what stands now.** What a stage takes comes from the repository's data as it is today, not as it was when the save
  was written.
- **A look is worth checking, never a fault.** A state the game's own rules say is impossible is a repository's save check
  ([checks](checks.md)).
- **It only reads**, from a frozen copy of the save, as every save report does.

## Examples

```text
python -m phobos_modkit bills list --root REPO                        every work, with its days at the site and at the benches
python -m phobos_modkit bills tree --root REPO --work "a great hull"  one work opened up
python -m phobos_modkit bills tree --root REPO --people 6             how long six people take, sharing it all evenly
python -m phobos_modkit rimworld-save works                           the newest save, with config/works.json here
python -m phobos_modkit rimworld-save works --save PG5 --works FILE   one save, another repository's file
```

**Which file `works` reads**: the one named with `--works`; else `config/works.json` in the current folder; else that file in every
RimWorld repository on the owner's games list. `bills` reads the one under `--root`.

## Reports and options

<!-- generated: options bills -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | Each work built in stages: its work at the site and at the benches, and its slowest bench. | reads only |
| `tree` | One work opened up: its stages, benches, made goods, raw goods and the tree itself. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository (default: the current folder) |  |
| `--works VALUE` | all | the works file (default: config/works.json in the repository) |  |
| `--people N` | all | how many people share the work, for the calendar days (default 10) | `10` |
| `--work VALUE` | `tree` | which work, by part of its name or its ID; \* and ? are wildcards (not needed when there is one) |  |
| `--top N` | `tree` | rows shown in the lists of goods (default 40) | `40` |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

`rimworld-save works` is in [rimworld-save](rimworld-save.md)'s table.

## The works file

```json
{"schemaVersion": 1, "game": "rimworld", "benchWorkPerDay": 30000, "goodNames": {"Steel": "steel"},
 "defs": {"folders": ["mods"], "with": ["Author.LibraryWhoseDefsWeBuildOn"]},
 "works": [{"id": "blocks", "defs": "ThingDef", "stages": "modExtensions/li/stages/li",
            "then": {"path": "modExtensions/li/becomes", "work": "afloat"},
            "save": {"select": {"class": "Example.Building_Staged"}, "done": "Ex_Done", "share": "Ex_Share", "brought": "Ex_Brought"}},
           {"id": "afloat", "name": "her last stages", "defs": "Example.HullDef", "stages": "comps/li/stages/li",
            "before": "comps/li/stagesBefore",
            "save": {"select": {"class": "Example.Hull"}, "when": "Ex_Building", "done": "Ex_YardDone", "share": "Ex_YardShare",
                     "brought": "Ex_YardBrought"}}],
 "bills": {"types": ["Example.StageBillDef"], "supplies": ["Example.SupplyDef"]},
 "wear": [{"select": {"class": "Example.Hull"}, "values": "Ex_Values", "systems": "Example.SystemDef"}]}
```

| Field | What it holds |
| --- | --- |
| `game` | The adapter that reads the rest |
| `defs` | The folders to read (`mods` when left out), and installed mods whose abstract bases ours build on |
| `benchWorkPerDay` | How much bench work one person does in a day |
| `goodNames` | Names for goods of the game's own, which the repository does not define |
| `works[].stages` | Where in a Def its list of stages is. `stageFields` renames a stage's `name`, `days` and `cost` (`label`, `personDays`, `cost`) |
| `works[].then` | The work this one goes on to once built, so the two are one cost: where the Def names it, and which work |
| `works[].before` | Where a Def says how many stages stood before these, so the numbers a person sees run on |
| `works[].billed` | `false` when its stages take no goods by role |
| `works[].save` | What holds it (`select`, as a save check selects things, or `world` by `def` and `class`), a key that must be true (`when`), and the keys it keeps: `done`, `share`, `brought`, and `paid` where a stage's goods go all at once |
| `bills` | The Def types that add goods to a stage by role, and those that say which of our items fills a role |
| `wear` | Things that wear: where their quantities are saved, and the Def type whose quantities show wear and say what mends them |

## The snapshots

Both cores are game-free. An adapter hands over one of these, format 1; the shapes are written out in full at the top of
`python/phobos_modkit/works.py` and `python/phobos_modkit/bill_tree.py`.

| Snapshot | Holds |
| --- | --- |
| Works | `works` (each with its stages, how many stand, how much of the next is worked, what was brought), `wear` (each thing's worn parts, where a refit is due, what it takes), `goods` (names), `notes` |
| Bills | `works` (each with its stages' days and goods), `goods` (each made good's bench, days a batch, batch size and goods), `notes` |

**A next game needs** an adapter for each: `games/<game>/bill_tree.py` with `read(root, config)`, which `bills` finds by the file's
`game`, and a report over its own saves that calls `works.report(snapshot)`. The works file's fields are what an adapter reads, so a
game whose data is not XML may give `stages` a meaning of its own.

## Outputs

- **`works`**: each work with its stage, goods, share, days left and what it waits for; what each still takes; what stands finished;
  what wears, nearest its refit first; what is worth a look. Under `data`: `snapshot`, `works` (`waits` is `goods`, `builders` or
  `nothing`), `looks` (`what` is `no-stages`, `done`, `share`, `worked-early`, `too-much`, `same-spot` or `worn`) and `counts`. Its surface is
  `works`, for a page of its own in a program such as D'thorga Companion.
- **`bills tree`**: stages, benches, made goods, raw goods, and the tree. Goods are counted in whole batches over the whole work.

## Limits

- A role another installed mod fills in the game is counted as the repository's own part.
- A good with several recipes is opened by the first; a good that needs itself is left raw, and said so.
- Work speeds, skills and failures are left out: a day is the repository's figure for one person.
