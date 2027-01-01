# Architecture: how the kit is built

**Status (23 Nov 2026, kit 1.108.1):** written fresh from the code in the docs rewrite, step 4, with the owner's go-ahead. It
replaces the layer tables, the languages and the frameworks table that `AGENTS.md` and [project direction](project-direction.md)
each carried. The rules stay in `AGENTS.md`; the decisions, and what was set aside, stay in project direction; what another
repository may import is in [library API](library-api.md).

**Answer first.** The kit is one Python package (`python/phobos_modkit`, standard library only) with 50 commands, each run as
`python -m phobos_modkit <command>`. Every command builds one `Report` and prints it as Markdown for a person or as one JSON
envelope for a program. Game knowledge lives in adapters under `games/<game>/`; everything else names no game. Two native parts
do what Python is too slow or too unsafe for: a Rust XML indexer (saves) and two C# readers (assembly metadata, a running game's
heap). All of them build outside the repository.

## Read this first (gotchas)

- **Run commands from `python/`** (`cd python && python -m phobos_modkit ...`), or put `python/` on the import path. A consumer
  repository does that with a small shim (phobos-rimworld's `scripts/_modkit.py`).
- **Core never names a game.** A command named `rimworld-...` is a RimWorld adapter's command; its game-free half sits in core
  (log triage in `logs/`, the save index's Rust reader, `code/`). Adding a game means adding data or an adapter, not editing core.
- **Nothing builds into the repository.** Rust and C# build into `%LOCALAPPDATA%\phobos-modkit\target` on Windows
  (`~/.cache/phobos-modkit/target` elsewhere). **Set `CARGO_TARGET_DIR` to it before any `cargo` command**: a cloud-synced clone
  otherwise uploads hundreds of megabytes (526 MB did on 7 Nov 2026).
- **Derived data lives in the kit's cache**, never in a repository: by default the system's temp folder, `phobos-modkit`.
- **A command's doc ends with a generated block**; change the parser's help, never the block (`command-docs --write`).
- **Consumers import a few modules directly.** Only the names in [library API](library-api.md) are a promise; anything else may
  change in any release.

## The three layers

```mermaid
flowchart TB
    subgraph kit["phobos-modkit"]
        direction TB
        cmd["Command model<br/>__main__, commands.py, manifest.py<br/>report.py, progress.py"]
        core["Core: no game in it<br/>paths, cache, logs/, code/, connections/,<br/>gate/, release/, steam/, repository tools"]
        native["Native parts<br/>crates/xml-index (Rust)<br/>dotnet/ readers (C#)"]
        adapters["Game adapters: games/&lt;game&gt;/<br/>rimworld, zomboid, ostranauts, kenshi, wrsr"]
        cmd --> core
        cmd --> adapters
        adapters --> core
        core --> native
    end
    subgraph repo["a consumer repository"]
        policy["Project policy<br/>scripts/*.py callers, config/*.json,<br/>AGENTS.md rules"]
    end
    subgraph companion["D'thorga Companion"]
        app["runs commands as processes,<br/>reads the JSON envelope"]
    end
    policy -->|"main(argv) or a few library names"| cmd
    policy -->|"library API"| core
    app -->|"python -m phobos_modkit ... --json"| cmd
```

| Layer | What it is | Where |
| --- | --- | --- |
| Core | Code with no game in it: paths and settings, the cache, log grouping, C# and assembly reading, the gate, release chores, Steam's public pages and the uploader, the repository tools | `python/phobos_modkit/` outside `games/`, `crates/`, `dotnet/` |
| Game adapter | Public file-format knowledge for one game, in our own words: log line formats, the save schema, mod metadata, load rules, where files live | `python/phobos_modkit/games/<game>/` |
| Project policy | What one project's mods require: which data matters, its own checks, its config files, its disclaimer text | the game repository |

The rules for each layer (core never names a game, adapters hold format facts in our own words, runtime mod libraries and in-game
recorders are out of scope) are in `AGENTS.md`, "What belongs here".

## Module map

### Command model and output

| Module | Holds |
| --- | --- |
| `__main__.py` | `python -m phobos_modkit <command>`: looks the command up in `commands.py`, imports only that module, calls its `main(argv)` |
| `ready.py` | `--ready`: a run begun beforehand that waits for its words, answers once and ends; the folder of D'thorga Companion's compiled files |
| `commands.py` | `COMMANDS`: every command's module and one-line summary (57 on 3 Dec 2026: 41 for any game, 16 RimWorld's, which are listed in `games/rimworld/commands.py`) |
| `manifest.py` | The effects (`reads`, `reads-online`, `writes`, `runs`, `owner-press`, `owner-only`) and the `manifest` command, which reads each command's `MANIFEST` and parser |
| `report.py` | The report model (`Report`, `Section`, `Fact`, `Table`, `Bullets`, `Code`, `Chart`, `Globe`), redaction, `render_markdown`, `render_json`, `envelope_text` |
| `markdown.py`, `query.py` | Safe table cells; user wildcards and capped SQL for reports over SQLite indexes |
| `progress.py` | Progress lines on standard error, only when `PHOBOS_MODKIT_PROGRESS=1`; `run_streaming` passes a child's lines on |
| `command_docs.py`, `doc_tables.py`, `fact_cells.py`, `catalogue_table.py`, `catalogue_pictures.py`, `third_party_table.py`, `licence_words.py`, `generated_blocks.py` | Generated blocks in docs: each command's reports and options, the README's index, and tables of a repository's projects, patches, mods and settings; `fact_cells.py`, the chosen columns of a hand-written table, filled from a game's data files through its adapter (`games/<game>/def_facts.py`) or from settings (1.183.0); `catalogue_table.py`, everything a mod offers with its picture and one line of its own description (1.343.0), its pictures sized and cut by `catalogue_pictures.py` (1.346.0); `licence_words.py`, what licence an author's own words name, and when they must be read (1.308.0); `doc_budget.py` holds a repository's pages to word budgets (1.317.0); `licence_texts.py` gathers the licence texts a program must carry (1.320.0) |

### Shared services

| Module | Holds |
| --- | --- |
| `paths.py` | The one path resolver (`resolve`, `where`), the central settings file, the cache root |
| `kit_settings.py`, `settings_cli.py` | Every setting the tools read, its value and which layer set it (the `settings` command) |
| `cache.py` | Derived data: the cache folder, provenance stamps, staleness, `frozen_copy`, removing read-only files |
| `remembered.py` | Answers kept in the cache with a digest of what each depends on (a commit, a file's size and time); `installs status` uses it |
| `files.py`, `textfile.py` | Link refusal, whole-tree reads, hashes, atomic writes; reading a file a program may still be writing |
| `child_runs.py` | A check run in a process of its own: git's file watcher off, and a time limit that ends everything it started |
| `file_lock.py`, `build_lock.py` | A lock shared between runs of the kit; one build at a time per repository |
| `filepieces.py` | What one file gave a reader, kept until that file changes, for tools that join pieces afresh (`connections`, `code guards`); many patterns matched in one walk (1.314.0) |
| `game_folders.py`, `github.py` | Where games keep the player's files; GitHub read keyless, paced and cached |
| `drive_walk.py`, `drive_kinds.py`, `drive_space.py` | What fills a drive: every folder read by its listing alone, what each is by a table of data (`drive-kinds.json`), and the kept looks ([drive-space](drive-space.md)) |
| `sizes.py`, `xml_parts.py` | Sizes in words, and columns of them that sort as numbers; what fills a large XML file by size, from xml-index's census: named parts from a game's data file, and paths a level at a time (1.225.0; RimWorld's `games/rimworld/save_parts.py` and `save-parts.json`) |

### Game-free tool families

| Folder or modules | Holds |
| --- | --- |
| `logs/` | Log triage: entries, signatures, groups, run-to-run comparison, rendering. A game's adapter parses its own log |
| `code/` | The C# declaration scanner (`scan.py`), one SQLite index per source tree (`index.py`), build comparison, Harmony patches read from source; the languages the guards and the repeat finder read (`languages.py`), code guards (`guards.py`), the repeat finder (`repeats.py`) and their reports (`checks.py`) |
| `connections/` | How a repository's code fits together, one reader per language: C#, XML Defs, Lua, Python, and each thing's git lineage; with a game named, the names between its data files and its code (`datanames.py`) |
| `data_names.py` | The names that cross between a game's data files and its code, read by a table of the game's adapter (`games/<game>/data-names.json`): things, rules, and the count every rule passes |
| `plans.py` | Plans of attack and what each side knows, from a game-free snapshot (1.290.0; RimWorld's adapter `games/rimworld/save_plans.py`, from a repository's `config/operations.json`; [plans](plans.md)) |
| `works.py`, `bill_tree.py` | What is built in stages: how far each work in a save is and what wears, and what one costs opened down to raw goods, each from a game-free snapshot (1.347.0; RimWorld's adapters `games/rimworld/save_works.py` and `bill_tree.py`, from a repository's `config/works.json`; [works](works.md)) |
| `games/rimworld/save_lists.py` | Any list a repository's mods keep in a save, as a table, from its `config/save-lists.json` (1.353.0; [rimworld-save](rimworld-save.md#lists)). A second game's save index would take the file's shape as it is |
| `effects.py`, `effects_cli.py` | What a repository's data declares a thing does, and whether anything reads it, by the repository's own `config/effects.json` ([effects](effects.md)) |
| `gate/` | A repository's checks from `config/gate.json`: runner, output parsers, the passing-run stamp the commit guard checks |
| `release/` | Changelogs in the Phobos form, version constants kept in step, the history screen before going public |
| `steam/` | Workshop research (`workshop.py`, cached and paced), a game's reviews (`reviews.py`, 1.143.0), the Steam client (`client.py`), BBCode, VDF; `publish/` for notes, staging, the owner's uploader, whether items are still on Steam and starting over (`presence.py`, 1.213.0), and the per-game publishing data |
| `assemblies.py`, `assembly_refs.py`, `assembly_archive.py`, `targets.py` | Assembly metadata through the C# reader; every kept version of a project's dependencies; members named by string checked against metadata |
| `dotnet_metadata.py` | An assembly's types, fields and enums read from its metadata in pure Python, for a tool that must run without .NET (a bundled one); a type index that follows base types |
| `bundle.py`, `bundle_cli.py` | A script and the kit modules it imports written as one file that runs with Python alone ([bundle](bundle.md)) |
| `screen_preview.py` | Our own windows drawn to pictures without the game: builds a repository's scenes with the stand-ins and blanks, runs them, compares and reports ([screen-preview](screen-preview.md)) |
| `heap_reader.py`, `dotnet_diagnostics.py`, `dotnet_snapshots.py`, `sampling.py`, `nettrace.py`, `dotnet_events.py`, `process_memory.py`, `place_costs.py`, `section_costs.py` | Looking at a running .NET program from outside: heap snapshots, Microsoft's diagnostics tools, sampled stacks, a trace's own events (lock waits, allocations), memory over time, each place's and each timed section's own cost from a game meter |
| `crashdump.py`, `windows_dumps.py`, `zeroed.py` | Windows crash dumps; Windows' dump setting; files a crash left full of zeros |
| `workshop_look.py` | After a cut: a game's Steam Workshop folder gone or emptied, or Steam's record of it gone (power-cut's and zeroed's look) |
| `mod_list.py`, `mod_lists.py`, `mod_runs.py`, `mod_sort.py`, `mod_settings.py`, `mod_databases.py`, `workshop_updates.py` | A game's active-mod list checked, kept, compared and sorted; a mod's settings read from its source, through the adapter; the community lists a mod manager downloads, fetched by the kit (1.144.0); `workshop_updates.py`, the Workshop items Steam has not brought up to date (1.147.0) |
| `installs.py`, `install_checks.py`, `backup_archive.py` | A repository's installed mods, their records and backups, and what moving between them changes |
| `packed.py` | Files kept compressed with zstd, checked before anything is let go: one file packed in place, packed again harder, or a store keeping each file once (1.149.0) |
| `changes.py`, `history.py`, `makeup.py`, `pins.py`, `repos.py` | The code behind a changelog entry; products over time; what a repository is made of; kit pins; each repository against its remote |
| `replay.py` | A repository's own rule run over a history, to tune its figures: joins the repository's inputs program and its rule runner, changes figures by name, reports states and sweeps ([replay](replay.md); RimWorld's past temperatures for it are `games/rimworld/climate.py`) |
| `known.py`, `known_*.py` | What two records say together about a test row, a version, an error or a mod, and how sure the join is; the game's side in `games/<game>/known.py` ([known](known.md)) |
| `products.py` | Each mod, tool and program under one fixed ID, with every name it goes by, declared by its repository ([products](products.md)) |
| `testpass.py`, `testpass_tally.py`, `testpass_saved.py`, `testpass_accept.py`, `testpass_spot.py`, `testpass_code.py`, `artaudit.py` | The in-game test list with its evidence and verdicts, what saves since replaced had shown, and the rows accepted without one; every shipped image with its record |
| `checks.py`, `checks_live.py` | Rules written as data that say when a game's saved or running state is wrong: a small safe language, judging and the report; save adapters read the values, and live checks ask the heap reader for every check at once from one snapshot ([checks](checks.md)) |
| `design_progress.py`, `design_plan.py`, `design_crosscheck.py`, `design_queue.py`, `handoff_page.py` | Design slices: how far along each is, its handoff, the ready slices' waves and clashes, what built slices' commits really changed against their `touches`, and the queue of saved handoffs ([design-progress](design-progress.md)) |
| `substances.py`, `substance_methods.py` | Where each figure of a substance came from (measured, estimated, authored), and Joback's and Benson's estimates for a molecule nobody has measured, refused unless every atom is covered; the second file alone loads the chemistry libraries ([substance-estimate](substance-estimate.md)) |
| `patterns.py` | Surfaces that repeat, drawn from a description on a canvas that wraps round, so they meet themselves at every edge; and whether any picture does ([patterns](patterns.md)) |
| `picture_budget.py`, `dds.py` | What a plan's pictures would hold in graphics memory before any is drawn, by the game's own rule (`games/<game>/picture-budget.json`); the zoom level sums it shares with RimWorld's texture tools ([picture-budget](picture-budget.md)) |
| `graphics_memory.py`, `game_pictures.py` | A program's graphics memory read from outside by Windows' own counter while it runs; the test pictures a game run holds one at a time, and what each came to ([game-runs](game-runs.md)) |
| `agent_programs.py` | Which agent session a command runs in, and whether one seen earlier still runs, from a table of agent programs ([claims](claims.md)) |
| `checkout_state.py` | Whose each changed file of a shared checkout is, from the claims and the notes a hook makes at each edit; its worktrees ([claims](claims.md)) |
| `claims_run.py`, `claims_line.py` | The line for the PC's one heavy run: waiting, running and letting go; who goes next, a rule that touches no file ([claims-line](claims-line.md)) |
| `away.py` | Whether the person is at this PC, and what a session is told that asks them something while they are not ([away](away.md)) |
| `messages.py` | Words left for a session, and the one line its hook gives ([messages](messages.md)) |
| `sessions_report.py` | Every agent session in one report, gathered from the board, the line, the landings and Claude Code's own files ([sessions](sessions.md)) |
| `session_notices.py`, `session_family.py` | What is worth saying once about the sessions, and which came from which ([sessions](sessions.md#notices)) |
| `night_story.py`, `session_records.py` | The story of a time away: git, the runs, the landings, what was turned back, and what an agent program's own records say, never their words ([story](story.md)) |
| `this_pc.py` | Which PC wrote a record, by an ID worked out at each start |
| `next_work.py` | What can be started now, in which groups, and why the rest is held back ([next-work](next-work.md)) |
| `ideas.py` | Ideas no design list holds, and what became of them ([ideas](ideas.md)) |
| `phone_summary.py` | What needs the person and how the PC is, with nothing private in it ([phone-summary](phone-summary.md)) |
| `agent_plugin.py` | The Claude Code plugin D'thorga Sessions, written from `agent_setup.py`'s table ([sessions](sessions.md)) |
| `clashes.py` | Every session's unfinished work joined with every other's by `landing_join.py`'s rules, in memory: where they would clash, and who changes theirs ([clashes](clashes.md)) |
| `landing.py`, `landing_join.py` | A session's finished files kept, joined with main, checked, committed and pushed; the joining rules alone, which touch no file ([landing](landing.md)) |
| `claims.py`, `decisions.py`, `picks.py`, `screen_notes.py` | The boards agent sessions and the owner share: claims, questions, picture and sound picks, notes on the Companion |
| `game_packages.py`, `game_tools.py` | A game's own tools apart from the kit: finding a package that is in use, and cutting, checking, signing, listing and fetching one ([game tools](game-tools.md)) |
| `plugins/` | Plugins for D'thorga Companion: the format's rules, packing and signing, trying one as the Companion runs it, and the public list read and kept ([plugins](plugins.md)) |
| `search.py`, `search_cli.py` | Search, overview first (1.214.0): one SQLite full-text index per source and game in the cache, built ahead and stamped with what it was built from, counts by source and by group, then a group's matches; sources come from a game's adapter (`games/<game>/search.py`) or are game-free (settings from the doc tables, a log the game-files table finds) ([search](search.md)) |
| `search_engine.py` | How a search index is kept, asked and ranked (SQLite's FTS5, 1.394.0): `Writer` and `Reader`, the only place that writes SQL for one |
| `search_records.py`, `record_search.py`, `private_search.py` | A person's own records, of no game: four sources read a file at a time, the switches for the private two, and who may ask for them ([record-search](record-search.md)) |
| `words.py`, `words_cli.py` | Every text a repository shows its players, read by a table of the game's adapter (`games/<game>/words.json`): what asks for it, what looks wrong, and the answers kept about it ([words](words.md)) |
| `reviews.py` | What the owner marked as read, per repository and build, kept in the Companion's folder; a check reads its own kind ([reviews](reviews.md)) |
| `safe_copies.py`, `safe_copies_daily.py`, `safe_copies_packing.py`, `safe_copies_small.py`, `file_compression.py`, `records.py`, `install_copies.py`, `made_originals.py`, `cleanup.py`, `programs.py`, `feeds.py`, `issue_links.py`, `game_files.py`, `game_extras.py`, `game_crashes.py`, `rules.py`, `source_clones.py` | Copies of what cannot be made again; leftovers; other programs; published feeds; where a fault is reported; what a game writes, how long it takes to start, what was made in it and its crashes, by a table of the game's adapter (`games/<game>/extras.json`); the shared rules; lean clones of other authors' source |
| `games_list.py`, `mcp.py` | The owner's games list as D'thorga Companion keeps it; the reports that read, offered to AI programs over the Model Context Protocol |
| `lsp_cli.py`, `lsp/` | The kit's knowledge in an editor ([editors](editors.md)): `knowledge` works out every answer with the standard library; `server`, the only module that needs pygls, speaks the Language Server Protocol; `companion` writes the two files D'thorga Companion reads. The add-ons that start it are in `editors/` |

A command's own module is usually `<name>_cli.py` (or `cli.py` in a folder) beside the module that does the work, so the work can
be tested and reused without the parser.

### Game adapters (`games/`)

| Game | Folder holds | What reads it |
| --- | --- | --- |
| RimWorld | 69 Python modules and 11 data files: log layouts, the save schema (`save-schema.toml`) and its reports, Defs and patches, one mod's own XML read without the game (`mod_xml.py`: lines, inheritance, Verse.Def's fields; `xml_patches.py`: patches applied; `def_fields.py`: Def XML against the classes it fills, and the Defs it names), mods and load rules, settings, Harmony patches, startup, readiness, textures, perf, the atlas, the mod list, mod settings from source, publishing data; and the 17 `rimworld-*` commands | Most of the kit |
| Project Zomboid (`zomboid`) | `mod_list.py` (its lists and `mod.info`), `workshop.json` | `mod-list`, `steam-publish` |
| Ostranauts | `workshop.json`, `words.json` (and a package marker) | `steam-publish`, `words` |
| Kenshi | `workshop.json` | `steam-publish` |
| Workers & Resources (`wrsr`) | `workshop.json` | `steam-publish` |

`games/__init__.py` finds them: `publish_adapters()` loads every `workshop.json` (Steam app ID to adapter), and `MOD_LIST_GAMES`
names the games whose active-mod lists `mod-list` reads. A generic adapter contract (`log --game X`) is not built yet; project
direction says why.

## The command model

```mermaid
sequenceDiagram
    participant Caller as person, script or Companion
    participant Main as __main__.py
    participant Cmd as command module
    participant Rep as report.py
    Caller->>Main: python -m phobos_modkit cmd args
    Main->>Cmd: main(argv)
    Cmd->>Cmd: parse, read, build a Report
    Cmd-->>Caller: progress lines on stderr (only if asked)
    Cmd->>Rep: render_markdown or envelope_text
    Rep-->>Caller: Markdown, or one JSON envelope on stdout
    Cmd-->>Caller: exit code (0 ok, 1 failed or refused, 2 usage)
```

- **Each command module has `main(argv=None, ..., out=None)`** and a `MANIFEST` beside its parser: its game (or `None`), the
  parser, its effect, and per-report notes, questions and surfaces. `tests/test_manifest.py` holds every command to it.
- **Effects are declared, not proven.** A program must still refuse an `owner-only` command; `owner-press` (the uploader) runs
  only on the person's own press. See [manifest](manifest.md).
- **The report model.** A `Report` has `facts`, opening `lines` and `blocks`, and `sections` of blocks: text, `Bullets`,
  `Table`, `Code`, `Chart` (bar or line, by role, never by colour) and `Globe` (a planet of tiles). Redaction (the home folder
  becomes `~`) reaches every string. A tool never hand-writes Markdown or `json.dumps` a report.
- **The JSON envelope**: `{"envelope": 1, "tool", "kit_version", "report", "data"}`. `data` carries anything of the tool's own.
  This is what D'thorga Companion reads; its shape is a promise ([manifest](manifest.md)).
- **Progress**: one JSON object per line on standard error, `{"progress": 1, "label", "step", "of", "detail"}`, only with
  `PHOBOS_MODKIT_PROGRESS=1`. Standard output stays the envelope alone.
- **A run begun beforehand** (`python -m phobos_modkit --ready`, `ready.py`): it waits for one line on standard input, a JSON list
  of the words above, then is the ordinary run, once. Its input ending first ends it. Whoever begins it must not use it after the
  kit's files or the games' tools changed. `-X pycache_prefix=FOLDER` lets the kit keep its compiled files there, even with
  `PYTHONDONTWRITEBYTECODE` set for what it starts.
- **Generated blocks** (`generated_blocks.py`): text between `<!-- generated: KEY -->` and `<!-- end generated -->`.
  `command-docs` writes each command's reports-and-options block and the README's command index from the manifest; `doc-tables`
  writes a repository's tables from its own files. Both keep a file's own line endings, and both fail their check when a block
  is out of date.

## Derived data

| What | Where | Rule |
| --- | --- | --- |
| Indexes, caches, fetched pages | `cache.folder(namespace)`, under `cache_root()`: `modkitCachePath` / `PHOBOS_MODKIT_CACHE`, default `<temp>/phobos-modkit` | SQLite with a `meta` table of provenance |
| Provenance | `meta` keys such as `source`, `source_size`, `source_mtime_ns`, `schema_sha`, `kit_version` | `cache.is_current` compares them; a mismatch rebuilds |
| A file another program is writing | `cache.frozen_copy(source, into)` | Copy first, then read the copy (saves, logs) |
| Archives that must outlive Steam updates | `rimworld-archive`'s store, outside the cache | Cleaning the cache never removes it |

Every derived file being SQLite means one question that crosses tools is one query, with `ATTACH`. The save index, the Def
index, the code index, the Workshop cache and perf traces all follow it.

## The native parts

| Part | Language | What it does | Builds |
| --- | --- | --- | --- |
| `crates/xml-index` | Rust, edition 2024, pinned toolchain (`rust-toolchain.toml`) | Streams a large XML file once into SQLite, driven by a schema file; RimWorld's is `games/rimworld/save-schema.toml`. Used by `rimworld-save` | `rimworld-save --build-indexer`, or `native.build_tools()`: `cargo build --release --locked` into `native.build_dir()` |
| `dotnet/PhobosModKit.Assemblies` | C#, .NET 10 | Reads assembly metadata with `System.Reflection.Metadata`, never loading an assembly: members, calls, Harmony attributes, references | On first use, by `dotnet_tools.DotnetTool`, into `build_dir()/dotnet/tool/<folder>/<kit version>` |
| `dotnet/PhobosModKit.Preview`, `.Unity`, `.RimWorld`, `.RimWorld.Blanks` | C#, .NET 10 for Windows | Runs our own mods' built files against stand-ins to draw their windows, and writes blanks for what the stand-ins lack ([screen-preview](screen-preview.md)) | By `screen_preview.py`, into the kit's cache, one build for each repository |
| `dotnet/PhobosModKit.Heap` | C#, .NET 10, with Microsoft ClrMD (the one package reference) | Reads a running game's heap from a Windows snapshot | The same way; loads only the game's own `mscordaccore.dll` |

- **Where a program is looked for** (`native.tool_path`): an explicit path; its environment variable (`PHOBOS_XML_INDEX`); a
  ready-built `tools` folder from an installer (`PHOBOS_MODKIT_TOOLS`); the build folder (`PHOBOS_MODKIT_BUILD` overrides it);
  then the repository's own `target/`.
- **C# builds are per kit version**, so two repositories pinning different versions never rebuild over each other (1.79.1).
  `dotnet/Directory.Build.props` sends `obj/` and `bin/` to the same build folder and keeps builds deterministic.

## Settings and paths

Every machine path comes from `paths.resolve(key, env_var, default, explicit, environ, settings_file)`, in one order:

1. an explicit argument (`--game`, `--cache`, ...);
2. the environment variable;
3. the repository's own settings file (phobos-rimworld's `.local/install-settings.json`), passed as `settings_file`;
4. the central settings file: `PHOBOS_SETTINGS`, else `settings.json` in D'thorga Companion's data folder;
5. the default.

`paths.where` says which layer won; `python -m phobos_modkit settings list` shows every setting that way. A game's paths
(`games/rimworld/paths.py`) are named keys on the same resolver. See [settings](settings.md).

## Tests and the gate

- **`tests/`** (175 test files), `unittest`, standard library only. `tests/support.py` puts `python/` on the path and points the
  history log and the central settings file at a folder of the run's own (`isolated_environ` adds the Companion's folder and the
  cache), so no test touches the owner's files.
- **Fixtures are hand-written** from format knowledge (`fixtures/`, described in `fixtures/README.md`). Network, clock and
  child processes are passed in, so tests never reach Steam.
- **The gate**: `cd python && python -m phobos_modkit gate --root ..` runs `config/gate.json`: `cargo fmt`, `clippy`, `test`,
  `build --release`; the Python tests on the current Python with `PHOBOS_REQUIRE_NATIVE=1` and on 3.14, the oldest supported, through `uv`; and the
  `command-docs` check. It prints only what failed, and records the files a passing run saw.
- **The commit guard**: `.githooks/pre-commit` runs `gate --verify-staged`, refusing a commit whose staged files no passing run
  saw exactly. `git config core.hooksPath .githooks` after cloning.
- **CI** (`.github/workflows/verify.yml`) repeats the checks on Windows and Linux.

## Adding a command: checklist

1. **Decide the layer.** Game-free work goes in core; a game's format facts go in `games/<game>/`. A command for one game is
   named `<game>-<what>`.
2. **Write the work module and its `_cli.py`**: an argparse parser with `--json` and `--no-redact` on every report, and
   `main(argv=None, environ=None, out=None, ...)` that builds a `Report` and prints `render_markdown` or `envelope_text`.
   Pass the network, clock and child processes in as arguments, for tests.
3. **Declare a `MANIFEST`** beside the parser: game, parser, effect, and per-report `effect`, `when`, `note`, `question`,
   `surface` as needed.
4. **Add it to `commands.py`.**
5. **Paths through `paths.resolve`**, derived data through `cache`, filters through `query`, long work through `progress`.
6. **Write its doc** (`docs/<name>.md`, to [the tool page template](writing-a-tool-page.md)) and name it in `config/command-docs.json`; run
   `python -m phobos_modkit command-docs --write`.
7. **Tests with hand-written fixtures**, then the gate; a `CHANGELOG.md` entry (new command: the middle number) and the three
   version files.
8. **If a consumer will import it** rather than run it, add it to [library API](library-api.md) and
   `tests/test_library_api.py` in the same commit.

## How a consumer repository uses the kit

| Piece | How |
| --- | --- |
| The pin | A git submodule at `external/phobos-modkit`; moving to a newer kit is a commit that moves the pin. `git submodule update --init` after cloning |
| The shim | A few lines (phobos-rimworld's `scripts/_modkit.py`) that put `external/phobos-modkit/python` on `sys.path`, or say how to fetch the submodule |
| Thin callers | One `scripts/<name>.py` per tool, importing the command's `main` and calling it with the repository's own root and `settings_file`, so its people type one short command |
| Library calls | A few names imported directly (installs, textures, paths, progress): only those in [library API](library-api.md) |
| Its gate | `config/gate.json` in its own repository, run through the kit's `gate`; steps such as `rules check` and `doc-tables` |
| The rules | `CLAUDE.md` imports `external/phobos-modkit/rules/every-session.md`, and `AGENTS.md` points to it ([rules](../rules/README.md)) |
| A program | D'thorga Companion runs `python -m phobos_modkit <command> --json` as a process and reads the envelope; `manifest --json` tells it every command, report, option and effect. It imports nothing |

A fix lands in the kit first; the consumer then moves its pin. A consumer adopts a tool when it next touches the script it
replaces, not in a sweep.

## Shared frameworks inside the kit

Agreed with the owner on 7 November 2026, after two tools had shown what repeats (agent proposal, owner's go-ahead).

| Framework | Module | What it gives every tool |
| --- | --- | --- |
| Report model | `report.py` | One way to build a report and render it as Markdown or JSON, with redaction everywhere and table cut-offs stated |
| Derived-data cache | `cache.py` | The cache folder, provenance stamps and hashes, a staleness check, frozen copies, removal of read-only files |
| SQLite substrate | a convention (`AGENTS.md`, "Derived data") | Every derived file is SQLite with a `meta` table, so tools read one another's data with `ATTACH` |
| Command manifest and envelope | `manifest.py`, `report.envelope_text` | One JSON shape for every command, and a machine-readable list of commands (1.0.0) |
| Progress lines | `progress.py` | One way for a program to show a long command working (1.24.0) |
| Generated blocks | `generated_blocks.py` | Docs tables that cannot drift from the code (1.107.0) |

## Languages

| Language | Used for | Why |
| --- | --- | --- |
| Python, standard library, 3.14 or newer | The default: every command, every report. Modules a bundled tool carries keep to 3.9 (`bundle --python 3.9`), among them a small assembly metadata reader (`dotnet_metadata.py`) | Small inputs; every Phobos repository already runs Python; nothing to install. A modder given one file has Python but maybe not .NET |
| Rust | The XML indexer behind the save index | A save of about 300 MB took 7.6 s a pass in Python; index once, query many needs a fast reader; one self-contained program |
| C# | The assembly metadata reader and the heap reader | .NET's `System.Reflection.Metadata` reads assemblies without loading them, which keeps the rule against running other authors' code; ClrMD reads a .NET heap from outside |

## Limits

- The module map is a snapshot of 23 Nov 2026; `commands.py` and `python -m phobos_modkit manifest` are the live list.
- The manifest covers the kit's commands only, not a consumer's own scripts.
- A game with only `workshop.json` (Ostranauts, Kenshi, Workers & Resources) can be published from, but none of its logs, saves
  or mod lists are read yet.
