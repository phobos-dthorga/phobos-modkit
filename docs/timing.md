# Timing: a cost line for each section a game's own timing measured

A game mod can time its own work while dev mode is on and write the totals to the game's log when the player asks. This command
reads those blocks back as a table: each section's cost a tick, a call and for one thing. Built on 20 Dec 2026 for phobos-rimworld's
slice ms-s6, a cost line for each kind of machine, on the owner's answers by card ("A kind word", "One dev-action click", "Timing in
your play, and one recording").

## Read this first

- **It only reads the log.** Nothing attaches to the game; the game itself did the timing, with dev mode on.
- **The newest block is shown**; `--all` shows every block in the log, newest first. A game's log starts again each time the game
  starts, so a block is lost once the game restarts twice (RimWorld keeps one previous log, `Player-prev.log`: `--log` reads it).
- **Each section is inclusive**: real time from its start to its end, with everything inside it and any wait. A section timed inside
  another counts in both, so the sum of all sections may count some work twice; the report says so.
- **Without "over N ticks" in the block's first line there is no figure a tick**, only totals and calls.
- **`--budget MS`** marks every section over that many ms a tick, and the sum. Without it no section is marked.
- Kept apart from [Phobos Scope](https://github.com/phobos-dthorga/phobos-scope), which records inside a game and analyses its own
  captures: this reads plain text a mod already writes, as the log tools do.

## The block

```text
Timing over 15000 ticks (dev mode on while the work ran):
machine look / chipper: 12.345 ms over 60 calls, average 205.7 us, worst 400.0 us
power-net ledger: 1.200 ms over 60 calls, average 20.0 us, worst 55.0 us
Counted: machine look / chipper = 2; power-net ledger = 1
```

- **The first line** may follow a prefix on its line (`[D'thorga Framework] Timing over ...`). "over N ticks" may be left out.
- **A section line**: its label, then the total in ms, the calls, the average and worst call in µs, in that shape.
- **"Counted"** (optional): how many things each section ran for, by label, separated by `;`. A section with a count also reads as
  the cost of one thing.
- **Any other line** after the sections is kept and shown as it is (a mod's own summary). The block ends at a blank line, or at the
  stack a game's log prints after a message (a line such as `Verse.Log:Message (string)`).

## Where the log is

`--log PATH` reads any file. `--game-log rimworld` reads RimWorld's `Player.log` from its logs folder (the same setting the log tools use,
`rimworldLogsPath`). A next game adds a row to `LOG_GAMES` in `games/__init__.py`, with a `log_file(environ=)` in its adapter.

## Reports and options

<!-- generated: options timing -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `read` | The newest timing block in a log, a cost line for each section. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--log VALUE` | all | the log to read |  |
| `--game-log GAME` | all | read the game's own log, where the kit knows it (rimworld) |  |
| `--all` | all | every block in the log, newest first |  |
| `--budget N` | all | mark sections, and the sum, over this many ms a tick |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--json` and `--no-redact`, which many commands share.
- Only one of `--log`, `--game-log` at a time.
<!-- end generated -->

## Outputs

Add `--json` for the envelope: `data.log` is the file read, and `data.blocks` holds each block shown, with `line` (its first line in
the log), `ticks` (or null), `others` (the other lines kept) and `sections`, each with `label`, `totalMs`, `calls`, `averageUs`,
`worstUs`, `count` (or null), `msPerTick` (or null) and `over` (whether it is over the budget given).
