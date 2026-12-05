# Editors: what the kit and D'thorga Companion know, inside VS Code and Visual Studio

**The owner asked on 5 Dec 2026** for integration between D'thorga Companion and VS Code, Visual Studio "or maybe even other IDEs":
"I really like how VS Code and I guess, by extension, Visual Studio, outlines your code and symbollically ties-in its informational
services with everything else." This is the design record, and the doc of the `lsp` command.

**State:** built in kit 1.182.0 and Companion 0.147.0 (5 Dec 2026). **Nothing here is tested in an editor on screen.**

## The idea in one paragraph

An editor's outline, Go to Definition and hover cards are not the editor's own: they come from a **language server**, a program the
editor starts and asks through the **Language Server Protocol** (LSP; Microsoft's open standard, spoken by VS Code, Visual Studio,
the JetBrains IDEs, Neovim, Zed, Helix and Sublime Text). The kit already reads how a repository's code fits together
([connections](connections.md)): names and where they are declared, calls, Harmony patches, and the names that cross between a
game's data files and its code. `lsp serve` hands that to any editor; a small add-on for each editor starts it. The same server
writes a small file D'thorga Companion watches, so the window can follow the editor, and the editor can open a place in the window.

```mermaid
flowchart LR
  E1[VS Code add-on] -- LSP over stdin/stdout --> S[kit: lsp serve]
  E2[Visual Studio add-on] -- LSP --> S
  E3[Rider, Neovim, Zed... later] -. LSP .-> S
  S --> G[(connections graph, data names, history, words, effects, guards)]
  S -- following.json / open.json --> C[D'thorga Companion]
  C -- Open in your editor --> E1
  C -- Open in your editor --> E2
```

## The four questions

| Question | Answer |
| --- | --- |
| What does it let the person do? | Read a Def file's outline; go from a defName, a class in a Def, a translation key or a DefOf field to where it is declared, and back; see on a hover or above a method what changed it, which changelog entries say why, what it calls and patches; see the kit's findings (words, effects, guards) as underlines while writing; open any place Companion shows in their own editor, and have Companion follow the file they are in |
| What does it stop them doing? | Searching by hand for where a Def or key is declared; switching to Companion and finding the same place again; learning only at the gate that a text or a declared effect is wrong |
| How does it change the way they work? | Companion's knowledge comes to the code instead of the other way round; the editor and the window move together |
| What outside the thing itself notices? | Companion (it follows, and opens what the editor asks), and the gate's own findings, which now show while writing. Nothing in any game |

No setting puts anything at risk: the server only reads, except the two small files it writes in Companion's own folder.

## The owner's choices (cards, 5 Dec 2026)

Each card as put, the chosen options first and marked.

**Which parts?** (several could be chosen) **All four chosen:**

1. **Open in your editor** (chosen; agent's recommendation): a button and key everywhere Companion shows a file and line; editors as a
   data table, every OS.
2. **A D'thorga language server** (chosen; agent's recommendation): one server in phobos-modkit that every LSP editor uses.
3. **Follow along** (chosen): Companion shows the history, tests and patches of whatever file is open in the editor.
4. **Switch on the MCP server** (chosen): the kit's `dthorga-reports` server ([mcp.md](mcp.md)) set up for Claude Code. **Done on
   5 Dec 2026** with `claude mcp add-json --scope user` (the command `mcp setup` prints); `claude mcp get` said "Connected".

