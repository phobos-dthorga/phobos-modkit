# Fixtures

Every file here is written by hand. None is cut from a real save, log or mod, and every mod, path and name in
them is made up.

## Plugins for D'thorga Companion

`plugins/manifests.json` is one made-up `plugin.json` and changes to it, each with whether the result may be used. The kit's checker and
the Companion's own reader are both held to it, so a rule of the format is changed here and on both sides in one go.

## The line for the PC's heavy run

`claims-line/rules.js` is the design mock-up's own order of who goes next, in JavaScript. `test_claims_line.py` runs it and `claims_line.py`
over the same random lines, answer for answer, so a change of the order is made in both.

## RimWorld logs

| File | Layout | How faithful |
| --- | --- | --- |
| `rimworld/player-1.7.log` | 1.7 | Line shapes follow logs written by RimWorld 1.7.5000 (November 2026): the header, timestamps and padded levels, the two kinds of stack line, Harmony patch lines, XML Extensions' bracketed header and the save-loaded mod list. The "TempJob allocation" wording is taken from a note made in October 2026, not from a log at hand. |
| `rimworld/player-1.7-resumed.log` | 1.7 | The game's message limit reached twice: turned back on 18 ms after the first, and not after the second, while the game closes. The game's two lines follow RimWorld 1.7.5000 (December 2026); the rest is made up. |
| `rimworld/player-prev-1.7.log` | 1.7 | A shorter previous run, for comparisons. |
| `rimworld/player-1.6.log` | 1.6 | Unity's usual player-log layout as we understand it. **Not checked against a real 1.6 log.** |

## A made-up mod assembly

`dotnet/PatchFixture/` is C# source the assembly reader's tests build (into the kit's build folder) and then read; the pure-Python
metadata reader's tests (`test_dotnet_metadata.py`) read the same build for its types, fields and enums. Its
`HarmonyLib` is a stand-in with only the names Harmony's documentation publishes (the patch attributes, `Harmony.Patch`,
`HarmonyMethod`, `AccessTools`), no code of Harmony's. It holds one of each patch form the reader handles: a class target
with a bool prefix and a priority, a getter, an overload with a generic argument type, marked patch methods, a
TargetMethod, two `harmony.Patch` calls (one through `AccessTools.TypeByName`), and a look-alike that is not a patch.

## RimWorld save

`rimworld/Example.rws` follows the element paths of RimWorld 1.7.5000 saves (from 1.225.0, a storage filter on the chunk and a
stockpile zone with one, in the shape the game saves them; a chunk has none in the game): a colony map with things, a pawn with
hediffs, traits, skills, inventory and apparel, a mod's saved dictionary and list on it (in the shape of a
comp's `<keys>` and `<values>`), needs and remembered thoughts (its Food need has no level, as the game
leaves out a level of 0), a corpse holding a pawn, world pawns alive and dead, factions and
mods. Its 8 by 8 map has grids encoded the game's way (base64 of raw deflate, or plain for pollution's `arr`) from
these values, cells numbered z * 8 + x:

| Grid | Values |
| --- | --- |
| terrain | Soil in cells 0 to 31, Sand in 32 to 63 (as their short hashes, 34465 and 21158) |
| roofs | RoofConstructed (5133) where x is 0 or 1, else none |
| gas | toxic gas 128 at (3, 3); blind smoke 255 at (4, 4) |
| fog | every cell with z of 6 or 7 |
| snow | half depth (32768) at (0, 0) |
| pollution | cell 5, that is (5, 0) |
| deep resources | Steel (33787), count 300, at cell 10, that is (2, 1) |

Its world has a surface pollution layer for a planet of three subdivisions (272 tiles, 16-bit values, base64 of raw
deflate): tile 120 at 10% (6554, under Example Home), tile 130 at 100% (65535, under Raider Camp) and tile 7,
a neighbour of tile 130, at 50% (32768).

The same layer holds the atlas's layers, all base64 of raw deflate as the game writes them. Biomes: tiles 0 to 99
Ocean, 100 to 199 TemperateForest, 200 to 271 IceSheet, and tile 150 Example_ModBiome, a made-up Def the palette does
not know. Elevation is tile x 10 - 500 m (+8192 as saved), temperature 20 - tile / 10 degrees C (+300, x 10 as saved),
rainfall tile x 5 mm, hilliness tile mod 6, swampiness tile mod 256 (of 255). Features: tiles 0 to 99 lie in Example
Ocean (uniqueID 7) and 100 to 119 in Example Isle (8), both in the world's features list with draw centres. One
DirtRoad piece runs from tile 120 to 154 and one River piece from 130 to 168, each named by the other tile's position
in tile 120's or 130's neighbour list, in the game's order. Tile 120 carries one mutator, Caves, by its short hash. Faction 1 (the player) and Faction 2 (the raiders) are hostile; Faction 3,
Example Traders, leaves its relation to the player at the defaults (neutral).

