# The in-game guide: a player guide shown in the game, from the same pages

`guide` reads a repository's player guide, written once in Markdown, as the game's in-game guide will show it. At every install
and upload the game's renderer turns the pages into the game's own files and ships each page with the mod that owns it, so the
guide in the game is the guide on the web, never a second copy that falls behind. Read by a game repository's gate (`guide check`),
by its install script and uploads (through the welcome files), and by anybody asking which pages the game gets.

The in-game half (the guide window, the key that opens a selected thing's page, the marks for pages read and things in a colony) is
D'thorga Framework's, from 0.718.0. Its design is phobos-rimworld's `docs/development/in-game-guide.md`.

## Read this first

- **A repository opts in with `config/guide.json`**; without it the guide is off and nothing changes.
- **Every page needs a row in the index's table**: the column named `page` (by default "Chapter") links to the page, and the column
  named `owner` (by default "Mod or area") names the mod. **The first product name in that cell owns the page**, by
  `config/products.json`'s names, so "Example Kitchen, with Example Garden" ships with Example Kitchen. A page with no row is refused:
  add one, or list it under `exclude`.
- **A page says what it covers in a comment the web never shows**: `<!-- guide covers: ExampleKettle, ExampleKettle_* at the-stove -->`.
  Names or patterns (`*` for any run of letters), then the heading's anchor the guide opens at for them. Without `at`, the page's "Read
  this first" section, else its top. A page may have several such lines, and one naming a heading the page lacks is refused.
- **Never committed.** The files are made afresh at every install and upload, from what is committed, like the welcome kit's.
- **What the game cannot draw is left out**: Mermaid diagrams and HTML comments. Code blocks stay, as plain text.
- **A link to another page of the guide stays a link** (with its section). A link to anything else becomes the web copy of that file,
  under `web`, or the site it names. A link to a picture is left out.
- **The revision changes whenever a page's words do** (a hash of its file), so the game can mark pages changed since a player
  last read them with no number for anybody to keep.

## config/guide.json

```json
{"schemaVersion": 1, "folder": "docs/player-guide", "index": "README.md",
 "columns": {"page": "Chapter", "owner": "Mod or area"},
 "exclude": ["README.md", "tested-in-game.md"], "web": "https://github.com/OWNER/REPO/blob/main/"}
```

| Key | What it says | Default |
| --- | --- | --- |
| `folder` | The guide's folder, relative to the repository | required |
| `index` | The index page in that folder, holding the table | `README.md` |
| `columns` | The table's two headings: `page` links to each page, `owner` names its mod | Chapter, Mod or area |
| `exclude` | Pages the game does not get (the index itself, pages about installing or testing) | none |
| `web` | Where the repository's files are on the web, for links to anything outside the guide | none: such links are left out |

## Whole and up to date

Two reports say what the guide lacks (1.380.0), each from keys of `config/guide.json`'s own:

```json
"coverage": {"game": "rimworld", "mods": "mods/*", "leaveOut": {"ExampleTest_*": "a test stand"},
             "windows": {"files": "src/**/*.cs", "name": "GuideName => \"([^\"]+)\""}},
"code": {"kettles": ["src/Kettles", "mods/**/Kettle*.xml"]},
"readAgain": {"kettles": "2026-12-31"}
```

- **`guide coverage` lists every thing a player meets that no covers line names**, and fails while there is one, for a gate. `leaveOut`
  names those that need no page, each with why; a row that leaves out nothing fails too. `windows` finds the names windows give, where the
  game's guide opens from a window's title. It also lists covers lines that name nothing of ours.
- **`guide stale` lists the pages with commits, since the page last changed, to what they tell about**: the files of the things their covers
  lines name, and whatever `code` adds. It never fails. **For a page that still holds, write the day under `readAgain`.** A commit that
  changed more than half the pages at once is a sweep, and does not count as bringing a page up to date.
- **RimWorld's things** are buildings, items, plants, vehicles, research, work types and floors with a label
  (`games/rimworld/guide_things.py`). Patches are not read, and without the game installed, neither are things under the game's own parents.
- **Another game needs** `games/<game>/guide_things.py`, with `game_folder` and a `read` that returns a `coverage.Reading`.

## What is read

| Markdown | In the game |
| --- | --- |
| `# Title` | The page's title; the first paragraph under it is its lead |
| `##` and deeper | Sections, each with GitHub's anchor (a repeated heading gets `-1`, `-2`); an `<a id="...">` before a heading gives it that anchor too |
| Paragraphs | Text, wrapped lines joined |
| `-` and `1.` lists | Bullets and numbered steps, nested up to three deep |
| Tables | A table, empty cells kept in place. The first column of pictures alone gives each row its picture (1.352.0); any other such column is left out |
| `![words](path)`, `<img src>` | A picture, shipped with the page |
| `**bold**` | Bold; every other mark (italics, code spans, HTML) is taken away |
| Links, inline and by reference | Buttons under the block |

## RimWorld

`games/rimworld/guide.py` writes the pages a mod owns into `Defs/PhobosGuide.xml`, one `Phobos.Framework.Guide.PhobosGuideDef` a
page (`PhobosGuide_<page>`), and each picture under `Textures/PhobosGuide/`, by its path in the guide's folder. **A row's picture
that is a mod's own texture is named, not copied**: the game shows the loaded mod's, and none without that mod. Its words are
translated with DefInjected, like any Def's. The repository's `.gitignore` should leave out `mods/*/Defs/PhobosGuide.xml` and
`mods/*/Textures/PhobosGuide/`.

<!-- generated: options guide -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | Every page the game gets, with its mod, sections, covers and pictures. | reads only |
| `show` | One page as the game gets it. | reads only |
| `check` | What stops the guide being read or shipped. Fails when the guide cannot be read or a picture it names is missing; for a gate. | reads only |
| `coverage` | The things a player meets that no page covers. Fails while a thing a player meets has no page and no reason for having none; for a gate. | reads only |
| `stale` | The pages older than what they tell about. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository (default: the current folder) | `.` |
| `PAGE` | `show` | the page, by its file's name without .md |  |
| `--game VALUE` | `coverage`, `stale` | the game's folder (else its environment variable, the settings file, its usual place) |  |
| `--settings VALUE` | `coverage`, `stale` | a JSON settings file with the game's path |  |
| `--no-game` | `coverage`, `stale` | read only the repository, as where the game is not installed |  |
| `--commits N` | `stale` | how many commits to name for a page (default 3) | `3` |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- A path left out is looked for in the order [settings](settings.md) explains: an environment variable, the repository's own settings file, the central settings file, then the default.
- [Common options](common-options.md) explains `--root`, `--game`, `--settings`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
