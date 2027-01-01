# search

**Everything the tools read for a game, overview first** (1.214.0): how many matches in each source and in each mod, biggest first,
then one group's matches, then one ranked list of every match. Built for D'thorga Companion's Search page (the owner, 6 Dec 2026:
"Go ahead with Search in a fresh session"), and usable from a console. It only reads; its indexes live in the kit's cache.

```text
python -m phobos_modkit search build --game rimworld --root ../phobos-rimworld
python -m phobos_modkit search overview --game rimworld --words "steel"
python -m phobos_modkit search overview --game rimworld --words "mod:Combat kind:ThingDef gun"
python -m phobos_modkit search group --game rimworld --words steel --source data --group "Combat Extended"
python -m phobos_modkit search all --game rimworld --words "ste" --mode letters
```

## Sources

| Source | What is searched | Games |
| --- | --- | --- |
| `data` | RimWorld: **Defs, as patched**: defName, label and description, in the mod that defines it, with the mods whose patches change it. Labels and descriptions come from the patched-Defs file a running game wrote, where there is one | RimWorld; others are told the tools cannot read their data files yet |
| `save` | RimWorld: the newest save (or `--save`): pawns by name, things by kind (one row a kind, with how many), factions, world objects | RimWorld; others told in words |
| `log` | The game's log, grouped as log triage groups it. RimWorld names the mods; any other game's log is read by the signs most logs share (`game-files log`'s reader), with no mod named | Every game whose log is found |
| `settings` | The mods' settings each repository lists as a `mod-settings` table in `config/doc-tables.json`, read by the game's adapter | Every game with such a table and an adapter that reads them |
| `recordings` | **Methods in your performance recordings** (1.255.0): every method each kept recording saw on its stacks for a millisecond or more, by the mod it belongs to (or the game, or its engine; .NET's and libraries' own are left out), with its time in that recording. Only the method's name is searched, never the recording's label, so a word in a label does not match every method in it; which recording it was is in the match's `target` (`recording`, `label`, `method`). Built again only when the set of recordings changes (about 10 s for the owner's 80,000 methods, 15 Dec 2026) | RimWorld (`rimworld-perf`'s recordings); a game whose tools cannot record is told so. A next game's adapter names its recordings folder and index file, as `sampling` writes them |

**What you wrote and decided yourself** belongs to no game: [record-search](record-search.md).

D'thorga Companion adds its own sources (Go to anything's, counted in the window) and the Explorer's held snapshot (the heap
reader's `types` request, through rimworld-perf's `look-serve` `search` request), neither of which is an index here.

## How it answers while a person types

- **Indexes are built ahead**, one SQLite file a source and game in the kit's cache (`search/<game>-<source>.sqlite`), with the
  kit's `meta` table of provenance, kept and asked by `search_engine.py` alone, built under `cache.one_builder`, rebuilt by `build` when what it was built from changes.
  `overview`, `group` and `all` never build and never read a raw file: each says when its index was built.
- **Two full-text tables over the same rows** (SQLite's FTS5): `words` (`unicode61`, diacritics removed) for **Whole words**, a
  name's parts counting as words (`ChunkGranite` holds `Granite`); `letters` (`trigram`) for **Any letters**, three at least.
- **Ranked with bm25**, a name before its parts before a label before a description; in Any letters, whole words first.
- **Matches come back as words with marks** (`[start, end]` spans in the name, label and a piece of the description), never
  markup: a program shows the words in place.
- **Filters**, borrowed from the RimWorld mod Needle (ZIPender) where they fit: `mod:` (the mod, or one that changes it), `kind:`,
  `in:` (a source), `id:` (a package ID, or a whole Workshop number), `def:` (a Def type). A value with spaces goes in double quotes.

Measured on the owner's PC (about 360 RimWorld mods, 7 Dec 2026): a first build of every source took about two minutes (the Def
index's own build included); answers to `overview` took 30 to 45 ms.

**A next game** adds a row to `SEARCH_GAMES` in `games/__init__.py` and a `games/<game>/search.py` whose `sources(options)` gives
its `data` and `save` sources.

## Reports and options

<!-- generated: options search -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `sources` | Each source: whether it can be read, its index and how old it is. | reads only |
| `build` | Brings the indexes up to date, ahead of the typing. Keeps its indexes in the kit's cache; reads every source it indexes. | reads only |
| `overview` | How many matches in each source and each mod, biggest first. | reads only |
| `group` | One group's matches, best first, a page at a time. | reads only |
| `all` | Every match in the sources asked, one ranked list. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--game VALUE` | all | the game, as the games list names it (rimworld, farming-simulator-25). Required. |  |
| `--name VALUE` | all | the game's name as people know it, for finding its log and for the words |  |
| `--app-id N` | all | the game's Steam app ID, for finding its log |  |
| `--data VALUE` | all | the game's data folder, where it keeps its log (else guessed) |  |
| `--log VALUE` | all | the game's log itself (else found) |  |
| `--save VALUE` | all | a save's name (else the newest) |  |
| `--root VALUE` | all | a repository of the game's mods (repeat for each) |  |
| `--cache VALUE` | all | where the indexes are kept (else PHOBOS_MODKIT_CACHE, settings, the temp folder) |  |
| `--settings VALUE` | all | a JSON settings file of the kit's |  |
| `--source VALUE` | `build` | only this source (repeat for more); else every one this game has. One of `data`, `log`, `recordings`, `save`, `settings`. |  |
| `--rebuild` | `build` | build again even where the index is current |  |
| `--words VALUE` | all but `sources`, `build` | what to look for, with any filters (mod:, kind:, in:, id:, def:). Required. |  |
| `--mode VALUE` | all but `sources`, `build` | words: whole words (default); letters: any three letters or more | `words` |
| `--page N` | `group`, `all` | which page of matches (default 1) | `1` |
| `--per N` | `group`, `all` | matches a page (default 25). One of `100`, `25`, `50`. | `25` |
| `--source VALUE` | `group` | the source the group is in. Required. One of `data`, `log`, `recordings`, `save`, `settings`. |  |
| `--group VALUE` | `group` | the group: a mod's name as the overview gives it ("" for none). Required. |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- A path left out is looked for in the order [settings](settings.md) explains: an environment variable, the repository's own settings file, the central settings file, then the default.
- [Common options](common-options.md) explains `--root`, `--game`, `--settings`, `--cache`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
