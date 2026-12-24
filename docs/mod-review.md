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
- **`--defs` reads each mod's Defs and XML patches, switched-off mods too**, from a defs index of the active list plus every mod under
  review, built from **a copy of the list in the kit's cache** (`mod-review-defs/Config/ModsConfig.xml`, with its own index beside it):
  the game's own `ModsConfig.xml` is only read. It names the Defs each mod defines that one of yours defines too, and which one the game
  would load; its XML patches on your Defs, and yours on its; and how many Defs of mods before it it replaces. The first run reads every
  mod's Defs (about a minute on a large list); later runs reuse the index until the list or a mod changes.
- **With a patched-Defs file** (the running game's Defs as patched; `--dump`, default where the game's Def reader looks for it), each
  mod's row says how many of its Defs the game wrote: none means it was off then. It warns when the file is older than the newest mod
  under review.
- **`--repo ROOT` gives tie-in hints**: the topic tags of that repository's `config/mod-review.json` (`topics`, each with `defTypes`,
  `classes`, `words` and `harmony` word lists), the Def types and classes of yours a mod names (`ourNamespaces`, and Def types only
  your mods and it define), and whether your mods already name it in About.xml or LoadFolders.xml (**Already tied**). **A hint is a
  lead to read, never a verdict.** Harmony words match only with `--harmony` too.
- **With `--repo`, it reads the types your C# names by string** (Harmony targets, AccessTools lookups, `TypeByName` alone, and the
  repository's own lookups: `byName` in its `config/mod-review.json` names the file and key holding `sources` and `typeLookups`, or
  holds them itself). A mod whose assemblies define one of them is **tied by code**, so **Already tied** says yes without an About.xml.
  A mod with **its own type of the same short name** as one you read from another mod is a **namesake**: a framework that takes other
  mods' mechanics over at start-up shows that way (the first review's NF1 to NF3), and your by-name reader may no longer find what it
  looks for. A namesake you have checked goes under `namesakesChecked` (type: why), so it shows as checked and sorts last.
- **The patched-Defs file is written once the XML patches have run, before any C#**, so it shows a class an XML patch swapped (the
  section "Read by name, but gone from the Defs once XML patches ran"), never a swap made in C#: namesakes are the lead for those.
- **`record --out FILE --apply`** writes the review as a dated record skeleton (status line, read-this-first, the review's tables, then
  the sections a person writes: faults, tie-in candidates, questions, who chose what, sources). It refuses a file that exists.
- **Comments are not read here**: `steam-workshop report` reads them, paced at about 8 s each. `--online` makes one call to Steam's
  public Workshop API for each item's title, update time and whether it still exists.

## Examples

