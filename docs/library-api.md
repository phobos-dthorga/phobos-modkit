# Library API: what other repositories may import

**Status (23 Nov 2026, kit 1.108.1):** first written in the docs rewrite, step 4, with the owner's go-ahead, from every
`phobos_modkit` import in phobos-rimworld (`scripts/`, `scripts/art/`, `tests/`; `assets/` has none), D'thorga Companion and
phobos-ostranauts (`scripts/`). Which names are a promise is an **agent choice, open to the owner's revision**: a name is stable
when a consumer's own work (an install, an art tool) depends on it and no command gives the same answer; it is internal when a
command already does, or when only a consumer's test reaches in.

**Answer first.** 82 names are a promise: the `main` of 32 command modules, and 50 library functions, classes and constants. 20 more names
are imported today but are internal: they may change in any release, and each has a way out below. **Changing or removing a stable
name, or a keyword argument a consumer passes to it, raises the major version** (`AGENTS.md`: "An incompatible change raises the
major version and says what consumers must change"). `tests/test_library_api.py` fails when a stable name disappears.

## Read this first (gotchas)

- **Prefer `main(argv)` to a library call.** A command's `main` takes the same words as the command line, and its `--json` gives the
  envelope ([manifest](manifest.md)); its insides may be reworked freely. Import a library name only when no command answers.
- **D'thorga Companion's program imports nothing.** It runs `python -m phobos_modkit <command> --json` as a process and reads the
  envelope and `manifest --json`. Its promise is the envelope's shape (`"envelope": 1`) and the manifest's (`"manifest": 1`), not
  any Python name. Its repository imports `gate.cli.main` in `scripts/check-all.py`, and its own plugins' tools import the kit too:
  the mod-review plugin's names are listed below (1.216.0); the others' are internal until listed.
- **The kit must be on the path first.** A consumer's shim (phobos-rimworld's `scripts/_modkit.py`) adds
  `external/phobos-modkit/python` to `sys.path`; import inside the function that needs it, after the shim runs.
- **A name not on this page is internal**, even if it has no leading underscore.
- **A consumer reads the copy its pin holds.** A stable name removed in a major release reaches a consumer only when it moves its
  pin, and the changelog entry says what to change.

## Stable: command entry points

Every command module's `main(argv=None, ..., out=None)` returns an exit code (0 ok, 1 failed or refused, 2 usage) and writes to
`out` (standard output when `None`). The keyword arguments in the third column are part of the promise: consumers pass them.

