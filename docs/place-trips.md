# place-trips: whether a place put away comes back as it went

A game that puts places away to save time (a room closed into a saved list, a map resting, a camp asleep) must bring each back exactly
as it went: every thing in its cell, with its stack, hit points and quality, and nothing lost or doubled. This command checks that,
for any game. Asked for by phobos-rimworld (the strategic submarine's hub, "What it changes elsewhere": "a round-trip check and a
replay for any game whose places can be put to sleep"; rooms that close RL8, places that sleep PS11), 16 Dec 2026.

## Read this first

- **It only reads**: prints and snapshots a game wrote, and RimWorld's saves through the save index (frozen copies). Nothing here
  starts a game; `game-runs` does that, on a copy of a save (below).
- **Three questions, three reports.** `compare` is one round trip. `runs` is many (the hundred-times run). `history` follows places
  through a series of saves of one game, oldest first.
- **`compare` and `runs` exit 1 when anything differs**, and `history` when it finds a fault, so a runner can chain on them.
- **The comparison is the one D'thorga Framework makes in the game** (`RoomRoundTripRule`, phobos-rimworld), so a game run and the
  tools never disagree on what counts as a change. The tests hold the same cases.
- **A thing not seen after its room opened is worth a look, not a fault**: it may have been eaten or used. A thing that left while
  the place stayed away, a thing in two places, and a count that disagrees with what was written are faults.

## A print

What a place holds at one moment, as JSON, format 1:

```json
{"format": 1, "place": "cabins: cabin of Osprey", "trip": 3, "taken": "before", "tick": 120000,
 "things": [{"id": 4512, "def": "MealSimple", "cell": [2, 7], "turn": 0, "stack": 4, "hitPoints": 50, "quality": -1, "person": false}],
 "layers": {"terrain": 731882, "zones": {"Stockpile 1": 12}}}
```

| Field | Means |
| --- | --- |
| `things` | Every thing the place holds. `id` matches things between prints (kept as text). A field the game adds of its own is compared as its kind is |
| `layers` | The place's own figures besides its things (a grid's sum, a zone's cell count, a component's saved text), each compared whole |
| `refused` | Instead of things: why the print could not be taken (a fire, a fight, a thing that may not be lifted) |

## What counts as a difference

| Change | When |
| --- | --- |
| missing | There before, not after |
| extra | There after, not before |
| changed | Its kind, stack, hit points, quality, whether a person, or a field of the game's own |
| moved | Only its cell or its turn |
| layer | A layer differs |

A run also compares **the first print with the last** (its drift), which catches a loss too small for one trip to show.

## A history

`place-trips history FILE` reads snapshots, one a save: `{"name", "tick", "places": [{"name", "kind", "state", "away", "since",
"held", "written"}], "seen": {id: count}}`. `seen` counts every copy of each held id anywhere in that save. A game's adapter writes
them; RimWorld's is `rimworld-save places --history PATTERN`, which reads each save matching the pattern (of the chosen save's
world), with where a place's record sits given as data in the repository's `config/place-trips.json`
([rimworld-save](rimworld-save.md), "places").

| Finding | Level | Means |
| --- | --- | --- |
| count | fault | A place away holds a different number than it wrote when it went |
| twice | fault | A held thing is also elsewhere in the same save |
| left | fault | Held in one save and not the next, though the place stayed away (the same `since`) |
| gone | fault | The place is gone from the next save, and its held things are nowhere |
| unseen | look | Held in one save; the place opened since, and the thing is not in the next save |

## Round trips in a game run

A `game-runs` kind with a save may list `trips`: `{"key": "cabins", "select": "cabin", "times": 100}` (times defaults to 100). The
tools write `trip KEY select=... times=N` into the run's request; the game puts each place away and brings it back that many times on
the copy of the save, printing it before and after each trip into `trips.jsonl`, each print's `place` starting with the key and a
colon. The tools judge them, and each changed trip, refused trip, drift, or select that found nothing is a finding of the run, which
holds the mod's commits and uploads as any finding does ([game-runs](game-runs.md)).

## A next game

A print and a snapshot are all the kit needs. A game writes prints from inside itself (its own run harness), and for a history gives
an adapter that reads its saves into snapshots, as `games/rimworld/save_places.py` does; Phobos Ostranauts would be first
(its ships far from the player are the same question), and nothing of it is read yet.

## Reports and options

<!-- generated: options place-trips -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `compare` | One round trip: a place's print before it was put away against its print after, thing by thing. | reads only |
| `runs` | A run of many round trips: each place's exact trips, the others' differences, the whole run's drift. | reads only |
| `history` | Places followed through a series of saves: their states, and every held thing. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `BEFORE` | `compare` | the print before, a JSON file |  |
| `AFTER` | `compare` | the print after, a JSON file |  |
| `--top N` | all | rows per table (default 12) | `12` |
| `PATH` | `runs` | the run's prints: a file of one JSON a line, or a folder of \*.json |  |
| `PATH` | `history` | the snapshots, a JSON file (a game's adapter writes them; RimWorld's is rimworld-save places) |  |
| `--ticks-per-day N` | `history` | the game's ticks in a day, to show time away in days |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- [Common options](common-options.md) explains `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