```text
python -m phobos_modkit mod-review review --name RimWorld --ours phobosdthorga.    what changed since the last accepted review
python -m phobos_modkit mod-review review --name RimWorld --since 2026-11-24        every mod first seen since a date
python -m phobos_modkit mod-review review --name RimWorld --ours phobosdthorga. --harmony   also the methods each patches that ours do
python -m phobos_modkit mod-review review --name RimWorld --ours phobosdthorga. --harmony --defs --repo ../phobos-rimworld
                                                                            also Def clashes, XML patches and tie-in hints
python -m phobos_modkit mod-review record --name RimWorld --ours phobosdthorga. --defs --repo ../phobos-rimworld --out ../phobos-rimworld/docs/development/new-mods-review-2026-12-14.md --apply
                                                                            the review as a record skeleton to finish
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
| `record` | The review as a dated record skeleton for a person to finish (writes only with `--apply`). Writes only the record file named with `--out`, and refuses one that exists. | writes, with `--apply` |
| `baseline` | What the last accepted review saw. | reads only |
| `accept` | The review is read: move the baseline to now (writes only with `--apply`). Writes only the review's baseline file in the kit's cache (mod-review/\<game>.json). | writes, with `--apply` |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--since VALUE` | `review`, `record` | count as new every mod first seen on or after this date (YYYY-MM-DD), instead of the accepted baseline |  |
| `--online` | `review`, `record` | also ask Steam's public Workshop API about each item (no account) |  |
| `--ours PREFIX` | `review`, `record` | ids starting with this are your own mods: listed apart, not judged (repeatable) |  |
| `--harmony` | `review`, `record` | also read each mod's code for its Harmony patches, and the methods yours patch too (needs the .NET SDK the first time; the game's code reader, where it has one) |  |
| `--defs` | `review`, `record` | also read the Defs and XML patches of the active list plus the mods under review, from a copy of the list in the kit's cache (the game's Def reader, where it has one) |  |
| `--repo ROOT` | `review`, `record` | with `--defs`: a repository whose config/mod-review.json names topic tags (`topics`), and whose mods say which mods are already tied in |  |
| `--dump FILE` | `review`, `record` | with `--defs`: the patched-Defs file the running game wrote (default: where the game's reader looks for it) |  |
| `--known` | `review`, `record` | also judge the known problems the kit's feeds last gave (no network) |  |
| `--name VALUE` | all | the game, by name or id (RimWorld, project-zomboid). Required. |  |
| `--data VALUE` | all | the game's own data folder, where the tools would not find it |  |
| `--settings VALUE` | all | a JSON settings file with the games' paths |  |
| `--list KEY` | `review`, `record`, `accept` | the list that counts as switched on (default: the game's first, RimWorld's active mods) |  |
| `--out FILE` | `record` | the record's file (refused when it exists). Required. |  |
| `--apply` | `record` | write the record; without it, say what would be written |  |
| `--apply` | `accept` | write the baseline; without it, say what would be written |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--settings`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

- The game's mod-list adapter (`mod-list games` lists them): every mod on this PC from its own files, the game's list of active mods
  (`--list KEY` picks another, as `mod-list lists` names them), and Steam's own record of the game's Workshop items for each item's
  update time, where the adapter reads one (RimWorld today).
- The mod-list memory (`modListPath`): when each mod was first seen. Every review refreshes it, as `mod-list check` does.
- The baseline: `mod-review/<game>.json` in the kit's cache folder (`modkitCachePath`). It keeps every copy of a mod, and an
  update counts only for the Workshop copy the game loads.

## Outputs

A section per kind of change: new and switched on, new and switched off, switched on, switched off, updated on Steam, gone from this
PC. Each row has the mod, its id, Workshop number, when it was first seen, Steam's update time and its health. The JSON envelope's
`data` holds `changes` (each with `kind`, `id`, `name`, `workshop_id`, `on`, `first_seen`, `updated`, `was_updated`, `health` as
`mod-list check` gives problems, `steam` with `--online`, `harmony` with `--harmony`, and `defs` with `--defs`: `defs`, `patches`,
`replaces`, `clashes` [{`type`, `def`, `ours`, `wins`}], `patchesOurs` and `oursPatch` [{`operation`, `xpath`, `def`, `ours`}],
`patched` {`defs`, `seen`} with a patched-Defs file, and with `--repo` `topics` [{`topic`, `why`}], `usesOurs`, `readsByName`
[{`type`, `members`, `where`}], `namesakes` [{`type`, `ours`, `handled`, `where`, `checked`}] and `tied`), `replaced` [{`type`,
`writtenBy`, `members`, `where`}], `ours`, `counts`, `since`, `seeded` and `notes`.

## Effects

Reads the game's mod files, its list of active mods and Steam's record; refreshes the mod-list memory. `accept --apply` writes only the
baseline. `review --online` asks Steam's public Workshop API, without an account.

## Failures and exit codes

0: answered. 1: refused (a game whose mods the tools cannot read yet, or a `--list` the game does not have), with the reason. 2: a
mistake in the command line.

## Limits

- Namesakes match by short name only, so a common name gives noisy leads; a mod's settings or entry class is never counted.
- A type looked up by a name put together at run time is not read (as in `rimworld-targets`).
- `--defs` finds an XML patch's Defs by the names in its xpath; a patch that picks Defs another way (by a field, by a parent) is
  counted for the mod but not matched to yours. Topic words match as parts of names, case-blind, so a short word gives noisy leads.
- `--harmony` reads patches the reader can see in the metadata: a target worked out at run time is counted but never shared.
- **A next game** needs only its mod-list adapter; `--harmony` and `--defs` need its own `games/<game>/mod_review.py` with `harmony`
  and `defs` functions, and say so in words until it has them. One with no record of Steam's update times reviews new and switched mods, but not
  updates. Project Zomboid's adapter has no such record yet.