| Module (`phobos_modkit.`) | Command | Keywords consumers pass | Used by |
| --- | --- | --- | --- |
| `artaudit_cli.main` | `art-audit` | `out` | rimworld `scripts/art-audit.py` |
| `changes_cli.main` | `changes` | `out` | rimworld `scripts/changes.py` |
| `cleanup_cli.main` | `cleanup` | (argv only) | rimworld `scripts/cleanup.py` |
| `code.cli.main` | `code` | `settings_file`, `out` | rimworld `scripts/query-code.py` |
| `crashdump_cli.main` | `crash-dump` | `out` | rimworld `scripts/crash-dump.py` |
| `doc_tables.main` | `doc-tables` | `out` | rimworld `scripts/doc-tables.py` |
| `gate.cli.main` | `gate` | (argv only) | rimworld and Companion `scripts/check-all.py` |
| `history_cli.main` | `history` | `out` | rimworld `scripts/history.py` |
| `installs_cli.main` | `installs` | `out` | rimworld `scripts/installs.py` |
| `release.cli.main` | `release` | (argv only) | rimworld `scripts/release.py` |
| `safe_copies.main` | `safe-copies` | `out` | rimworld `scripts/safe-copies.py` |
| `settings_cli.main` | `settings` | `out` | rimworld `scripts/settings.py` |
| `steam.publish.cli.main` | `steam-publish` | `root` | rimworld and ostranauts `scripts/workshop.py` |
| `testpass_cli.main` | `test-pass` | `out` | rimworld `scripts/test-pass.py` |
| `windows_dumps.main` | `windows-dumps` | `out` | rimworld `scripts/crash-dump.py` |
| `bundle_cli.main` | `bundle` | `out` | rimworld `tests/test_check_vehicle_schemas.py` (the one file for modders still bundles, and runs alone) |
| `games.rimworld.archive_cli.main` | `rimworld-archive` | `settings_file`, `out` | rimworld `scripts/assembly-archive.py` |
| `games.rimworld.cli.main` | `rimworld-log` | `settings_file`, `out` | rimworld `scripts/triage-log.py` |
| `games.rimworld.defs_cli.main` | `rimworld-defs` | `settings_file`, `out` | rimworld `scripts/query-defs.py` |
| `games.rimworld.patches_cli.main` | `rimworld-patches` | `settings_file`, `out` | rimworld `scripts/query-patches.py` |
| `games.rimworld.perf_cli.main` | `rimworld-perf` | `settings_file`, `out` | rimworld `scripts/perf.py` |
| `games.rimworld.readiness_cli.main` | `rimworld-readiness` | `settings_file`, `out` | rimworld `scripts/version-readiness.py` |
| `games.rimworld.save_cli.main` | `rimworld-save` | `settings_file`, `out` | rimworld `scripts/query-save.py` |
| `games.rimworld.settings_cli.main` | `rimworld-settings` | `settings_file`, `out` | rimworld `scripts/mod-settings.py` |
| `games.rimworld.sources_cli.main` | `rimworld-sources` | `settings_file`, `out` | rimworld `scripts/source-repos.py` |
| `games.rimworld.startup_cli.main` | `rimworld-startup` | `settings_file`, `out` | rimworld `scripts/startup-impact.py` |
| `games.rimworld.targets_cli.main` | `rimworld-targets` | `settings_file`, `out` | rimworld `scripts/check-targets.py` |
| `games.rimworld.textures_cli.main` | `rimworld-textures` | `out` | rimworld `scripts/textures.py` |
| `games.rimworld.update_check_cli.main` | `rimworld-update-check` | `settings_file`, `out` | rimworld `scripts/update-check.py` |
| `games.rimworld.upstream_cli.main` | `rimworld-upstream` | `settings_file`, `out` | rimworld `scripts/upstream.py` |
| `mod_review.main` | `mod-review` | `out` | rimworld `scripts/mod-review.py` |
| `games.rimworld.workshop_cli.main` | `rimworld-workshop` | `settings_file`, `out`, and its test stand-ins `post`, `pacer`, `clock` | rimworld `scripts/workshop-research.py` |

Every other command's `main` follows the same pattern, but is not listed until a consumer calls it.

## Stable: library names

