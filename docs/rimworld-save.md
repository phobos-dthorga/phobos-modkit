# rimworld-save: what a RimWorld save holds, from an index

`rimworld-save` answers questions about a RimWorld save (pawns, hediffs, where a thing is, what a map holds) from a SQLite index
instead of the 300 MB file.

## Read this first

- **Build the indexer once:** add `--build-indexer` to any command. It is a Rust program (Rust comes from
  [rustup](https://rustup.rs)), built into `%LOCALAPPDATA%\phobos-modkit\target` on Windows or
  `~/.cache/phobos-modkit/target` elsewhere, never into a repository that might be cloud-synced.
  `PHOBOS_MODKIT_BUILD` chooses another folder; a `cargo build --release` in this repository is found too.
- **The save is only ever read.** Each index is built by one run at a time (1.354.1), from a copy deleted straight afterwards, because the game
  may write the save while it is being read. If the save changes during the copy, the command says so; run it again.
- **Indexes hold data from your saves**, so they live under the system's temp folder by default, which cloud-sync
  tools usually leave alone. Choose another place with `--cache`, `PHOBOS_MODKIT_CACHE` or `modkitCachePath`.
- **Options go after the report's name**: `rimworld-save pawns --save PG1`, not `rimworld-save --save PG1 pawns`.
- **Patches and mods are not applied.** The index holds what the save file says, nothing more: a def's name, never
  its label, and a body part's index, never its name.
- **Grids name their Defs through the Def index** of the installed mods (see [the Def index](rimworld-defs.md)),
  built on first use. A save made with other mods may show some cells as `#number`; `--no-names` skips the mods.
- **`diff` compares by ID.** Things are matched by their ID and hediffs by their load ID, both kept for life; a
  thing destroyed and rebuilt is a different thing. World objects are matched by their ID too, and component values
  by component class, map and path; narrow the component sections with `--component`, as tick counters change in
  every save.
- **A mod's saved state is readable** through `components`: every value with text inside the game's, the world's
  and each map's components, with its path inside the component. **State a mod keeps on a thing** (a comp's values, a
  vehicle's systems) is read with `thing ID`: the index records where each thing sits in the save, and the report reads
  only those bytes, refusing once the save has been saved again since it was indexed. State kept in a Def or a file of
  the mod's own is not covered.
- **Sizes count each byte once** (1.225.0): `mods` gives each mod the bytes of the things nothing holds (a pawn's gear counts in
  the pawn), its kept state and its places on the world map, less any thing inside them; `parts` gives the save's named parts,
  each taking its bytes in the order `save-parts.json` lists them. **A building's storage filter counts in the building's
  size**, and is also said apart: on the owner's PG19 (367 MB, December 2026), 154 MB of it was VFE Factory's 767 conveyors'
  filters, each building saving its full list of allowed items.
- **`climate` works out past weather again, exactly** (1.227.0): a tile's day-to-day weather is seeded by the tile's number alone,
  so every day of a world's past can be recomputed. It reads the noise table from the installed game's own assembly (`--game`)
  and keeps no copy. **Not in it**: past world-wide conditions (a volcanic winter, toxic fallout), which a save does not keep.

## Examples

```text
python -m phobos_modkit rimworld-save                          summary of the newest save
python -m phobos_modkit rimworld-save pawns --faction player   the colony's pawns
python -m phobos_modkit rimworld-save things --def "Chunk*" --list
python -m phobos_modkit rimworld-save hediffs --pawn Abbeson
python -m phobos_modkit rimworld-save find ChunkA8061017       one thing and what holds it
python -m phobos_modkit rimworld-save thing VVE_Dirtbike30494987 --path "*Phobos*"   everything one thing saved
python -m phobos_modkit rimworld-save schema --under savegame/game/maps/li --depth 1
python -m phobos_modkit rimworld-save parts                          what fills the save, by size
python -m phobos_modkit rimworld-save parts --under savegame/game/maps/li/things   one part, a level deeper
python -m phobos_modkit rimworld-save mods --mod "Dubs Bad Hygiene"  one mod's kinds, by size
python -m phobos_modkit rimworld-save grid --map 0                   every grid layer of a map, counted
python -m phobos_modkit rimworld-save grid --kind gas --render       one layer, with a text picture
python -m phobos_modkit rimworld-save grid --at 137,266              every layer at one cell, and what stands there
python -m phobos_modkit rimworld-save world --faction "Ryūmon*"     one faction's settlements and sites
python -m phobos_modkit rimworld-save components --class "*RimPacts*" --path "defendMission/*"
python -m phobos_modkit rimworld-save planet --near "Red Brook"      pollution on the world map, patch by patch and around one place
python -m phobos_modkit rimworld-save planet --near 1234 --history   when it arrived, save by save
python -m phobos_modkit rimworld-save terrain --near "Red Brook"     how high the land stands, at your places and around one
python -m phobos_modkit rimworld-save climate --faction "Ryūmon*"    how crops would have grown at each town, quadrum by quadrum
python -m phobos_modkit rimworld-save diff Autosave-12               what changed since an earlier save
python -m phobos_modkit rimworld-save diff PG2 --component "*RimPacts*"   the same, one mod's state only
python -m phobos_modkit rimworld-save mood                           where the colony's mood suffers, and who may break
python -m phobos_modkit rimworld-save mood --pawn Annie              one pawn's remembered events and needs
python -m phobos_modkit rimworld-save checks --checks config/checks.json   a repository's rules over the save
python -m phobos_modkit rimworld-save places --history "PG*"          closed rooms and resting places followed save by save
python -m phobos_modkit rimworld-save plans                          plans of attack afoot, and what each side knows
python -m phobos_modkit rimworld-save works                          what is built in stages, what it waits for, what wears
python -m phobos_modkit rimworld-save lists                          which lists a repository's mods keep, and how many each holds
python -m phobos_modkit rimworld-save lists waits                    one of them, such as the letters that wait for something
python -m phobos_modkit rimworld-save sql "SELECT def, COUNT(*) FROM thing GROUP BY def"
```

## Reports and options

<!-- generated: options rimworld-save -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `summary` | Game, maps, where things are, the colony, commonest things. | reads only |
| `index` | Index the save again now and say what the index holds. | reads only |
| `schema` | Element paths in the save, with counts. | reads only |
| `things` | Things by def, or a list of them. | reads only |
| `pawns` | Pawns with their faction, place and health. | reads only |
| `hediffs` | Hediffs by def, or one pawn's. | reads only |
| `mods` | What each mod has in the save, and what removing it would lose. | reads only |
| `parts` | What fills the save, by size: its named parts and its paths a level at a time. | reads only |
| `search` | Anything whose ID, kind or name matches: things, people and animals, kinds, places on the world map, parts of the save. | reads only |
| `find` | A thing by its ID, with what holds it. | reads only |
| `thing` | One thing's saved data in full: every value its comps and mods wrote, read from the save. | reads only |
| `world` | World objects: settlements, sites, caravans, by faction. | reads only |
| `components` | The game's, world's and maps' components (mods' saved state) and the values inside them. | reads only |
| `grid` | A map's grids: terrain, roofs, gas, fog, snow, pollution, deep resources. | reads only |
| `planet` | Pollution on the world map: patch by patch, around a place, against another save, or across saves. | reads only |
| `terrain` | How high the land stands and how rough it is: across the world, at your places and around one. | reads only |
| `climate` | How the game's ordinary crop would have grown at each place on the world map, quadrum by quadrum since the game began: in the temperatures its tile really had, against the season's alone. Reads the installed game's assembly for its noise table. | reads only |
| `atlas` | The whole world map for a program to draw: biomes, climate, terrain, pollution, places, roads and rivers. | reads only |
| `mood` | Where the colony's mood suffers: who may break, what hurts and helps most, low needs and addictions. | reads only |
| `diff` | What changed between this save and another. | reads only |
| `checks` | A repository's save checks run over the save: states its rules say should never be. | reads only |
| `places` | Places a repository puts away (closed rooms, resting places) followed through a series of saves: their states, and every thing they held. | reads only |
| `plans` | Plans of attack a repository's mods keep, afoot and lately ended, and what each side knows: since when, how and how sure. | reads only |
| `works` | What a repository's mods build in stages: each one's stage, its goods and what it waits for, and what wears and waits for a refit. | reads only |
| `lists` | Any list a repository's mods keep, as a table: which there are, or one by name. | reads only |
| `sql` | Any read-only SQL query over the index. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--save VALUE` | all | a save's name (PG2) or path (default: the newest save) |  |
| `--saves VALUE` | all | the Saves folder (else RIMWORLD_SAVES_PATH, the settings file, the default) |  |
| `--index VALUE` | all | read this index file directly; no save needed |  |
| `--cache VALUE` | all | where indexes are kept (else PHOBOS_MODKIT_CACHE, settings, the temp folder) |  |
| `--indexer VALUE` | all | the xml-index program (else PHOBOS_XML_INDEX, this kit's release build) |  |
| `--build-indexer` | all | build xml-index with cargo first |  |
| `--rebuild` | all | index the save again even if the index is current |  |
| `--settings VALUE` | all | a JSON settings file with rimworldSavesPath and modkitCachePath |  |
| `--top N` | all | rows per table (default 30) | `30` |
| `--under VALUE` | `schema` | only paths below this one, e.g. savegame/game/maps/li |  |
| `--depth N` | `schema` | levels to show (default 3 from the root, 2 below `--under`) |  |
| `--def VALUE` | `things` | def name; \* and ? are wildcards |  |
| `--class VALUE` | `things` | thing class, e.g. Pawn or \*Building\* |  |
| `--map N` | `things` | map position (0 is the first map) |  |
| `--place VALUE` | `things` | map, world pawn, dead world pawn, mothballed world pawn, world object, elsewhere |  |
| `--held` | `things` | only things another holds |  |
| `--loose` | `things` | only things nothing holds |  |
| `--list` | `things` | one row per thing instead of counts by def |  |
| `--faction VALUE` | `pawns` | player, or a faction's name or def |  |
| `--name VALUE` | `pawns` | a pawn's name or ID |  |
| `--kind VALUE` | `pawns` | pawn kind or race def |  |
| `--place VALUE` | `pawns` | as for things |  |
| `--pawn VALUE` | `hediffs` | a pawn's name or ID |  |
| `--def VALUE` | `hediffs` | hediff def; \* and ? are wildcards |  |
| `--mod VALUE` | `mods` | one mod's kinds in full, by its name |  |
| `--game VALUE` | `mods`, `mood` | the RimWorld folder, for reading Defs |  |
| `--workshop VALUE` | `mods`, `mood` | the Workshop content folder, for reading Defs |  |
| `--config VALUE` | `mods`, `mood` | the folder holding ModsConfig.xml, for reading Defs |  |
| `--no-defs` | `mods` | read no Defs: nothing is put down to a mod |  |
| `--under VALUE` | `parts` | list the paths directly below this one (default: the first level with a choice, below savegame/game) |  |
| `TEXT` | `search` | words or an ID, e.g. Steel or Sophie; \* and ? are wildcards |  |
| `THING_ID` | `find` | e.g. ChunkA8061017; \* and ? are wildcards |  |
| `THING_ID` | `thing` | its ID, e.g. VVE_Dirtbike30494987 (find gives IDs) |  |
| `--path VALUE` | `thing` | only values whose path matches, e.g. \*Phobos\* or \*coolant\* |  |
| `--value VALUE` | `thing` | only values that match, e.g. Faction_12 |  |
| `--held` | `thing` | include the things it holds (crew, inventory, apparel) |  |
| `--game VALUE` | `thing` | the RimWorld folder, for its kind's name and mod |  |
| `--workshop VALUE` | `thing` | the Workshop content folder, for its kind's name and mod |  |
| `--config VALUE` | `thing` | the folder holding ModsConfig.xml, for its kind's name and mod |  |
| `--no-defs` | `thing` | read no Defs: its kind as saved, without its name or mod |  |
| `--def VALUE` | `world` | world object def or class, e.g. Settlement; \* and ? are wildcards |  |
| `--faction VALUE` | `world` | a faction's name or def |  |
| `--name VALUE` | `world` | a world object's name |  |
| `--id N` | `world` | one world object's values in full, by its ID |  |
| `--class VALUE` | `components` | component class, e.g. \*RimPacts\*; lists its values |  |
| `--path VALUE` | `components` | path inside the component, e.g. spectate/\* |  |
| `--value VALUE` | `components` | a value, e.g. Faction_12 |  |
| `--map N` | `components` | map position, for map components |  |
| `--map N` | `grid` | map position (default: the map the save was on) |  |
| `--kind VALUE` | `grid` | one layer in full. One of `deep resource`, `deep resource count`, `fog`, `foundation`, `gas`, `pollution`, `roof`, `snow`, `temporary-terrain`, `terrain`, `under-terrain`. |  |
| `--render` | `grid` | with `--kind`: a text picture of the layer, north up |  |
| `--gas VALUE` | `grid` | with `--kind` gas `--render`: one gas only. One of `blind smoke`, `deadlife dust`, `rot stink`, `toxic gas`. |  |
| `--columns N` | `grid` | width of the picture in characters (default 100) | `100` |
| `--at X,Z` | `grid` | every layer at one cell, and the things standing there |  |
| `--area X1,Z1,X2,Z2` | `grid` | count only cells inside this rectangle |  |
| `--game VALUE` | `grid` | the RimWorld folder, for naming terrain and roofs |  |
| `--workshop VALUE` | `grid`, `atlas` | the Workshop content folder, for naming |  |
| `--config VALUE` | `grid`, `atlas` | the folder holding ModsConfig.xml, for naming |  |
| `--no-names` | `grid` | show Defs as numbers; do not read the installed mods |  |
| `--near VALUE` | `planet` | a world object's name, or a tile number: rings of tiles around it |  |
| `--hops N` | `planet` | with `--near` or `--history`: tiles out from the place (default 8) | `8` |
| `--compare SAVE` | `planet` | what changed against another save, usually an earlier one |  |
| `--history PATTERN` | `planet` | with `--near`: every save of this world by in-game day, optionally only saves matching a pattern such as Autosave-\* |  |
| `--near VALUE` | `terrain` | a world object's name, or a tile number: the heights in rings of tiles around it |  |
| `--hops N` | `terrain` | with `--near`: tiles out from the place (default 8) | `8` |
| `--def VALUE` | `climate` | world object def or class (default Settlement); \* and ? are wildcards | `Settlement` |
| `--faction VALUE` | `climate` | only a faction's places, by its name or def |  |
| `--hour VALUE` | `climate` | the hour of play each day's one sample is taken at, 0 to 23 (default 12), or own: each place's own number, so places are spread over the day | `12` |
| `--days N` | `climate` | in the JSON, also each place's newest daily samples, this many: its temperatures and growth day by day (default none) | `0` |
| `--daily` | `climate` | in the JSON, also every day of every quadrum: the season's degrees and the real ones, a pair a day, so a rule that works by the day (a frost's harm) can be run over the whole past |  |
| `--game VALUE` | `climate` | the RimWorld folder: the day-to-day weather is worked out with the installed game's own noise table, read from its assembly |  |
| `--game VALUE` | `atlas` | the RimWorld folder, for naming modded biomes, roads and places |  |
| `--no-defs` | `atlas` | read no Defs: name only the game's own biomes, roads and rivers |  |
| `--who VALUE` | `mood` | whose mood: all (default), colonists, slaves or prisoners | `all` |
| `--pawn VALUE` | `mood` | one pawn's remembered events and needs, by name |  |
| `--patched-defs VALUE` | `mood` | the patched-Defs file a running game wrote (else RIMWORLD_PATCHED_DEFS, settings, where D'thorga Framework writes it); used when it exists |  |
| `--no-defs` | `mood` | read no Defs: mood levels and needs only |  |
| `--mood-file VALUE` | `mood` | the colony mood file a running game wrote at a save (else RIMWORLD_COLONY_MOOD, settings, where D'thorga Framework writes it); used when it matches the save |  |
| `--no-mood-file` | `mood` | ignore the colony mood file: the save alone |  |
| `OTHER` | `diff` | the save to compare with (a name or path), usually an earlier one |  |
| `--faction VALUE` | `diff` | whose pawns and hediffs to compare: player (default), any, or a faction's name or def | `player` |
| `--component VALUE` | `diff` | compare only components whose class matches, e.g. \*RimPacts\* |  |
| `--checks VALUE` | `checks` | the check file (default: config/checks.json here, else in RimWorld's repositories on the games list) |  |
| `--check VALUE` | `checks` | only checks whose id matches; \* and ? are wildcards |  |
| `--game VALUE` | `checks` | the RimWorld folder, for a factions check's Defs |  |
| `--workshop VALUE` | `checks` | the Workshop content folder, for a factions check's Defs |  |
| `--config VALUE` | `checks` | the folder holding ModsConfig.xml, for a factions check's Defs |  |
| `--no-defs` | `checks` | read no Defs: a factions check then cannot run, and says so |  |
| `--places VALUE` | `places` | the places file (default: config/place-trips.json here, else in RimWorld's repositories on the games list) |  |
| `--history PATTERN` | `places` | the saves to follow, by name with \* and ? (default every save of the chosen save's world) | `*` |
| `--operations VALUE` | `plans` | the operations file (default: config/operations.json here, else in RimWorld's repositories on the games list) |  |
| `--works VALUE` | `works` | the works file (default: config/works.json here, else in RimWorld's repositories on the games list) |  |
| `NAME` | `lists` | (optional) the list to show (default: which lists there are, and how many each holds) |  |
| `--lists VALUE` | `lists` | the lists file (default: config/save-lists.json here, else in RimWorld's repositories on the games list) |  |
| `QUERY` | `sql` | one read-only SQL statement, in quotes |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- A path left out is looked for in the order [settings](settings.md) explains: an environment variable, the repository's own settings file, the central settings file, then the default.
- [Common options](common-options.md) explains `--game`, `--workshop`, `--config`, `--settings`, `--cache`, `--top`, `--json` and `--no-redact`, which many commands share.
- Only one of `--held`, `--loose` at a time (`things`).
<!-- end generated -->

## Inputs

Filters ignore case; `*` and `?` are wildcards, and `_` is an ordinary character.

### How the grids are stored

Summarised in our own words from the RimWorld 1.7 game code (November 2026):

| Layer | Stored as |
| --- | --- |
| Terrain (top, under, foundation), roofs, deep resources | A 16-bit Def number per cell; 0 is none |
| Deep resource counts | A 16-bit count per cell |
| Gas | A 32-bit number per cell: blind smoke, toxic gas, rot stink and deadlife dust as one byte each (0 to 255), lowest first |
| Snow | A 16-bit fraction of full depth per cell |
| Fog, pollution | One bit per cell, lowest bit first |

Every grid is base64, of raw deflate when that is smaller (the element name then ends in "Deflate"); cells run row by
row from the south-west corner (index = z times width plus x). A Def's number is the game's StableStringHash of its
defName, modulo 65535; when two Defs of one type share a number, the later in defName order moves to the next free
one. That tie order is approximated, so names whose number moved are marked `(?)`. Terrain the game makes in code
(rough, hewn and smooth stone; carpets) is named through the Def index's game-made rows.

## Outputs

### What each report shows

| Report | What it shows | Its options |
| --- | --- | --- |
| `summary` (the default) | Version, scenario, days since the colony began, maps, where things are, the player's pawns by race, the commonest things | |
| `index` | Indexes the save again now, then the summary | |
| `schema` | Element paths in the save with how often each occurs, to find where something is saved. From 1.155.0 each row's path is a `place` ref and `data.paths` lists them, so a program can open the save a level at a time | `--under PATH`, `--depth N` |
| `mods` (1.158.0) | What each mod has in the save (things, people, animals and vehicles, health conditions, traits, memories, places on the world map, factions, and kept state matched to a mod by name), most first, with what removing it would lose, as far as the save shows; and the kinds no installed mod defines, **"not in your mods now"**: what a removed mod left behind. A kind counts for the mod that **first** defines it, not one that later changes it, in a Def file or, from 1.185.0, through a patch that adds it whole; a corpse, blueprint, frame or meat counts for its base kind's mod, and from 1.185.0 a techprint, psytrainer or neurotrainer for its research project's, psycast's or skill's; a kind a mod saves as its own kind of Def (a vehicle) is matched by name, and from 1.225.0 a kind an active mod makes in code by `made-in-code.json` (Hospitality's guest beds). On the owner's PG3 (9.5 million elements) the first run read the installed mods' Defs in about 80 s, later ones under 10 s. **From 1.225.0, sizes**: each mod's size, its share of the save and how much of it is storage filters, biggest first, and `data.mods[].bytes`, `share` and `filterBytes` for a program; with `--mod`, its kinds by size with the size of one, kept state by class, and how many of its things sit inside others. An index made before 1.225.0 reads without sizes and says to index again | `--mod NAME` (one mod's kinds in full), `--game`, `--workshop`, `--config`, `--no-defs` |
| `parts` (1.225.0) | What fills the save, by size: its named parts (storage filters, people off the map, things on the maps, kept state, history and the rest, from `save-parts.json`), each with its size, share, whose it is and what it is, and "Everything else"; then the save a level at a time, from the first level with a choice (below `savegame/game`) or `--under`. Every row's path is a `place` ref, and `data.total` and `data.under` say the whole and the level shown. Works for any XML save through the game-free `xml_parts` | `--under PATH` |
| `search TEXT` (1.155.0) | Anything whose ID, kind or name matches: people and animals by name, things by ID (with what holds each), kinds of thing with how many, places on the world map, and parts of the save by element path. Without a wildcard the words may be anywhere in a name. Each row's thing or part is a ref, for D'thorga Companion's Save explorer | |
| `things` | Things counted by def, or listed one per row | `--def`, `--class`, `--map`, `--place`, `--held` or `--loose`, `--list` |
| `pawns` | Name, ID, race, kind, faction, place, map and position, age, health state, how many hediffs | `--faction` (`player` or a name), `--name`, `--kind`, `--place` |
| `hediffs` | Hediffs counted by def, or one pawn's in full with body part, severity, age and source | `--pawn`, `--def` |
| `find ID` | A thing by its ID, with every thing holding it out to the map or world; each a `thing` ref (1.155.0) | |
| `thing ID` | One thing's saved data in full, read from the save itself: every value its comps and mods wrote, with its path inside the thing. A dictionary shows as `name[key]`, list items as `li[0]`, `li[1]`, and `@Class` is the type a value was saved as. The things it holds (a vehicle's crew, a pawn's inventory and apparel) are listed and left out unless `--held`. Needs the save, so with `--index` name it with `--save` too. From 1.155.0 it names its kind as the installed mods label it and the mod that defines it (or "not in your mods now": what a removed mod left behind), lists what holds it out to the map or the world, and links each thing it holds | `--path`, `--value`, `--held`, `--game`, `--workshop`, `--config`, `--no-defs` |
| `world` | World objects counted by def and faction, listed with ID, name, faction and tile, or one object's values in full (an aircraft's flight path, a site's parts) | `--def`, `--faction`, `--name`, `--id` |
| `planet` | Pollution on the world map from the save's planet layer: by band, patches of touching tiles with what stands on or nearest each, rings of tiles around a place, what changed against another save, every save of the world by in-game day. Tile positions come from a rebuilt model of the planet; a world with less than full coverage is reported as such and its tiles are not placed | `--near` (a name or tile number), `--hops`, `--compare SAVE`, `--history [PATTERN]` |
| `terrain` | How high the land stands and how rough it is: land heights (tenths and median), hilliness by class with each class's median height, the player's places with their tile's height and hilliness, the height difference between neighbouring land tiles across the world (a step, not a slope: the tile's size is not in the save), and around a place its rings of tiles with their lowest, median and highest land and the steepest step within | `--near` (a name or tile number), `--hops` |
| `atlas` | The whole world map for a program to draw (a globe block): every surface tile's biome, elevation, temperature, rainfall, hills, swampiness, pollution and named region, with landscape features (caves, coast), settlements and other world objects grouped by how their faction stands with the player, roads, rivers and the game's region labels. Tables list biomes, places with their latitude and longitude, named regions, and roads and rivers. See [Atlas](#atlas) | `--game`, `--workshop`, `--config`, `--no-defs` |
| `components` | The game's, the world's and maps' components with how many values each holds, or the values inside them with their paths | `--class`, `--path`, `--value`, `--map` |
| `grid` | A map's layers counted: terrain, foundations (bridges and the like), temporary terrain (a flood, lava, thin ice: 1.347.0), roofs, each gas, fog, snow, pollution and deep resources; one layer in full with a text picture (north up); or every layer at one cell with the things standing there | `--map`, `--kind`, `--render`, `--gas`, `--columns`, `--at X,Z`, `--area X1,Z1,X2,Z2`, `--no-names` |
| `mood` | Where the colony's mood suffers: each pawn's mood against its break thresholds, the remembered events that cost the colony most and help it most, needs running low, and addictions and drug needs, with charts; `--pawn` gives one pawn's events and needs in full. See [Mood](#mood) for what a save cannot show | `--who` (`all`, `colonists`, `slaves`, `prisoners`), `--pawn`, `--patched-defs`, `--mood-file`, `--no-mood-file`, `--game`, `--workshop`, `--config`, `--no-defs` |
| `diff OTHER` | What changed since another save, opening (1.159.0) on a few sentences (who arrived and left, things that came and went, health gained and healed), with each pawn a `thing` ref and each kind a `def` ref: counts, things that appeared and went by def, stacks that grew or shrank, pawns that moved, arrived or left, pawns' hediffs gained, lost, worse or better, world objects that changed faction, appeared or went, and component values that changed and lists that grew or shrank | `--faction` (`player` by default, `any`, or a faction), `--component` |
| `checks` | A repository's save checks run over the save: rules written as data saying what should never be, each with what breaks it. The file, its language and RimWorld's own kinds (NaN and infinity; references to things the save does not hold): [checks](checks.md) | `--checks FILE` (default `config/checks.json`), `--check ID` |
| `places` | The places a repository puts away (closed rooms, resting places) followed through every save of the chosen save's world, oldest first: each place's states, and every thing it held, with the faults of [place-trips](place-trips.md)' history (a count that disagrees, a thing in two places, a thing that left while away, a place gone with its things) and what was not seen after opening. Where a place's record sits is the repository's `config/place-trips.json`. Each save is indexed once, about a minute the first time | `--places FILE`, `--history PATTERN` |
| `plans` | Plans of attack a repository's mods keep, afoot and lately ended, each with its stages by day, and what each side knows of the other: since when, by which way, how sure (1.290.0). Where they are saved is the repository's `config/operations.json`; the core is game-free: [plans](plans.md) | `--operations FILE` |
| `works` | What a repository's mods build in stages (a hull on the blocks, a power station), each with its stage, its goods, its work and the one thing it waits for; and what wears and is due a refit (1.347.0). Where they are saved is the repository's `config/works.json`; the core is game-free: [works](works.md) | `--works FILE` |
| `lists [NAME]` | Any list a repository's mods keep, as a table: which lists there are and how many each holds, or one by its name (1.353.0). A list is an entry of the repository's `config/save-lists.json`, never code: see [Lists](#lists) | `--lists FILE` |
| `sql QUERY` | Any query; the index is opened read-only, so nothing can change it | |

### Lists

`config/save-lists.json` names the lists a repository's mods keep in a save, so a new one is a few lines of data (1.353.0):

```json
{"schemaVersion": 1,
 "lists": {
   "waits": {
     "question": "Which letters wait for something, and since when?",
     "select": {"component": "Example.GameComponent_Mail", "list": "Mail_Affairs"},
     "where": {"AffairStage": ["Waits", "True"]},
     "defaults": {"AffairStage": "None"},
     "columns": [{"label": "Letter", "read": "AffairKind"},
                 {"label": "Home", "read": "AffairHome", "as": "reference"},
                 {"label": "Waits since", "read": "AffairSince", "as": "world-tick"}]}}}
```

- `select` names a component's class and the list in it, as a [save check](checks.md) does. `read`, and each key of `where` and `defaults`,
  is a path inside an item.
- `where` keeps the items whose value is one of those given. **RimWorld leaves out a value equal to its default**, so `defaults` says what a
  missing one is.
- `as` is `text` (the default), `reference` (a faction or a world object, shown by its name), `game-tick` (counted from the game's start) or
  `world-tick` (from the world's clock, as a letter's date is); both ticks are shown as days ago.
- `--json` gives every row under `data.lists.NAME.rows`, uncut by `--top`.

A report with rules of its own (`plans`, `works`, `places`) keeps its own file.

### Mood

**A save holds only half of a pawn's mood.** The game saves remembered thoughts (a death, a meal off the floor, a
party) and leaves out situational ones (bedroom and dining room, pain, hunger, cold, darkness, traits, precepts, a drug's
high), which it works out while it runs. So `mood` counts the remembered events exactly and gives the rest as one
figure, "everything else": the pawn's mood minus its remembered events. Summed over the colony it says how much the
unsaved half costs, without naming it.

| Part | Where it comes from |
| --- | --- |
| Who | Pawns on a map with a mood: the player's own (colonists), the player's slaves, and the player's prisoners |
| Mood | The Mood need's saved level. **The game leaves a level of 0 out of the save**, so a missing level is 0, not unknown |
| A remembered event's mood | Its ThoughtDef stage's `baseMoodEffect`, times the saved strength, plus the saved offset; fading where the Def says so. Repeats of one event count once at full weight, then each at 0.75 (or the Def's own multiplier) of the one before |
| Break thresholds | The `MentalBreakThreshold` stat's base value, moved by the pawn's traits; major is 4/7 of minor, extreme 1/7 |
| Defs | The patched-Defs file where one exists (by default where D'thorga Framework writes it, beside the Config folder), else the installed mods' Defs as written |

These rules were read from the 1.7 game code and are summarised in `python/phobos_modkit/games/rimworld/mood.py`.
**Left out, and said so in the report:** a thought's stat multipliers and its own rules; cancelling by hediffs, genes,
precepts and tales (trait cancelling is applied); threshold changes from anything but traits; the difficulty's mood
offset. The low-need line at 30% is our choice, not the game's.

**The colony mood file names the other half**. phobos-rimworld's D'thorga Framework (0.64.0 and later, its setting
"Write a colony mood file at each save") writes `PhobosSnapshots/ColonyMood.xml` beside the Config folder at every save: each
colonist's, slave's and prisoner's thought groups as the game added them up, situational ones included, with each pawn's break
thresholds from the game's own mental breaker. The file names the tick count and world seed it was written at, and `mood` uses
it **only when both match the save it reads**; then every thought, its kind (remembered or situational) and every threshold
come from the game, and the rules above are not needed. A file from another save is said and set aside. Name another file with
`--mood-file`, `RIMWORLD_COLONY_MOOD` or `rimworldColonyMoodPath`; ignore it with `--no-mood-file`.

**Advice** (owner's choice of 10 November 2026). "Where to start" lists the costliest causes a player can do something
about, with a suggestion for each; one pawn's report and the needs table carry advice too. The suggestions are ours, written from
how the game behaves, keyed by Def name in `python/phobos_modkit/games/rimworld/mood-advice.json` (wildcards allowed, every name
checked against a 1.7 install), and the report always labels them as advice. A cause only time removes (a death) has advice but
stays out of "Where to start".

### Atlas

**The planet sits as the game's does.** The game builds its world from an icosahedron of twelve points and twenty triangles,
subdivides it, and never rotates it (`IcosahedronGenerator`, `PlanetLayer.InitializeLayer`, read from the 1.7 code on 10
November 2026). `planet.py` rebuilds the same shape, so tile numbers, neighbours, longitude and latitude match the game's: a
tile's outline joins the centres of the triangles it makes with its neighbours, and its longitude and latitude come from the
mean of those corners, as `PlanetLayer.LongLatOf` reckons them. On the owner's world, ice sheet averages 75.5 degrees from the
equator and tropical rainforest 4.4, as climate says they should.

| Layer | As the game saves it | As the atlas gives it |
| --- | --- | --- |
| Biome | The BiomeDef's short hash | A category with a colour from `atlas-palette.json`, or from its tiles' climate when the palette does not know it |
| Elevation | Metres + 8192 | Metres; seas and lakes show their depth |
| Temperature | (degrees C + 300) x 10 | Degrees C, the year's average |
| Rainfall | mm a year | mm a year; water tiles carry none |
| Hills | The Hilliness enum | Flat to impassable; water tiles carry none |
| Swampiness | 0 to 1 as 0 to 255 | Percent; water tiles carry none |
| Pollution | 0 to 1 as 0 to 65535 | Percent, an overlay, with the game's four bands |
| Region | The WorldFeature's ID | Its name, as text only |
| Roads, rivers | The lower tile, the other's place in its neighbour list, the Def's short hash | Lines between tile centres, 1 to 4 wide by Def (`atlas-palette.json`) |
| Mutators | Tile and TileMutatorDef short hash | Tags, such as Caves or Coast, named only when the Defs are read |

**How the game draws it** (1.161.0), read from the 1.7 code (`WorldDrawLayer_Rivers`, `_Roads`, `_Paths`, `_Hills`,
`_Terrain`, `ExpandableWorldObjectsUtility`, `GenCelestial`) and carried in the globe block for a program to draw the same way:

| Part | From |
| --- | --- |
| Water and textures | A biome is water when the palette's `water_biomes` names it (the game draws Ocean and Lake as sea); its `texture` is its BiomeDef's |
| River styles | The RiverDef's `widthOnWorld` (a border pass that wide, the river's own pass 0.2 narrower), the game's river colour (73, 82, 100), and its Perlin bend (0.6 per unit, 0.1 units, on a planet of radius 100). The border's colour is ours |
| Road styles | The RoadDef's `worldRenderSteps`, each a `RoadWorldLayerDef` with its `order` and `color`, its `distortionFrequency` and `distortionIntensity` (squeezed noise) and its `worldTransitionGroup`; not drawn in water. Modded layers, such as railways, come the same way |
| Place icons | Far out, the game shows a settlement as its faction's icon (`factionIconPath`) and anything else by its WorldObjectDef's `expandingIconTexture`, in the Def's `expandingIconColor` or else its faction's colour (a player's caravan in the game's caravan yellow), 30 px times `expandingIconDrawSize`. A faction's colour is its saved `color`, else the point `colorFromSpectrum` along its FactionDef's `colorSpectrum`. A Def with `expandingIcon` false has no icon |
| Hills | One picture per hilly tile from `World/Hills/*`, a 2 x 2 sheet, 0.9 to 1.1 tiles across, nudged up to 0.37 (small hills), 0.2 (large), 0.08 (mountains, impassable) of a tile; placed by our own generator seeded from the world seed, so the same each time but not where the game puts them |
| Light | The sun where `GenCelestial` puts it at the save's absolute tick (at longitude 0's time: day and year from 60,000-tick days and 60-day years), and whether the world view's day and night setting is on (`playSettings`); `World/WorldMacro` laid over all land |

Without the Defs, the palette holds the game's own values for its rivers and roads (`river_widths`, `road_layers`,
`road_styles`), so they are still styled.

**The game's pictures** (1.162.0): every picture the globe names (biome textures, hill sheets, `World/WorldMacro`, place
icons) is looked for as the game looks, the last-loaded mod first: a mod's loose files under `Textures` in its load folders,
then each DLC's and the base game's `Assets.zip`, as Waylith (the engine the owner's game runs on) packs them. A packed
texture is often stored with its BC7 blocks reordered (`.split`); `game_art.py` puts them back and writes an ordinary DDS into
the kit's cache (`game-art`), once per packed file. The globe's `textures` names the file for each path found; a picture not
found is listed under "What the atlas could not show". On the owner's install all 44 the world names were found (30 Nov 2026).
A Unity install keeps the base game's pictures in Unity's own files, which are not read: there only mods' pictures are found.
Nothing is found with `--no-defs`, since the mod list comes from the Def index.

A short hash is the game's `StableStringHash` of the Def name, modulo 65535, moved past 0 and past hashes earlier Defs of the
same type took in name order. **Names need the Defs**: the installed mods' Def index names modded biomes, roads, mutators and
world objects; without it (`--no-defs`, or no install found) only the names in the palette are known, and a hash nothing
matches is shown as an unknown biome and counted in the report. The palette's colours and widths are agent-authored (10
November 2026) for the owner to revise; they are our own choices, not the game's art.

Places are the save's world objects on the surface: grouped as the player's own (any `Player*` faction), allies, neutral,
hostile, or no faction, by the relation each faction holds with the player (a relation the save leaves out is neutral, the
game's default). A world generated with less than full planet coverage renumbers its tiles and is refused, as by `planet`.

On the owner's PG5 (590,492 tiles, 525 places, 287 named regions) the report takes about 1.1 s once the save is indexed, and
its JSON is about 45 MB, most of it the tile positions and rings.

### What the index holds

| Table or view | Rows |
| --- | --- |
| `game` | The save's version, ticks, starting year, scenario, play time and world seed |
| `mods` (view of `mod_id`, `mod_name`, `mod_steam_id`) | The save's mod list, in load order |
| `faction` | Every faction's load ID, def and name; things name it as `Faction_<load ID>` |
| `faction_relation` | How each faction stands with each other one: the other faction, kind and goodwill (left out at the defaults, Neutral and 0) |
| `map` | Each map's position, generator, size and world object |
| `thing` | Every thing on a map, held by another thing, or a world pawn: def, ID, class, stuff, stack, hit points, quality, forbidden, map, position, faction, the thing holding it |
| `pawn` | The pawn part of a thing (same `id`): kind, gender, name parts, health state, biological age, backstories |
| `hediff`, `trait`, `skill` | Each belongs to a pawn by its `id` |
| `need`, `memory` | Each pawn's needs (def and level; a missing level is 0, which the game leaves out) and remembered thoughts (def, age, stage, mood power and offset, the other pawn, the precept) |
| `thing_place` (view) | For each thing, the outermost thing holding it, whether it is held, its place and map |
| `pawn_view` (view) | Pawns with display name, race, faction name, place, map, position and age in years |
| `map_grid` | Each map's grids as the save holds them (base64 text), with the grid's element and owner |
| `planet_grid` | The surface layer's per-tile arrays as the save holds them (base64 text): biome, elevation, hills, temperature, rainfall, swampiness, feature, pollution, roads, rivers and mutators |
| `world_feature` | Named regions of the world map: def, ID, name, where the game draws the name, its size in tiles, and the planet layer |
| `world_object` | Every world object (settlements, sites, caravans, destroyed settlements): def, class, ID, tile, faction, name, and from 1.225.0 where it starts and ends in the save |
| `world_object_value`, `world_object_value_view` (view) | Every value with text inside a world object, with its path inside the object (about 70,000 on the owner's save) |
| `component`, `component_value` | The game's, the world's and each map's components (class, position, map, and from 1.225.0 where each starts and ends), and every value with text inside one (its tag, place among same-named siblings and text); `element_path` gives its full path |
| `storage_filter` (1.225.0) | Every storage filter (a building's, a stockpile's, a storage group's): the thing holding it, when a thing does, and where it starts and ends |
| `world_object_view`, `component_view` (views) | World objects with their faction's name and def; component values with the component's class, scope, map and the path inside the component |
| `element_path` | Every element path in the save, how often it occurs and, from 1.225.0, how many bytes its elements take (a path's bytes hold its children's) |
| `meta` | The source save's name, size and time, the schema's hash, the indexer's version |

The schema is `python/phobos_modkit/games/rimworld/save-schema.toml`. Adding a table or column there is all it
takes to index more; changing the file makes older indexes rebuild on their next use.

## Limits

- Checked against RimWorld 1.7.5000 saves (November 2026).

### How fast

Measured on 7 Nov 2026, on the owner's high-end PC. The first question indexes a frozen copy of the save in about a second and
a half; later questions take well under a second until the save changes.

| Step | Time |
| --- | --- |
| Index PG2 (308 MB, 8.2 million elements; 84,608 things, 990 pawns, 9,110 hediffs) | 1.4 s, plus about 1 s to copy |
| Any report afterwards | about 0.6 s, mostly starting Python |
| Decode all ten grids of a 325 by 325 map | 0.02 s |
| `diff` of two indexed saves, two in-game days apart | about 4 s |
| Index PG3 (365 to 420 MB, 11.3 million elements, with 1.08 million component values; 8 Nov 2026) | 3.5 s |
| `diff` with `--component` of two such saves | about 6 s |
| The same save read once by Python's own XML reader, for comparison | 7.6 s |
