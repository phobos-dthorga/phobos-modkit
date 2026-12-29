# trade-stock: which of a repository's goods a trader can sell, and who should

**Read this first.** It reads a repository's data files and, where the game is installed, the game's own, and changes nothing. It
answers two questions about every good a repository's mods add: can any trader sell it, and does the repository's table say who
should, or why nobody does? A repository opts in by writing `config/trade-stock.json`; without one, the command says so and fails.

    python -m phobos_modkit trade-stock check --root REPO    fails on a good with no row, a seller that cannot stock it, or a row for nothing
    python -m phobos_modkit trade-stock list --root REPO     every good: what the table says, who can stock it, and what waits

## Why

Whether a trader can sell an item is decided far from the item, in the game's trader kinds and their stock lists, so an item can
ship with nobody able to sell it and nobody noticing. In phobos-rimworld on 14 Dec 2026 the owner asked for the mods' goods to be sold
by traders across the world, as a regular part of making each item; only a handful were stocked on purpose. The rule that followed:
**every item a player could buy says who sells it, or why nobody does, when it is made**. This command keeps that rule as a check.

## The table

`config/trade-stock.json` in the repository:

| Key | What it holds |
| --- | --- |
| `game` | The game whose adapter finds the goods and reads the traders: `rimworld` |
| `description` | One line shown under the report's title |
| `mods`, `version` | For RimWorld: the glob of the repository's mod folders (default `mods/*`) and the game version read |
| `traderMods` | Another author's mods whose traders the table may name (1.359.0): each mod's ID, and the trader kinds of its that rows name ([below](#another-authors-traders)) |
| `entries` | One row per good, by its name (a RimWorld `defName`) |

Each row holds exactly one of:

| Form | Means | Fails when |
| --- | --- | --- |
| `"sellers": ["Orbital_BulkGoods"]` | These trader kinds sell it | The game cannot let a trader sell it, or a named kind cannot stock it |
| `"nobody": "a story item"` | No trader sells it, and why | Some trader kind can stock it after all |
| `"undecided": true` | Not decided yet | Never: it is listed as waiting |

and may carry a `note`. A good with no row fails, and so does a row naming a good found nowhere. Where the game is not installed (a
CI runner) only the rows are checked, and the report says so. **`"requireTech": true`** at the top of the table fails, with the game
read, every good not sold by nobody that names no tech level (1.251.0; a good with none passes every trader's tech limit).

What a trader kind *can* stock is not what one carries on a given visit: the game draws each visit's stock at random from it.

## RimWorld

A good is a ThingDef of the repository's mods that is not abstract and is an item (`category` Item) or a building that packs up (a
`minifiedDef`). The game's Defs and its DLCs' are read with the repository's, the repository's patches are applied and inheritance
is followed, as at load. Each TraderKindDef's stock generators are matched as the game matches them:

| Stock generator | Holds a good when |
| --- | --- |
| `StockGenerator_SingleDef`, `StockGenerator_MultiDef` | It names the good (`thingDef`, `thingDefs`) |
| `StockGenerator_Tag`, `StockGenerator_MarketValue` | Its `tradeTag` is among the good's `tradeTags` |
| `StockGenerator_Category` | Its `categoryDef` is one of the good's `thingCategories` or above one |

each skipping its `excludedThingDefs` and `excludedCategories`, and a good whose `techLevel` is above its `maxTechLevelGenerate`.
Buy-only generators (`StockGenerator_Buy*`) never sell; the rest (animals, slaves, techprints, tomes) hold no ThingDef of ours. A
trader sells a good only with `tradeability` All or Buyable (All when unwritten). **Other mods' trader kinds are read only for the mods
the table names**, so any other promise holds for the game's own traders and the repository's.

**A good with no `techLevel` passes every trader's tech limit, tribal ones included**: the game compares the field as written and
fills in none (RimWorld 1.7). The list's Tech column shows it, beside Groups (`thingCategories`) and Tags (`tradeTags`).

## Another author's traders

A repository that adds stock lines to another mod's traders says so in the table, and may then name those traders in its rows:

```json
"traderMods": { "cjessop.hardburnoverhaul": ["HB_Station_Shipyard"] }
```

- **Where that mod is installed**, every trader kind of its is read with the game's: its Defs for the game version read, with the
  repository's own patches applied. Its own patches are not read. A row that says nobody sells a good fails if one of them can stock
  it, and a kind listed here that the mod no longer has fails too, so an update of theirs is noticed.
- **Where it is not**, a row naming one of the listed kinds is taken on its word, and the report says so. A CI runner and a player's
  machine without the mod pass what a machine with it has shown.

The mods are looked for in the game's own Mods folder and its Workshop folder (`--mods-folder`, else found as the game's folder is).

## A next game

Only an adapter, `games/<game>/trade_stock.py` with `game_folder` and `read` returning a `trade_stock.Reading`, and `mods_folder` where its
players' mods lie apart from the game: Project Zomboid's
would read loot and trader distributions, Kenshi's its traders' inventories.

## Reports and options

<!-- generated: options trade-stock -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `check` | Every good against the table, for a gate. Fails on a good with no row, a seller that cannot stock it, or a row for nothing. | reads only |
| `list` | Every good, who sells it, who can, and what waits for a decision. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository (default: the current folder) |  |
| `--config VALUE` | all | the table (default: config/trade-stock.json in the repository) |  |
| `--game VALUE` | all | the game's folder (else its environment variable, the settings file, Steam's default) |  |
| `--mods-folder VALUE` | all | where the game's downloaded mods lie, for the mods the table's traderMods names (else found as the game's folder is) |  |
| `--settings VALUE` | all | a JSON settings file with the game's path |  |
| `--no-game` | all | read only the repository, as where the game is not installed |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- A path left out is looked for in the order [settings](settings.md) explains: an environment variable, the repository's own settings file, the central settings file, then the default.
- [Common options](common-options.md) explains `--root`, `--game`, `--config`, `--settings`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