| Name (`phobos_modkit.`) | Signature | What it does | Used by |
| --- | --- | --- | --- |
| `mod_review.survey` | `(adapter, environ=None, settings=None, list_key=None, since=None, online=False, known=False, post=None, now=None, ours=(), harmony=False)` | One game's review as plain data, and the snapshot `accept` would write: `(data, current)` (1.215.0) | Companion's own plugin `own-plugins/mod-review` |
| `mod_review.accept` | `(adapter, current, environ=None, settings=None, apply=False)` | Writes the review's baseline with `apply`; `(report, data)` | Companion's own plugin `own-plugins/mod-review` |
| `mod_review.ReviewError` | exception | A review refused, in words (a list the game does not have) | Companion's own plugin `own-plugins/mod-review` |
| `patch_watch.load` | `(root)` | A repository's watches from `config/patch-watch.json`, checked; `[]` with no file (1.219.0) | Companion's own plugin `own-plugins/patch-watch` |
| `patch_watch.look` | `(watches, environ=None, settings=None, adapters=None)` | Each watch's state, folder, newest change and signs found, as plain data | Companion's own plugin `own-plugins/patch-watch` |
| `patch_watch.mark` | `(text, watch_id, day, seen=None)` | The watch list's text with one watch marked as read: `checked` moved, matches seen set aside (1.220.0) | Companion's own plugin `own-plugins/patch-watch` |
| `patch_watch.WatchError` | exception | A watch list that is not one, in words | Companion's own plugin `own-plugins/patch-watch` |
| `games.mod_list_game` | `(name=None, app_id=None)` | `(id, name, app ID, module)` of a game whose mod list the kit reads, or `None` | Companion's own plugin `own-plugins/mod-review` |
| `games.mod_list_adapter` | `(row, environ=None, settings=None, data=None, steam=None)` | That game's mod-list adapter | Companion's own plugin `own-plugins/mod-review` |
| `paths.resolve` | `(key, env_var, default, explicit=None, environ=None, settings_file=None)` | The path for one setting by the one order: argument, environment, the repository's settings file, the central settings file, default; `None` when nothing names one and `default` is `None` | rimworld `scripts/deploy.py` (`local_path`, which every script's paths go through) |
| `paths.central_settings_file` | `(environ=None)` | The central settings file: `PHOBOS_SETTINGS`, else `settings.json` in D'thorga Companion's data folder; it may not exist | rimworld `scripts/art/art_paths.py` |
| `paths.read_settings_file` | `(path)` | A settings file's values as a dict; `{}` when missing or unreadable | rimworld `scripts/art/art_paths.py` |
| `cache.folder` | `(namespace, explicit=None, environ=None, settings_file=None)` | One tool's folder in the kit's cache (`<cache root>/<namespace>`), not created until written | rimworld `scripts/art/edge_check.py`, `scripts/mod-settings.py`, `scripts/reference-site.py` |
| `progress.Progress` | `(environ=None, stream=None)`, then called as `progress(label=None, step=None, of=None, detail=None)` | Writes progress lines to standard error when `PHOBOS_MODKIT_PROGRESS=1`; silent otherwise; thread-safe | rimworld `scripts/deploy.py`, `scripts/reference-site.py` |
| `build_lock.held` | `(root, purpose, name='build', wait_s=900, stale_s=3600, log=None, ...)`, a context manager | Holds the repository's build lock while the block runs; waits for another build, then gives up | rimworld `scripts/deploy.py` |
| `build_lock.BuildBusy` | exception, `(path, holder, waited_s)` | Another build held the lock longer than this one would wait | rimworld `scripts/deploy.py` |
| `installs.load_config` | `(root)` | The repository's `config/installs.json` | rimworld `scripts/deploy.py` |
| `installs.record_for` | `(root, config, mod, version, now=None)` | What an install record says: where the copy came from and when | rimworld `scripts/deploy.py` |
| `installs.write_record` | `(target, record, settings=None, environ=None)` | Writes the record into the installed copy and notes the install in the history log (Companion's Timeline reads both) | rimworld `scripts/deploy.py` |
| `installs.place` | `(root, settings=None, environ=None)` | A `Place`: the repository, its installs config, the game's adapter, the installed-mods folder and the backups folder | rimworld `scripts/deploy.py` |
| `installs.tidy` | `(where, mods, progress=None)` | Removes repeated backups of the mods named, keeping the oldest of each run; returns `(removed, problem)` | rimworld `scripts/deploy.py` |
| `installs.tidy_lines` | `(done, problem)` | A person's lines for what `tidy` did | rimworld `scripts/deploy.py` |
| `games.rimworld.installs.identity` | `(folder)` | `(name, version)` from a mod's `About/About.xml`; empty strings for what it does not say | rimworld `scripts/deploy.py` |
| `games.rimworld.paths.config_path` | `(explicit=None, environ=None, settings_file=None)` | The folder holding `ModsConfig.xml` (setting `rimworldConfigPath`) | rimworld `scripts/query-defs.py`, `scripts/vehicle-bindings.py` |
| `games.rimworld.paths.crashes_path` | `(explicit=None, environ=None, settings_file=None)` | The folder 1.7's crash handler fills with crash zips (setting `rimworldCrashesPath`; 1.203.0) | rimworld `scripts/crash-dump.py` |
| `games.rimworld.textures.DEFAULT_TODDS` | constant, a `Path` | RimSort's todds encoder where RimSort installs it on Windows | rimworld `scripts/deploy.py` |
| `games.rimworld.textures.default_todds(environ=None)` | function, a `Path` | Where todds is with no setting naming it (1.145.0): the PATH, then on its own, then RimSort's copy | rimworld `scripts/deploy.py` |
| `games.rimworld.textures.RIMSORT_OPTIMIZED` | constant, a tuple of arguments | RimSort's own todds preset, so our encoding matches RimSort's | rimworld `scripts/deploy.py` |
| `games.rimworld.textures.trim_folder` | `(folder, min_kept=4)` | Shortens the mip chain of every encoded texture under a `Textures` folder in a mod folder | rimworld `scripts/deploy.py` |
| `artaudit.record_home` | `(path, mirrors=None)` | Where a new record for a repository-relative file is written: under the first mirror that matches, else beside it | rimworld `scripts/art/art_paths.py` |
| `doc_tables.settings_reader` | `(game)` | The game adapter's `mod_settings(root, options)`, which reads one mod's settings from its code (key, label, description, default, page, section), or `None` when the game has no reader (1.114.0) | rimworld `scripts/mod-settings.py` (the labels in the settings history) |
| `artaudit.mirrors_of` | `(root)` | The `records.mirrors` of the repository's `config/art-audit.json`; none without a config; a broken config raises | rimworld `scripts/art/art_paths.py` |
| `patterns.draw` | `(pattern, pictures=None)` | A repeating tile drawn from its description, as an RGB Pillow picture; `pictures` is the folder a picture named under `from` is looked for in; raises `patterns.PatternError` in words | rimworld `scripts/art/draw_patterns.py` |
| `patterns.laid` | `(tile, across=3, down=3)` | A tile laid side by side, as one picture | rimworld `scripts/art/draw_patterns.py` |
| `picks.offer` | `(root, item, grounds=None)` | Adds one waiting pick to `config/picks.json`, or replaces the one with its id; refuses a pick of the other kind under the same id, and a slot that is a folder | rimworld `scripts/art/art_picks.py` |
| `dotnet_metadata.read_assembly_types` | `(path)` | `{full name: {base, fields, members, custom, enum, abstract, aliases}}` (aliases: each LoadAlias name of a field, 1.163.0) read from an assembly's metadata in pure Python; `{}` for a file it cannot read | rimworld `scripts/check-vehicle-schemas.py`, through `TypeIndex` |
| `dotnet_metadata.TypeIndex` | class, `(types, assemblies=())`; `from_assemblies(paths)`, `fields(name)`, `ours(class_name)`; subclasses set `KNOWN_BASES` and `OWN_PREFIXES` | Types from a set of assemblies, each type's fields with its bases', and which namespaces are the reader's own | rimworld `scripts/check-vehicle-schemas.py` |
| `games.rimworld.loading.load_folders_by_version` | `(mod_folder)` | `{game version: [load folders]}` for every version a mod provides for, whatever mods a folder waits for | rimworld `scripts/check-vehicle-schemas.py` |
| `games.rimworld.loading.version_key` | `(text)` | A version's numbers as a tuple, for sorting; `()` for none | rimworld `scripts/check-vehicle-schemas.py` |
| `games.rimworld.mod_xml.FROM` | constant, an attribute name | Marks each element a patch put in, with its patch file | rimworld `scripts/check-vehicle-schemas.py` |
| `games.rimworld.mod_xml.DefTypeIndex` | class, a `TypeIndex` | Knows the base types every Def is built on (`Verse.Def`'s fields) | rimworld `scripts/check-vehicle-schemas.py` |
| `games.rimworld.mod_xml.ModXml` | class, `(folder, label, folders, lines=True)` | One mod's `defs`, `patches` and `keys` from a set of load folders, each element with its line (none with `lines=False`, several times faster, 1.239.0); `broken` lists files that are not well-formed | rimworld `scripts/check-vehicle-schemas.py` |
| `games.rimworld.mod_xml.text` | `(element, tag, default=None)` | A child's stripped text | rimworld `scripts/check-vehicle-schemas.py` |
| `games.rimworld.mod_xml.items` | `(element, tag)` | A child list's `<li>` items | rimworld `scripts/check-vehicle-schemas.py` |
| `games.rimworld.mod_xml.line_of` | `(element)` | The line an element starts on, or `None` | rimworld `scripts/check-vehicle-schemas.py` |
| `games.rimworld.mod_xml.package_id` | `(folder)` | A mod's packageId as written, or `''` | rimworld `scripts/check-vehicle-schemas.py` |
| `games.rimworld.mod_xml.resolve_defs` | `(nodes, owner_of, tags=(), wanted=None)` | XML inheritance over several mods' Defs: `(resolved by tag, Defs whose parent was found nowhere, each resolved Def's node as written)`; `wanted(node)` names the Defs to resolve, the rest serving only as parents (1.239.0) | rimworld `scripts/check-vehicle-schemas.py` |
| `games.rimworld.def_fields.check_fields` | `(node, index, report)` | A whole Def against a type index: its own fields when its type is the index's, else every object of the index's inside it; each problem sent to `report(element, problem)` (1.239.0, moved from the vehicle schema checker; `FieldChecker` is what `rimworld-def-check` runs) | rimworld `scripts/check-vehicle-schemas.py` |
| `games.rimworld.def_fields.short` | `(type_name)` | A type's name without its namespace | rimworld `scripts/check-vehicle-schemas.py` |
| `games.rimworld.planet.load_shape` | `(cache, subdivisions)` | A planet's `Shape`, rebuilt as the game builds it and kept in the kit's cache | rimworld `scripts/sea-replay.py` |
| `games.rimworld.planet.subdivisions_for` | `(tiles)` | The subdivisions that give a planet this many surface tiles, or `None` | rimworld `scripts/sea-replay.py` |
| `games.rimworld.planet.decode` | `(text, deflated, typecode='H')` | One of a save's tile layers (as `rimworld-save sql` reads it from `planet_grid`) as an array | rimworld `scripts/sea-replay.py` |
| `games.rimworld.planet.Shape` | class; `around(tile)`, `long_lat(tile)`, `centre(tile)`, `heading(from_tile, to_tile)`, `tiles_apart(a, b)`, `tile_size()` | A planet's tiles: neighbours in the game's order, places, and since 1.240.0 the game's own heading between tiles and distance in tiles | rimworld `scripts/sea-replay.py` |
| `games.rimworld.atlas.short_hash` | `(name)` | The short hash a save stores for a Def's name, before collisions move it | rimworld `scripts/sea-replay.py` |
| `games.rimworld.xml_patches.Patcher` | class, `(document, mentions=None)`; `apply(patch, source)`, `findings`, `touched` | A mod's XML patches applied to combined Defs as the game applies them, so far as ElementTree's XPath follows | rimworld `scripts/check-vehicle-schemas.py` |

Why these are stable (agent choice): each writes or finds something another program reads back the same way (an install record,
an encoded texture, a record's place, a pick, a setting), and calling a command for it would mean a process per file or per mod
inside an install. The XML and metadata readers (1.148.0) are stable because a consumer's own checker is built on them and is
bundled with them into one file for modders ([bundle](bundle.md)): no command could stand in for a library a script carries. `progress.run_streaming(command, cwd=None, env=None, timeout=None, progress=None, popen=None)` is offered to
repositories in [manifest](manifest.md) but nobody imports it yet; it is not listed.

## Internal: imported today, not promised

| Name (`phobos_modkit.`) | Used by | Way out |
| --- | --- | --- |
| `testpass.load_config`, `parse_rows`, `parse_mapping` | rimworld `scripts/deploy.py` (`test_rows_text`, the rows file the Framework's test-moment message reads) | `test-pass report --json` gives `data.rows[]` with `evidence_keys`, but not each key's case and detail wildcard that the rows file holds. **Until a report carries them, this import stays**; a `test-pass rows --json` report would end it (not built) |
| `testpass.mapped_keys`, `map_problems`, `parse_mapping`, `testpass_accept.new_row_problems` | rimworld `tests/test_test_evidence.py` | A consumer test of its own evidence map; `test-pass report --json` for what the kit checks |
| `artaudit.load_config`, `audit`, `kinds_of`, `accepted_of`, `NO_RECORD`, `NOT_OURS` | rimworld `tests/test_art_audit.py` | `artaudit_cli.main(['report', '--root', ROOT, '--json'])` and read `data.images[]` and `data.uses[]` |
| `cleanup.load_rules`, `rule_items`, `DAY` | rimworld `tests/test_cleanup.py` | `cleanup_cli.main(['--root', ROOT, '--json'])` and read `data.items[]` and `data.groups[]` |
| `source_clones.existing`, `drive`, `short_of_space`, `BUDGET_BYTES` | rimworld `scripts/source-repos.py` (`watch_line`) | `rimworld-sources` already reports the clones, the budget and the drive's free space in its "Source clones" section; the one-line summary could come from its `--json` |
| `code.scan.declarations`, `ATTRIBUTES` | rimworld `scripts/reference-site.py` | `code outline` over an indexed folder answers per type, but the script parses signatures and single files. **Candidate to become stable** if the owner agrees: the scanner is the kit's own C# reader, and a process per file would be slow |

20 names in all. **phobos-rimworld imports every one of them**; D'thorga Companion and phobos-ostranauts import only stable entry
points. Within phobos-rimworld, `tests/test_art_audit.py` reaches in furthest (six names).

## How a name changes

- **Adding a stable name** is new functionality (the middle number): add it here and to `STABLE` in `tests/test_library_api.py`
  in the same commit.
- **Changing or removing one**, or a keyword argument in the entry-point table, raises the first number, and the changelog says
  what each consumer must change. Moving a name from stable to internal counts as removing it.
- **Internal names change freely.** A release that changes one should still say so in its entry when a consumer is known to import
  it, and the consumer moves to the way out when it next touches that script.

## Limits

- Found by searching for `phobos_modkit` in the consumers' Python on 23 Nov 2026. phobos-kenshi and phobos-log import nothing;
  Phobos Scope had no local checkout to search. A repository that pins the kit later may import more: add it here when it does.
- The test checks that each name exists and that each entry point accepts the keywords listed; it does not check behaviour.
