# Rules for a library several mods share, in every Phobos and D'thorga repository

Read before writing new code for a mod in a game whose mods share a library (RimWorld's D'thorga Framework, Project Zomboid's
PhobosLib, Ostranauts' Framework), before putting anything into such a library, and before starting one. The rules for every
session are in [every-session.md](every-session.md); how this folder works is in [README.md](README.md).

## A mod's own code lives in that mod

- **A shared library takes only what two of our mods use today; a mod's own code lives in that mod** (owner, 28 Dec 2026, for
  phobos-rimworld: "The Framework mod has become the dumping ground for all new code in general and we need to change that. We
  need to take advantage of the uniqueness of each individual mods' own traits"; for every game the same day, by card: "Yes, every
  repository"). A shared library is loaded for every player of every mod that needs it, so everything in it is paid for by the
  player who wanted one small mod.
- **New code starts in the mod it is for.** "It could be generic" is not a reason for the library.
- **It moves to the library when a second mod of ours uses it, in the change that adds that second use**, and not before. **A mod
  that needs another mod is not a second user**: what only those two use belongs to the one the other needs.
- **What every player pays for needs a reason of its own.** Code in the library that the game runs for every player, used or not
  (something it makes for every game or map, a class run at start-up, a patch to the game's own code, a handler for one of its
  events), is listed in the repository with why every mod needs it and what it costs when unused.
- **When in doubt, put it in the mod.** Moving code up later is the cheap direction. Each repository says beside its own rule what
  a move must keep so that no save breaks (in RimWorld, a class's namespace and name).
- **Where a check can hold it, the gate does**: it refuses a file new to the library that one mod alone uses, and names the mod the
  file belongs in. A game without the check says what it would need, below.

**This is about code a player's game loads.** Tools, checks and Companion pages are written game-free from the first, under
[every game from the start](every-session.md#every-game-from-the-start): nobody's game pays for them. (Where the line falls is the
agent's reading of 28 Dec 2026, for the owner to revise.)

## What each game has, and what the next would need

The rule is game-free. The check is not yet: it must read who uses each file of the library, and that reading is of one game's
language and data.

| Game | The shared library | The check | What it still needs |
| --- | --- | --- | --- |
| RimWorld | D'thorga Framework's core | phobos-rimworld's `scripts/framework-homes.py`, its gate's "framework homes" step. It reads C# and RimWorld's XML | Nothing |
| Project Zomboid | PhobosLib | None yet | A reader of Lua: which mod's files call each of PhobosLib's functions. Written when that game is next worked on |
| Ostranauts | Its Framework | None yet | A reader of its C# and of the data files its mods ship. Written when that game is next worked on |

- **A game not in the table gives its own reader the same way**, when it is next worked on and has a library its mods share
  (Farming Simulator 25's PhobosLib is one).
- **The game-free half of RimWorld's check moves to this kit with the second game's reader** (the agent's plan, for the owner to
  revise): its table of homes, which gives each folder of the library a home and a reason and lists the files the library held
  when the rule began, a list that only shrinks; and what it refuses. Neither reads C#. The second game then gives only "who uses
  this file".
- **Until a game has its check, the rule is held by reading**: before adding to the library, search the game's mods for a second
  user, and name both in the commit.

## Why

In phobos-rimworld the rule of 8 Nov 2026 had been "when in doubt, put it in the core". In five weeks the core's rules grew from
90 files to 409, and the core to 1,110 files and 143,000 lines, all loaded for every player of any mod of ours. A player of one
small mod got, unasked, 34 game components, 10 world components and 24 map components made for every game, 92 patches to the
game's code and about 80 settings. What the moves save in time had not been measured when the rule was made; code that is not
loaded can do none of that. The record is phobos-rimworld's `docs/development/framework-homes.md`. The same pressure exists
wherever several mods share one library, and stating the rule before a library grows costs less than sorting it afterwards.