## RimWorld performance recordings

| File | Follows | How faithful |
| --- | --- | --- |
| `rimworld/perf/main-loop.speedscope.json` | dotnet-trace 10.0.750501's speedscope export: evented profiles per thread, frames named `module!Namespace.Type.Method(arguments)`, the `CPU_TIME` and `UNMANAGED_CODE_TIME` leaf markers, the process and thread frames at the root, and a Harmony-rewritten method as `dynamicClass.DMD<Type::Method>` | Shapes checked against a trace of a small program of our own (November 2026), not of the game. The game's method names come from RimWorld 1.7's main loop; the timings are made up to give round answers. |
| `tests/nettrace_builder.py` (made in the test, not kept) | A `.nettrace` file in format V5 as .NET 5 to 10 write it (PerfView's `EventPipeFormat.md`): header, metadata, stack and event blocks with compressed headers, sequence points; the runtime's method and module rundown, ContentionStart (version 2) and ContentionStop (version 1), GCAllocationTick (version 4) | Layouts checked on 28 November 2026 against a trace of a small lock-taking program of our own on .NET 10, recorded with the providers rimworld-perf asks for. Addresses, names and times are made up, laid over the same made-up game loop as the speedscope fixture. |
| `rimworld/perf/counters.json` | dotnet-counters 10.0.750501's JSON: an `Events` list of timestamped counters with the runtime's meter names and units, and D'thorga Framework's `DThorga.RimWorld` meter (ticks and frames as rates, the worst frame, speed, pawns, maps) | Names checked against the same program's counters; the meter's names are its source's (phobos-rimworld's `GameMeter`), not yet seen in a real file; values made up. |

## Steam

`steam/details.json` and `steam/comments-render.json` follow the shapes of Steam's GetPublishedFileDetails response
and comment-render endpoint (7 November 2026), with made-up items, people and comments. In the comments, the first
is by the item's uploader (account 101, the creator's SteamID64 less 76561197960265728). The first two items carry
made-up BBCode descriptions. `steam/collection.json` follows GetCollectionDetails (9 November 2026): one collection
of the three items, listed out of order with sortorder values, and one collection Steam does not return (result 9).

`dotnet/HeapFixture/` is a small program the heap reader's tests build, start and read while it runs (Windows only): twelve
colonists in a static list, each with text, numbers, an enum, a struct and links; a dictionary of two stocks; two squads, one with
members, an array of numbers, a set of text and an array of structs, one empty (for the values request, 1.120.0); and twenty orphans
nothing holds, made after the last collection, so a snapshot finds them as garbage. Its names are made up.

`dotnet/ConnectionsFixture/` is C# source the connections tool's tests build and read: a base class with a virtual method and
its override, a property, a lambda and an iterator (whose calls count as their method's), a field, and calls into .NET's own
library (left out of the connections).

`dotnet/NamesFixture/` is two C# projects the names reader's tests read from source, never built: `Core` declares a class with a
constant, a property and a method with a comment above it; `Mod` refers to `Core` and names them, with a parameter, a local and a
property of .NET's own `string`. Its names are made up.

`dotnet/PreviewFixture/` is a game, an engine and a mod in miniature (1.342.0), written by hand for `tests/test_screen_preview.py`. The game
and engine hold empty shapes under the assembly names RimWorld uses: a few the stand-ins have, and a few with made-up names that the tool
must write blank, some to be used as the interfaces they declare (1.350.1). No file of a game is in it.

`dotnet/OddFixture/` is odd but valid C# (1.309.0), written by hand for `tests/test_odd_csharp.py`: generic classes built on their plain
namesakes and the other way about, types built on themselves, nested namesakes, partial types that call each other, and strings,
brackets and directives that a reader of text can lose its place in. Every reader of C# must read it to the end within a time limit.
**When a reader trips over a new shape, add the smallest example of it there.**

## Workshop gallery fixtures

`tests/test_steam_publish_gallery.py` writes its own one-pixel PNG from PNG chunk and zlib format knowledge, and makes gallery
rows with invented item numbers and URLs. The large-image conversion stand-in emits only a JPEG signature to exercise byte
budgets; it does not represent decoded image quality. No fixture contacts Steam or carries a game screenshot.
