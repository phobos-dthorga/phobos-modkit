# Game tools: a game's own tools apart from the kit

For whoever makes D'thorga Companion's installer, and whoever sends out a fix to a game's tools between its releases. The owner's
request (3 Dec 2026, "Slice #5", and by card: "Fetched when wanted", and own updates "Yes, on its own"): the plain Companion holds no
tools only one game's modders use; they are fetched when wanted, and can be updated without a new Companion. How the Companion uses
them is in phobos-companion's `docs/plugins.md`.

## Read this first

- **The kit's repository never comes apart.** Every command is here, as always. Only the installer's copy is cut, by `split`.
- **A kit that has a game's tools never looks at a package of them**, so what the Companion fetched changes nothing in a repository.
- **A package joins only a kit it was checked with.** Those are named in it. A kit of another version refuses it by not being named.
- **A new file in `games/rimworld/` goes into the package by itself.** One that tools for any game need is named under `stays` in
  `games/packages.json`; a test fails when something that stays loads something that goes.
- **Signing is the owner's alone**: agents, tests and CI never run `sign` with House D'thorga's key.
- **`publish` sends nothing.** It writes a folder of a repository; committing and pushing it is what makes it public.

## What goes and what stays

`games/packages.json` says it, for each game whose tools come apart. Today that is RimWorld.

| | In the plain kit | In RimWorld's package |
| --- | --- | --- |
| Commands | Every command for any game | All `rimworld-...` commands |
| Modules | Those the commands for any game use: reading and changing the mod list, the game's folders, its Workshop pages | All the others |
| Compiled tools | The assembly reader and the names reader | The XML indexer (saves) and the heap reader (looking inside a running game) |

Project Zomboid, Ostranauts, Kenshi and Workers & Resources have only an adapter each, so nothing of theirs comes apart.

## How the kit finds a package

A package unpacked is a folder laid out as the kit is: `games/<game>/` and `tools/`. Which folders are in use comes from
`PHOBOS_MODKIT_GAMES` (a list, as `PATH` is; empty for none), else `game-tools/in-use.json` in the Companion's own folder, which is how
an AI program's server finds them. `game_packages.py` adds them to where Python looks for `phobos_modkit.games`, so every import reads
as it did, and to where compiled tools are looked for.

## A fix to a game's tools, without a new Companion

1. Fix it in `games/<game>/` and release the kit as usual. **Only files that go into the package may be part of it**: a change to
   anything else reaches people only with a new Companion.
2. Put the kit that installed Companions carry beside it, whole, at its version: `git worktree add K:\...\kit-1.169.0 v1.169.0`.
3. `programs bundle --out TOOLS`, then `game-tools pack rimworld --tools TOOLS --for-kit K:\...\kit-1.169.0 --out OUT`. It runs the kit's
   tests of the game on each pair, and makes nothing when one fails.
4. **The owner signs it**: `game-tools sign FILE --sign KEYFILE`.
5. On the owner's word: `game-tools publish FILE --into PHOBOS-COMPANION\plugins`, then commit and push. Each Companion that uses them
   has them within about a day.

To take one back: `plugins withdraw --plugin org.phobosdthorga.tools.rimworld --version X.Y.Z --why "..." --into ...\plugins`, then commit and
push. Companions then use the one they were made with.

## Examples

```text
python -m phobos_modkit game-tools split --out C:\full\path\runtime
python -m phobos_modkit game-tools check DthorgaRimWorldTools-1.170.0.zip --with-kit K:\kits\1.169.0
```

## Reports and options

