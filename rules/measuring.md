# Rules for tools that measure a game, in every Phobos and D'thorga repository

Read before building or changing anything that measures a running game: a meter, a timer, a profiler's hook, a counter, a watch,
or the report that shows their figures. The rules for every session are in [every-session.md](every-session.md); how this folder
works is in [README.md](README.md).

## A measuring tool states its own cost

- **A tool that measures a game states its own cost, and its report shows that cost apart** (owner, 22 Dec 2026, by card: "Yes, a
  shared rule"). Its record says what it puts into the game, how often that runs, and what it costs while it measures and while it
  does not. A report built from its figures shows the measuring's own cost on a line of its own, never inside a mod's or the
  game's share.
- **What only runs while measuring says so wherever its cost is shown.** A reader must never take the cost of being measured for
  the cost of play.
- **Say everything that switches it on.** A tool that starts measuring when something listens lists every listener: a short
  recording, and also a long watch that runs for hours of ordinary play.

## A sample that reaches everything

- **Where a tool times one turn in several, choose a figure that reaches every thing in turn** (agent's wording of what the first
  case showed, for the owner to revise). A game that does work in fixed turns (once every 250 ticks, once every 2,000) is sampled
  unevenly by a figure that shares a factor with those turns: the same things are timed every time and the rest never. A figure
  that shares none reaches them all.

## Why

The first record of this is phobos-rimworld's `docs/development/performance-savings.md`, "Round five: the recording of 22 Dec
2026". D'thorga Framework's per-map meter put a call before and after every thing's tick while a tool read its counter. It cost
about 2 ms a tick in every recording for six days, counted inside our own mods' share, and a long memory watch switched it on too.
Its record said it cost "nothing while no tool listens", which was true and left out the half that mattered. The same mistake can
be made in any game's meter or profiler.