**Which editors first?** Options were VS Code (agent's recommendation; also Cursor, VSCodium, Insiders), Visual Studio 2026/2022,
JetBrains Rider, and others by settings (Neovim, Zed, Helix, Sublime). **The owner's answer, in their words:** "We'll do VS Code and
Visual Studio 2026/2022 as actual implementations, tonight, while the rest, we'll just document for possibilities as something for
later on." So: **VS Code and Visual Studio built; Rider and the others documented** under [Editors for later](#editors-for-later).

**The language server's first slice?**

- **All three at once** (chosen).
- Jumps and outline (agent's recommendation): outline of Defs, Go to Definition and Find References between XML and C# (and Lua),
  texture preview on hover.
- Companion knowledge: hover cards and CodeLens with history, changelog entries, connections; clicks open Companion there.
- Kit findings: words checker, declared effects and code guards as underlines that report, never block.

**How should the server talk LSP?**

- **pygls** (chosen; agent's recommendation): pygls 3.0.0 with lsprotocol 2025.0.0, Apache-2.0 and MIT, from the Open Law Library
  ([github.com/openlawlibrary/pygls](https://github.com/openlawlibrary/pygls)). The kit's first Python library outside the standard
  library: the exception is stated in `AGENTS.md`, beside the two C# ones.
- Our own, like MCP: no new dependency, but LSP is far bigger than MCP.

## Agent choices (for the owner to revise)

| Choice | Why |
| --- | --- |
| **The server is in two layers**: `lsp/knowledge.py` works out every answer with the standard library only; `lsp/server.py` is the thin pygls part | The answers are tested on every machine and in CI without pygls; only the wiring needs it |
| **Without pygls, `lsp serve` says so in words and stops**; `lsp check` says what is there | The kit's other commands never need it |
| **It adds to an editor's own language support, never replaces it.** For C# the editor's own (Roslyn) still does names, outline and definitions; ours adds only what crosses into the game's data, the CodeLens and the findings. The outline is ours only for XML and the data files a game's table reads | Two outlines of the same C# file would be noise; Microsoft also says Visual Studio's LSP route is not for adding to C# |
| **Companion and the editor talk through two small files in Companion's own folder** (`editors/following.json`, `editors/open.json`), written whole and swapped in | No network port, no URL scheme to register, works on every OS; Companion only reads them |
| **What is slow is asked only when shown**: a CodeLens's history is worked out when the editor shows that lens (`codeLens/resolve`); findings run in the background after a save | `git log -L` per method costs about a second; a file has dozens |
| **The game comes from the games list** (the folder's entry), else the add-on's `game` setting, else none (no data names then, said in the hover) | Same source as every other part of Companion |
| **The kit is found by the add-on**: its own setting; else the opened folder's `external/phobos-modkit/python`; else a sibling `phobos-modkit/python`; else it says so | Every game repository pins the kit there already |
| **By name, an XML word counts only when it is an element's or attribute's whole value** | Read by name, "of", "far" and "town" in a Def's description were each some C# field's name (seen in phobos-rimworld's Beacons.xml, 5 Dec 2026) |
| **Light words findings are hints** (promise words, long texts, the same words twice: weight under 3 in `words.FINDINGS`), out of VS Code's problems list; the rest are information, effects and guards warnings | phobos-rimworld had 2,514 words findings in 371 files on 5 Dec 2026, most of them light: as information they would hide everything else |
| **An address only for a folder on the games list** | Companion knows a repository by its games list entry; any other address would open nothing |
| **The server keeps the editor's pipes for itself** and points its standard input and output at nothing before anything starts | Found in the end-to-end run: on Windows, a git started for a lens inherited the input pipe and waited as long as pygls read it, so the lens never came back |

## How it works

### The server: `python -m phobos_modkit lsp serve`

Started by an editor, never by a person; it reads stdin and writes stdout (LSP's own framing). What it answers:

| LSP request | Where | From |
| --- | --- | --- |
| `textDocument/documentSymbol` (outline) | XML, and data files a game's table reads | The graph's things declared in the file (Defs, abstract Defs) and the table's declarations (translation keys) |
| `textDocument/definition` | Every file the names readers read (XML, Lua, Python, TS, Rust by name; C# only for names the game's rules read, such as DefOf fields, `DefDatabase<T>.GetNamed("X")`, `"Key".Translate()`) | `code_names.read_by_name` and the game's data-names rules, on the editor's own text (unsaved changes included) |
| `textDocument/references` | The same | The graph's connections into the thing, and the data-names rules' references |
| `textDocument/hover` | The same | What the name is, where it is declared and its first lines, what it also stands for (a DefOf field's Def), its connections counted; a picture for a texture path (from the game's `editor.json`) |
| `textDocument/codeLens` + `codeLens/resolve` | Every file the graph places things in | Per thing: connections counted (cheap, at once); its history (the commits that changed its lines, and the newest changelog entry they wrote) when shown. Pressing a lens opens Companion's Code map on it |
| `textDocument/publishDiagnostics` | Files with findings | Words (`words.read`: what looks wrong in a text players read), declared effects (`effects.audit`: read by nothing, defined nowhere) and code guards (`code.guards.check`), each as an Information or Warning, never an Error |
| `workspace/symbol` | Everywhere | `connections.find` |
| `workspace/executeCommand` `dthorga.openInCompanion` | Everywhere | Writes `open.json` |
| Notification `dthorga/following` (from the add-on) | Everywhere | Writes `following.json` |
| Request `dthorga/here` (from the add-on, 1.190.0) | Everywhere | What the side panel shows for a place: the thing that holds the line, the name under the cursor, where it is declared, every other place that names it (up to 100, and how many more), the thing's history and connections, Companion's address. `{"outside": true}` for a file in no open folder |
| Notification `dthorga/state` (to the add-on, 1.190.0) | Each open folder | `reading`, `ready` or `failed`, with the words the log says, for the add-on's status bar and panel. An editor that does not know it ignores it |

### The files Companion reads (the contract)

Both live in `<Companion's data folder>/editors/` (`paths.companion_data`: `%LOCALAPPDATA%\org.phobosdthorga.companion` on Windows),
are UTF-8 JSON written to a temporary name and swapped in, and are only ever read by Companion.

`following.json`, the place the editor is at, written at most twice a second:

```json
{"schema": 1, "editor": "vscode", "at": "2026-12-05T10:00:00Z", "seq": 17,
 "repository": "phobos-rimworld", "game": "rimworld", "file": "src/PhobosRadio/Comps/CompRadio.cs", "line": 42, "column": 5,
 "thing": {"id": "cs:PhobosRadio.CompRadio.CompTick", "name": "CompRadio.CompTick", "kind": "method"}}
```

`open.json`, a request to open a place in Companion, written when the person presses **Open in D'thorga Companion** (a command,
or a CodeLens):

```json
{"schema": 1, "editor": "vscode", "at": "2026-12-05T10:00:03Z", "seq": 18,
 "address": "dthorga://codemap/rimworld?repository=phobos-rimworld&node=cs%3APhobosRadio.CompRadio.CompTick"}
```

`repository` is the folder's name as the games list holds it, `game` the games list's id for it, `file` relative with forward
slashes, `line` and `column` counted from 1. `thing` is null where no thing of the graph holds the line. `seq` only grows within one
server's run; Companion acts on an `open.json` whose `at` or `seq` is new. The `address` is one of Companion's own
([cross-links N3](../../phobos-companion/docs/cross-links.md)): Code map with a node when the place is in a thing, else Changes for
the repository.

### The add-ons

| Editor | Where | How it starts the server |
| --- | --- | --- |
| VS Code 1.89 or newer (and Cursor, VSCodium, Insiders) | `editors/vscode/` (TypeScript, Microsoft's `vscode-languageclient` 9.0.1) | For XML, C#, Lua and JSON files; sends `dthorga/following` half a second after the cursor settles; **Open in D'thorga Companion** in the editor's right-click menu and the command palette. [Its README](../editors/vscode/README.md) |
| Visual Studio 2022 17.14 or newer, and 2026 | `editors/visualstudio/` (C#, Microsoft's VisualStudio.Extensibility, its `LanguageServerProvider`) | For XML, JSON and Lua (C# left out: Microsoft says the route is not for languages Visual Studio already has); **Open in D'thorga Companion** on the Tools menu. [Its README](../editors/visualstudio/README.md) says what Visual Studio's language client shows |

Each add-on's settings: `python` (the Python to run), `kitFolder` (the folder holding `phobos_modkit`), `game` (when the games list
has no entry for the folder), `followAlong` (on: sends the place to Companion). In VS Code they are under **D'thorga Editor Link**.

**What differs in Visual Studio** (the add-on's agent read Microsoft's table of what its language client supports, page of 1 Jun
2026): outline, definitions, references, hover, workspace symbols and the findings (in the Error List) are supported; **CodeLens is
not**, so a thing's history there comes through Companion's Follow along. Its model has no way to send a message of one's own to the
server, so the add-on passes the messages through itself and adds `dthorga/following` and the command between them. Whether hover
and Go to Definition light up in Visual Studio's own XML editor, which is not a language-server document type, is open until it is
tried; the README gives the fallback. 17.14 rather than 17.9: the settings the add-on reads first came in 17.14's packages.

### Companion's half (0.147.0)

- **Open in your editor**: every place Companion shows a file and line in one of the listed repositories has a button for it and a
  key; the editors are data (`config/editors.json` in Companion): how each is found on Windows, Linux and macOS and the arguments
  that open a file at a line. Settings, Look and keys or its own Editors tab, chooses which; the first found is used until one is
  chosen. The host opens only files inside a listed repository.
- **Follow along**: a panel that shows what Companion knows about the place in `following.json` (the thing, its history and
  changelog entries, its connections, the test rows that name it), and takes the window to any `open.json` request.

Details are in Companion's design record.

## Buttons for everything, and two key sets (1.190.0)

The owner, 6 Dec 2026, after **Shift+E** in Companion opened the right file in VS Code: "we need to make more of it accessible by
just 'clicking things' or through the use of buttons ... I have trouble with shortcuts, especially ones that span the keyboard, and
the keyboard I have now ... requires the use of an 'Fn' key just for *anything* involving F1 <-> F12", then: "we should have two
types of shortcuts, available! The current for people who have no to little accessibility issues, and another available for those
like me ... It'd be toggleable in settings."

### The four questions

| Question | Answer |
| --- | --- |
| What does it let the person do? | Everything the Editor Link offers, by clicking: go to where a name is declared, see every place that names it, go back, list what a file holds, find by name, open a thing in Companion, switch Follow along, choose the keys. And, if they like keys, use a set that never needs Fn, an F-key or three keys at once |
| What does it stop them doing? | Nothing. The usual keys keep working in either set. The easier set takes Alt+D, W, B, X, S, Q and A in the editor, so VS Code's menu-bar letters for those (Alt+S, Selection) open through the mouse instead |
| How does it change the way they do things? | The D'thorga panel at the side follows the cursor and is all buttons; hover cards end in three buttons; a D'thorga button at the top right of each file and the status bar open one labelled menu; every button names its key in the set in use |
| What outside it notices? | D'thorga Companion: "Open in Companion" from any of them, and Follow along switched from the panel. Companion has the same choice of keys (0.148.0, its own record) |

### The owner's cards (6 Dec 2026)

| Question | Options offered | Chosen |
| --- | --- | --- |
| For the easier key set, what kind of key press is easiest on your hands? | **Alt + a near letter** (the thumb on Alt, a finger on a letter on the left); One key, then another (a lead press, then a letter); Buttons only, keys off | **Alt + a near letter** |
| Where should the "Easier keys" switch be? | **D'thorga Companion**; **VS Code add-on**; Visual Studio add-on | **Companion and the VS Code add-on** |

### What was built

| Where | What |
| --- | --- |
| **The D'thorga panel** (the dragon's eye in the side bar, "Here") | The thing at the cursor (click: go to where it starts), the name under the cursor, **Open it in D'thorga Companion**, *Where it's declared*, *Named in N other places* (each a button), its connections, *Changed in N commits* (each opens Companion), the kit's findings in the file (each goes to its line), and *Things to do*: every action below, labelled, with its key. Buttons along its top: Follow along on/off, Keys, the D'thorga menu |
| **Hover cards** | Three buttons under our cards: **Go to it**, **Where it's named**, **Open in Companion**. Added by the add-on, never by the server, which serves every editor |
| **The line above each method and Def** | As before, pressing it opens Companion; now it says so when the mouse is over it |
| **A D'thorga button** at the top right of each XML, C#, Lua and JSON file, the **status bar** ("D'thorga", with reading, ready or not running), and **right-click** | One labelled menu: go to where it's declared, show every place that names it, go back, open in Companion, list what this file holds, find a Def or method by name, show the panel, Follow along, keys, the log, start again |
| **The `D'thorga Editor Link: Keys` setting** | **Usual keys** (default) or **Easier keys**, also from the panel's keyboard button. The easier set is bound under `config.dthorgaEditorLink.keys == 'easier'` |

| Action | Usual keys (VS Code's own) | Easier keys |
| --- | --- | --- |
| Go to where it's declared | F12 | **Alt+D** |
| Show every place that names it | Shift+F12 | **Alt+W** |
| Go back to where I was | Alt+Left | **Alt+B** |
| List what this file holds | Ctrl+Shift+O | **Alt+X** |
| Find a Def or method by name | Ctrl+T | **Alt+S** |
| Open it in D'thorga Companion | (none) | **Alt+Q** |
| The D'thorga menu | (none) | **Alt+A** |

`tests/test_lsp.py` holds the easier set to the owner's card: every key is Alt and one letter the left hand reaches (Q W E R T A S
D F G Z X C V B, 1 to 5), never bound twice, and the keys the buttons show are the keys bound.

### Agent choices (for the owner to revise)

- **Alt+B for back, not Alt+Z**: Alt+Z is VS Code's own word-wrap key, which the owner may use.
- **The usual set adds no keys of ours**: Open in Companion and the menu have none there, so nothing clashes for someone else.
- **The panel asks the server again half a second after the cursor rests**, the same wait as Follow along; an older answer that
  arrives late is dropped. The first answer in a session takes a few seconds (the references index is built once).
- **Visual Studio gets no new buttons this round**: its right-click menu already has Go To Definition and Find All References, and
  Open in D'thorga Companion stays on its Tools menu. Placing ours in its right-click menu needs Visual Studio's own menu ids, which
  were not checked; that, and a panel of its own, are for later.

## Editors for later

The server is the same for every editor; only the starting differs. **Not built, not tried**; each is a settings snippet or a small
add-on once the owner picks it up.

| Editor | What it would take | Notes |
| --- | --- | --- |
| JetBrains Rider (and IntelliJ IDEA, PyCharm, WebStorm) | A small plugin on JetBrains' own LSP API (in every IntelliJ-platform IDE since 2023; free in the fallback tier since 2025.2; open-sourced in 2026.2), or Red Hat's free LSP4IJ plugin with a hand-made server entry and no plugin of ours | [JetBrains' LSP API](https://plugins.jetbrains.com/docs/intellij/language-server-protocol.html); Rider is free for non-commercial use. An older Rider-only plugin for RimWorld Defs exists (Garethp's RimworldDevelopment) |
| Neovim | `vim.lsp.config('dthorga', { cmd = { 'python', '-m', 'phobos_modkit', 'lsp', 'serve' }, cmd_env = { PYTHONPATH = '<kit>/python' }, filetypes = { 'xml', 'cs', 'lua', 'json' } })` then `vim.lsp.enable('dthorga')` (0.11 or newer) | Follow along needs a few lines of Lua sending `dthorga/following` on `CursorHold` |
| Zed | A small extension (Zed starts language servers only from extensions) | |
| Helix | `languages.toml`: a `[language-server.dthorga]` with the same command, added to the XML, C# and Lua languages | No follow along without a plugin system |
| Sublime Text | The LSP package's client settings, the same command | |

## Prior art

- **RWXML Language Server** ([zzzz465/rwxml-language-server](https://github.com/zzzz465/rwxml-language-server)): a VS Code
  extension for RimWorld Defs that reads the game's own assembly for completion. One listing says the repository was archived in
  Feb 2024; another shows a push in late 2025. Ours differs in reaching every game through the data-names tables, and in carrying
  Companion's own knowledge (history, changelog entries, findings). Completion of a Def's fields, its strength, is not ours yet.
- **Rider RimworldDevelopment** (Garethp): Find Usages on XML Defs, in Rider only.

## What was checked, 5 Dec 2026

- **The server, end to end over standard input and output**, from a stand-in editor on phobos-rimworld (pygls 3.0.0 in a test
  Python on K:, Companion's folder pointed at a scratch folder): ready in about 20 seconds; the outline of `Beacons.xml`; Go to
  Definition and Find References from `"PhobosFarming_GizmoHarvest".Translate()` to its Keyed line; a hover with the key's own line;
  25 lenses, one resolved to "Changed in 1 commit, last 2026-11-19: Mark any growing zone as a paddock for machines · Holds 5" in
  0.12 s; both Companion files written with the right thing; findings for 371 files; a clean shutdown.
- **`tests/test_lsp.py`** on a made-up mod, with and without pygls; the add-ons' message and setting names held to the server's.
- **Both add-ons build**: VS Code's `.vsix` (119 KB) with its TypeScript checked; Visual Studio's with no warnings, its DLL the same
  bytes at two commits, and its message passing tried against a stand-in server.

## What was checked, 6 Dec 2026 (1.190.0)

- **`dthorga/here` and `dthorga/state`** from a stand-in editor on phobos-rimworld: `reading`, then `ready` after 16 s; at
  `"PhobosFarming_GizmoHarvest".Translate()` the property that holds it, the Keyed line that declares it and the other places that
  name it (the first answer in 5.7 s, while the references index was built); at a Def's name the Def and the code that names it;
  `{"outside": true}` for a file in no open folder.
- **The VS Code add-on's TypeScript checks and packs** (128 KB). The panel, buttons, menu and keys have not been seen in VS Code.

## Limits

- **Seen on screen by the owner (6 Dec 2026)**: Shift+E in Companion opening the right file in VS Code. Nothing else yet: no
  editor has shown one of the server's answers to the owner, and the Visual Studio add-on has never run inside Visual Studio.
- **The owner's VS Code is 1.89** (May 2024, the copy in Program Files): the add-on is built to work there; nothing needs a newer
  one.
- **The first reading of a large repository takes time** (about 20 seconds for phobos-rimworld); until then answers are empty, and
  the log says "Ready" when they come. After a save the graph is looked at again in the background, three seconds after saves stop.
- **pygls must be installed** in the Python the add-on runs (`python -m pip install pygls==3.0.0`). Companion's own runtime does not
  carry it yet: adding it to the installer, pinned by hash, is the next step for players of Companion.
- **The .vsix files are not built to the same bytes twice**: a .vsix is a zip, and its tools stamp the time into it (the build rule
  asks for it where a toolchain allows; neither packer offers it). What is inside is the same.
- The add-ons are not on the VS Code Marketplace or Visual Studio Marketplace: publishing is the owner's to decide. Until then they
  install from the `.vsix` file.

<!-- command-docs:start -->
<!-- command-docs:end -->

## Reports and options

<!-- generated: options lsp -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `serve` | Answers an editor on standard input and output; the editor's add-on starts it itself. Started by an editor's add-on, never by a person's press; writes only editors/following.json and editors/open.json in D'thorga Companion's folder. | writes |
| `check` | Whether the language server has what it needs, for a folder: pygls, the games list, the game's tables, the kit's checks and D'thorga Companion's folder. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | `check` | the folder an editor would open (default: the current folder) |  |
| `--game VALUE` | `check` | the game, when the games list has no entry for the folder |  |
| `--json` | `check` | print JSON instead of Markdown |  |
| `--no-redact` | `check` | show the home folder instead of ~ |  |

[Common options](common-options.md) explains `--root`, `--game`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
