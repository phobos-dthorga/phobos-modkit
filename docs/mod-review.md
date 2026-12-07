# mod-review: which mods are new, switched or updated since I last looked, and is each one safe?

One command for the review the owner asks for every few days: what changed among a game's mods since the last accepted review, and
what each one would add to the list's problems. A person reads its Markdown; D'thorga Companion's mod-review plugin reads its JSON.

## Read this first

- **It only reads the game.** It never changes a mod list, subscribes or switches a mod. `accept --apply` writes one file, the
  review's baseline, in the kit's cache.
- **Before the first `accept --apply` there is no baseline.** The review then counts as new every mod the mod-list memory first saw on
  or after `--since` (default: the last 7 days), and **cannot tell what was switched on or off**. A date cannot split a day: a mod first
  seen on the day a list was kept counts as new from that day.
- **An off mod is judged as if it were switched on**, at the end of the list; an on mod against the list without it. Only the
  problems it adds are shown: its needs, load order and incompatibilities from its own files, and with `--known` the known problems the
  kit's feeds name.
- **`--ours PREFIX` lists your own mods apart**, unjudged, so the review is about other authors' mods.
- **`--harmony` reads each mod's code, switched-off mods too**: its Harmony patches, and every method it patches that one of yours
  patches too, prefixes that may skip the original first. It needs the game's code reader (RimWorld's: the .NET SDK the first time,
  to build the kit's reader). A prefix that may skip is a lead to read, not a fault: it skips only when it returns false.
- **Comments are not read here**: `steam-workshop report` reads them, paced at about 8 s each. `--online` makes one call to Steam's
  public Workshop API for each item's title, update time and whether it still exists.

## Examples

```text
python -m phobos_modkit mod-review review --name RimWorld --ours phobosdthorga.    what changed since the last accepted review
python -m phobos_modkit mod-review review --name RimWorld --since 2026-11-24        every mod first seen since a date
python -m phobos_modkit mod-review review --name RimWorld --ours phobosdthorga. --harmony   also the methods each patches that ours do
python -m phobos_modkit mod-review accept --name RimWorld                           what accepting would write
python -m phobos_modkit mod-review accept --name RimWorld --apply                   the review is read: move the baseline to now
python -m phobos_modkit mod-review baseline --name RimWorld                         what the last accepted review saw
```

## Reports and options

<!-- generated: options mod-review -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `review` | The mods new, switched or updated since the last review, and each one's health. | reads public pages online, with `--online` |
| `baseline` | What the last accepted review saw. | reads only |
| `accept` | The review is read: move the baseline to now (writes only with `--apply`). Writes only the review's baseline file in the kit's cache (mod-review/\<game>.json). | writes, with `--apply` |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--since VALUE` | `review` | count as new every mod first seen on or after this date (YYYY-MM-DD), instead of the accepted baseline |  |
| `--online` | `review` | also ask Steam's public Workshop API about each item (no account) |  |
| `--ours PREFIX` | `review` | ids starting with this are your own mods: listed apart, not judged (repeatable) |  |
| `--harmony` | `review` | also read each mod's code for its Harmony patches, and the methods yours patch too (needs the .NET SDK the first time; the game's code reader, where it has one) |  |
| `--known` | `review` | also judge the known problems the kit's feeds last gave (no network) |  |
| `--name VALUE` | all | the game, by name or id (RimWorld, project-zomboid). Required. |  |
| `--data VALUE` | all | the game's own data folder, where the tools would not find it |  |
| `--settings VALUE` | all | a JSON settings file with the games' paths |  |
| `--list KEY` | `review`, `accept` | the list that counts as switched on (default: the game's first, RimWorld's active mods) |  |
| `--apply` | `accept` | write the baseline; without it, say what would be written |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--settings`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

- The game's mod-list adapter (`mod-list games` lists them): every mod on this PC from its own files, the game's list of active mods
  (`--list KEY` picks another, as `mod-list lists` names them), and Steam's own record of the game's Workshop items for each item's
  update time, where the adapter reads one (RimWorld today).
- The mod-list memory (`modListPath`): when each mod was first seen. Every review refreshes it, as `mod-list check` does.
- The baseline: `mod-review/<game>.json` in the kit's cache folder (`modkitCachePath`).

## Outputs

A section per kind of change: new and switched on, new and switched off, switched on, switched off, updated on Steam, gone from this
PC. Each row has the mod, its id, Workshop number, when it was first seen, Steam's update time and its health. The JSON envelope's
`data` holds `changes` (each with `kind`, `id`, `name`, `workshop_id`, `on`, `first_seen`, `updated`, `was_updated`, `health` as
`mod-list check` gives problems, and `steam` with `--online`), `ours`, `counts`, `since`, `seeded` and `notes`.

## Effects

Reads the game's mod files, its list of active mods and Steam's record; refreshes the mod-list memory. `accept --apply` writes only the
baseline. `review --online` asks Steam's public Workshop API, without an account.

## Failures and exit codes

0: answered. 1: refused (a game whose mods the tools cannot read yet, or a `--list` the game does not have), with the reason. 2: a
mistake in the command line.

## Limits

- Def clashes and XML patches for switched-off mods, patched Defs by mod, tie-in hints and our by-name readers (the design's step 3
  remainder to step 6) are not in it yet: `rimworld-defs` answers them for switched-on mods.
- `--harmony` reads patches the reader can see in the metadata: a target worked out at run time is counted but never shared.
- **A next game** needs only its mod-list adapter. One with no record of Steam's update times reviews new and switched mods, but not
  updates. Project Zomboid's adapter has no such record yet.