<!-- generated: options game-tools -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `split` | Cuts this kit for an installer: the plain kit, its tools, and each game's own package. Builds the kit's tools and fills the folder named. | writes |
| `pack` | Makes one game's package from this kit, checked with each other kit named. Runs the kit's own tests on each pair, then writes one file. | writes |
| `check` | Whether a package works with a kit: its modules, its commands, and the kit's tests of the game. Runs the kit's own tests on the pair, in a temporary folder. | runs other programs |
| `sign` | Signs a package, so that a Companion takes it from the public list by itself. Signs with House D'thorga's key, which is the owner's alone. | only the owner runs it |
| `publish` | Puts a signed package into a public list's folder, in place of an older one it replaces. Writes the list and its copy of the package in the folder named; sends nothing. | writes |
| `fetch` | Fetches a package the public list names, checked against it, into the kit's cache. GitHub's raw files, keyless; keeps the package in the kit's cache. | reads public pages online |
| `release` | Fetches the package a release came with, held to its size and hash, into the kit's cache. GitHub's release files, keyless; keeps the package in the kit's cache. | reads public pages online |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--out VALUE` | `split` | the folder to fill (a full path): kit/, tools/ and packages/. Required. |  |
| `--tools VALUE` | `split` | ready-built tools to use (a `programs bundle` folder); without it they are built |  |
| `GAME` | `pack` | the game's folder in the kit, such as rimworld |  |
| `--tools VALUE` | `pack` | the ready-built tools (a `programs bundle` folder). Required. |  |
| `--for-kit FOLDER` | `pack` | another kit's repository it must work with, at the version an installed Companion carries (repeatable) |  |
| `--out VALUE` | `pack` | where the file goes (default: the folder you are in) | `.` |
| `FILE` | `check` | the package |  |
| `--with-kit FOLDER` | `check` | the kit's repository, whole, at that version. Required. |  |
| `FILE` | `sign` | the package; it is written again, signed |  |
| `--sign KEYFILE` | `sign` | the private key file; the signer asks for its password. Required. |  |
| `--signer VALUE` | `sign` | Tauri's tauri.js, or its program (default: tauri on the path) |  |
| `FILE` | `publish` | the signed package |  |
| `--into VALUE` | `publish` | the list's folder (the repository's plugins/). Required. |  |
| `GAME` | `fetch` | the game, as the list says |  |
| `VERSION` | `fetch` | its version, as the list says |  |
| `--source VALUE` | `fetch`, `release` | OWNER/REPO; for the list, then :FOLDER when it isn't in plugins/. Required. |  |
| `--cache VALUE` | `fetch`, `release` | the kit's cache folder (default: the setting, then the temporary folder) |  |
| `--refresh` | `fetch` | ask GitHub for the list again even when the last answer is under a day old |  |
| `FILE` | `release` | the file's name on the release |  |
| `--tag VALUE` | `release` | the release's tag, such as v1.0.0. Required. |  |
| `--sha256 VALUE` | `release` | the hash it must have. Required. |  |
| `--bytes N` | `release` | the size it must have. Required. |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- [Common options](common-options.md) explains `--cache`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## What `check` does

It makes a folder of its own and puts the pair together there, the kit cut as an installer would carry it. Then:

1. The plain kit offers none of the game's commands, and every module of the package loads.
2. Every report that kit's own tools offered is still there, with the same effect, surface, scope and options, so the Companion that
   asks for it isn't let down. Something new is fine.
3. With the repository the package was made from at hand, the kit's tests of the game run on the pair: those named for it and those that
   load its modules.

**What it can't show** is whether a report's answer still says what a page of an older Companion reads from it. A changed answer is for
a new Companion.

## A package's file

A ZIP: `pack.json`, `signature` when it is signed, then the files. The same content always packs to the same bytes.

| Field of `pack.json` | What it is |
| --- | --- |
| `format` | 1 |
| `id` | `org.phobosdthorga.tools.<game>`: what the public list withdraws it by |
| `game`, `name` | The game's folder here, and its name as people know it |
| `version` | The kit it was cut from |
| `kits` | The kits it was checked with, its own version among them |
| `files` | Each file's `path`, `size` and `sha256` |

On the public list (`list.json`), `gameTools` names each with its `file`, `bytes` and `sha256`.

**For a next game**: a row in `games/packages.json`, a `games/<game>/commands.py`, and two lines in its `__init__.py` as RimWorld's has.
