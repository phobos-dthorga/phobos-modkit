# D'thorga Editor Link for Visual Studio

**D'thorga Editor Link** (dthorga) is a small Visual Studio extension. **Every action it offers is a button**: no key needs an F-key,
Fn or a chord across the keyboard. It starts the D'thorga language server from phobos-modkit (`python -m phobos_modkit lsp serve`)
when a game's data file is open, and links Visual Studio with D'thorga Companion. The design and the server are in
[docs/editors.md](../../docs/editors.md).

## The buttons

**Turn the toolbar on once: View, Toolbars, D'thorga.** Visual Studio hides a new toolbar until you tick it.

| Where | What is there |
| --- | --- |
| **The D'thorga toolbar** | What to do here, D'thorga: Here, D'thorga: Handoffs, Go to where it's declared, Show every place that names it, Go back to where I was, Open in D'thorga Companion, List what this file holds, Find a Def or method by name, Turn Follow along on or off |
| **Right-click in the editor** | What to do here, Go to where it's declared, Show every place that names it, Go back to where I was, Open in D'thorga Companion. They sit beside Visual Studio's own Go To Definition |
| **Extensions, D'thorga** | Every action, the log and Start the Editor Link again |
| **The D'thorga: Here window** (View, Other Windows, or the toolbar) | What the kit knows of the place the caret rests on, every row a button. Its own small toolbar: What to do here, Open in Companion, Follow along, the log |
| **The D'thorga: Handoffs window** (View, Other Windows, or the toolbar) | The work saved in D'thorga Companion for a session to take, each with its buttons |
| **Tools** | Open in D'thorga Companion, where it has always been |

What each one does:

| Button | What it does |
| --- | --- |
| **What to do here** | A list of every action below, each a big labelled button. Press one: the list closes and it runs |
| **Go to where it's declared** | Jumps to the Def, key or class the name at the caret stands for. Several places: a list to pick from |
| **Show every place that names it** | A list of every file and line that names it; each line is a button that goes there |
| **Go back to where I was** | Back from the last jump a D'thorga button made (up to 50 jumps). Visual Studio's own jumps go back with its View, Navigate Backward |
| **Open in D'thorga Companion** | Companion opens its page for the thing at the caret |
| **List what this file holds** | The Defs and keys in a Def or data file, each a button. For C#, Visual Studio's own Edit, Go To, Go To Member |
| **Find a Def or method by name** | Type part of a name; then a list of what matches, each a button |
| **Turn Follow along on or off** | Switches the Follow along setting, and says which it is now |
| **Show the Editor Link's log** | Its last 300 lines, newest first, as text you can select and copy |
| **Start the Editor Link again** | Stops the server and lets Visual Studio start it afresh |
| **D'thorga: Here** | Opens the window below |
| **D'thorga: Handoffs** | Opens the window of handoffs, below that |

**The D'thorga: Here window** asks the server again half a second after the caret rests, as VS Code's side panel does:

- **At the file, line**: the thing that holds the line (press: go to where it starts), the name at the caret, and **Open it in
  D'thorga Companion**.
- **Where it's declared**: each place a button.
- **Named in N other places**: each a button, the line's own text under it; past 100, a button for the whole list.
- **Connections**: how many, in words.
- **Changed in N commits**: date and why; press one to open its history in Companion.
- **Things to do**: every action, as buttons.

The first answer in a session takes a few seconds (the server reads the repository once). The kit's findings are not in the window:
Visual Studio shows them in its Error List.

**The D'thorga: Handoffs window** (0.3.0) lists what **Hand off** on Companion's Designs page saved, newest first, and follows the
queue by itself. It docks beside D'thorga: Here. Each handoff has four buttons:

- **Copy**: the prompt, to paste into a session. Its first line tells the session to mark it taken, so copying alone changes nothing.
- **Read the prompt**: as a read-only Markdown file, in Visual Studio's editor.
- **Open the record at its rows**: the design it follows, at its row; a list to pick from when it has several.
- **Mark taken**: takes it off the list, as "the owner, in Visual Studio".

It needs the server running, as every button does, and a tool kit of 1.306.0 or newer.

**No keyboard shortcuts are added** (the owner chose easier keys for Companion and VS Code only).

## Before you start

- **Visual Studio 2022 version 17.14 or newer, or Visual Studio 2026.** Not 17.9 to 17.13: 17.14's packages are the first with
  settings an extension can offer, and 17.14 is the last feature release of Visual Studio 2022, so an updated Visual Studio 2022 has it.
- **The easiest way: install D'thorga Companion.** It carries its own Python with everything the server needs (pygls included), and
  the extension finds it by itself (see [Which Python runs the server](#which-python-runs-the-server)). Otherwise **pygls must be
  installed in the Python it runs**: `python -m pip install pygls==3.0.0`.
- **The server starts when an XML, JSON or Lua file is opened.** Not for C# (see [Files it starts for](#files-it-starts-for)).
- **Change a setting, then press Start the Editor Link again** (or restart Visual Studio): settings are read when the server starts.
- **What it says goes to the Output window**, pane **D'thorga Editor Link** (View, Output, "Show output from"), and its last lines
  to the **Show the Editor Link's log** button.

## Install

1. Build it (next section), or take the `.vsix` someone built.
2. **Close every Visual Studio window.**
3. Double-click `DThorgaEditorLink.vsix` and follow the installer. It names Visual Studio 2022 and 2026 if both are installed.
4. Start Visual Studio and open a folder or solution of a D'thorga repository.

To remove it: Extensions, Manage Extensions, Installed.

## Build

From this folder, with the .NET SDK (8 or newer; 11 is used here):

```text
dotnet build -c Release
```

The `.vsix` lands outside the repository, in the kit's build folder (`dotnet/Directory.Build.props`, imported by this folder's
`Directory.Build.props`):

```text
<build folder>\dotnet\bin\DThorgaEditorLink\Release\net8.0-windows8.0\DThorgaEditorLink.vsix
```

where `<build folder>` is `PHOBOS_MODKIT_BUILD` when set, else `%LOCALAPPDATA%\phobos-modkit\target`. NuGet's packages go to
NuGet's own folder in your profile. Nothing is built inside the repository.

## Settings

Tools, Options; search for **D'thorga**. Read when the server starts.

| Setting | What it does | Default |
| --- | --- | --- |
| **Python** | The Python that runs the server: a full path, or a name found on PATH | Empty: chosen (below) |
| **Kit folder** | The folder holding `phobos_modkit` (phobos-modkit's `python` folder) | Empty: found (below) |
| **Game** | The game's id (for example `rimworld`), for a folder D'thorga Companion's games list does not hold | Empty: the games list decides |
| **Follow along** | Tells D'thorga Companion where the caret is | On |

**How the kit is found** when Kit folder is empty: from the folder Visual Studio opened (its workspace folders), then the folder of
the file being edited, and each folder above them, the first of: its own `external/phobos-modkit/python`, a `phobos-modkit/python`
beside it, or its own `python` (phobos-modkit itself). It must hold `phobos_modkit/lsp`. When none is found, the Output window says so
and how to set it.

### Which Python runs the server

The extension tries these in order, and the log says which it chose and why:

1. **The Python setting**, when set: that Python, with the kit from Kit folder or the open folder.
2. **`python` from PATH**, when a kit is found and `python -c "import pygls"` succeeds within 5 seconds.
3. **D'thorga Companion's own Python and kit**, when Companion has written `editors\runtime.json` in its folder
   (`%LOCALAPPDATA%\org.phobosdthorga.companion`): version 1, and its Python file exists. The log says "Using D'thorga Companion's own
   Python (Companion version)". That Python ignores `PYTHONPATH`, so its own kit is always the one used.
4. **Otherwise as before**: `python` from PATH with the kit found, and the server says what it lacks; or, with no kit, the problem in
   words. Both say: install D'thorga Companion, which carries everything the server needs, or set the Python setting.

The server is started with `PYTHONPATH` set to the kit folder (ahead of any `PYTHONPATH` already set), `PYTHONIOENCODING=utf-8`,
and the kit folder as its working folder. Visual Studio's `initialize` gets `initializationOptions` `{"editor": "visualstudio"}`,
plus `"game"` when the Game setting is set.

## What it does

- **The language server**: Visual Studio's own LSP client talks to the server; everything Visual Studio supports (below) comes
  from it with nothing more from us.
- **Follow along**: when the caret has stayed still for half a second, it sends the notification `dthorga/following` with
  `{"uri", "line", "character"}` (0-based), in every text file, C# included, once the server is running.
- **Open in D'thorga Companion**: sends `workspace/executeCommand` `dthorga.openInCompanion` with `[{"uri", "line", "character"}]`
  for the caret. If the server is not running it says why.
- **The buttons ask the server themselves.** VisualStudio.Extensibility (17.14) has no way for an out-of-process extension to run
  one of Visual Studio's own commands (Go To Definition, Find All References, Navigate Backward, Go To Member, Go To All). So the
  buttons send the server's own requests (`textDocument/definition`, `textDocument/references`, `textDocument/documentSymbol`,
  `workspace/symbol`, `dthorga/here` for the Here window, and `dthorga/handoffs`, `dthorga/takeHandoff` and `dthorga/handoffRecord` for the
  Handoffs window) and open the place with Visual Studio's document API. They work in C# files
  too, once the server is running, because the server reads a file it was not given from disk. Visual Studio's own commands still
  work as ever for what its language client shows.

**How the two messages reach the server.** VisualStudio.Extensibility (17.14 and 18.12 alike) has no way for an extension to send
a message of its own to its language server: `LanguageServerProvider` only hands Visual Studio a pipe. So the extension keeps the
pipe itself (`ServerLink.cs`): it passes every message between Visual Studio and the server through whole, writes its own two
between them, and keeps back from Visual Studio the answers to its own requests (their ids start `dthorga-`). It also starts the
server only when Visual Studio's `initialize` arrives, so it can look for the kit from the folder Visual Studio opened, and it
writes what Visual Studio's client offers (its `capabilities`) to the Output window at every start.

## Files it starts for

| Files | How | Why |
| --- | --- | --- |
| XML (Defs, Keyed files) | Visual Studio's own `XML` document type | Keeps Visual Studio's XML editor |
| JSON | Visual Studio's own `JSON` document type | Keeps Visual Studio's JSON editor; some games' data is JSON |
| Lua | Our own document type for `.lua`, on Microsoft's language server base | Visual Studio has no Lua language service of its own |
| C# | **Left out** | Below |

**Why not C#.** Microsoft: "The intent of the LSP and support for it in Visual Studio is to onboard language services that aren't
part of Visual Studio product. It's not intended to extend existing language services (like C#) in Visual Studio"
([Adding an LSP extension](https://learn.microsoft.com/visualstudio/extensibility/adding-an-lsp-extension)); the new model's page
says "Don't use LSP for languages already supported by Visual Studio (C#, VB, C++)"
([Language Server Provider](https://learn.microsoft.com/visualstudio/extensibility/visualstudio.extensibility/language-server-provider/language-server-provider)),
and its FAQ warns that adding to a language Visual Studio already serves works "but not all features will work properly". C#
would also start the server in every C# solution. What the server adds for C# (the game's names in code, the CodeLens) is the
smaller part, and CodeLens does not reach Visual Studio anyway (below). Follow along still works in C# files.

**Whether XML and JSON light up is not known yet.** The Rust sample and Microsoft's guide give a language server its own document
type based on `LanguageServerBaseDocumentType` (`code-languageserver-preview`); the old model's guide says a content type "must
derive from" the LSP base. XML and JSON are Visual Studio's own types, not based on it. The server should start for them, and the
Error List should take its findings, but hover, Go to Definition and the outline may not show in Visual Studio's XML editor. The
first run will tell; if they do not show, the choice is between a D'thorga type of our own for `.xml` (which would take XML files
from Visual Studio's XML editor) and leaving XML to VS Code.

## What Visual Studio's LSP client supports

From Microsoft's table, [Adding an LSP extension: supported features](https://learn.microsoft.com/visualstudio/extensibility/adding-an-lsp-extension#language-server-protocol-supported-features)
(page updated 1 Jun 2026), for what our server answers:

| LSP | Our server uses it for | Visual Studio |
| --- | --- | --- |
| `textDocument/documentSymbol` | The outline of a Def file | Yes |
| `textDocument/definition` | Go to Definition between XML, C# and Lua | Yes |
| `textDocument/references` | Find All References | Yes |
| `textDocument/hover` | Hover cards | Yes; whether Markdown and pictures render is not in the table (the Output window's capabilities line shows `hover.contentFormat`) |
| `textDocument/publishDiagnostics` | Words, declared effects and code guards | Yes: the Error List ([Language Server Provider, step 6](https://learn.microsoft.com/visualstudio/extensibility/visualstudio.extensibility/language-server-provider/language-server-provider)) |
| `workspace/symbol` | Search across the repository | Yes |
| `workspace/executeCommand` | Open in D'thorga Companion | Yes (our command sends it itself) |
| `textDocument/codeLens`, `codeLens/resolve` | History and connections above a thing | **No** (blank in the table): no CodeLens in Visual Studio |
| `client/registerCapability` | | **No** |
| `window/showMessage`, `window/logMessage` | | Yes |

So in Visual Studio a thing's history is reached through the **D'thorga: Here** window and **Open in D'thorga Companion**, not a
lens. Hover pictures (texture
previews) are unknown until tried. The table is Microsoft's; it does not say which Visual Studio version it describes, and newer
versions may support more: the capabilities line in the Output window is the true answer for the version you run.

## Limits

- **The buttons, menus, toolbar and window have never been seen.** Where Visual Studio puts the right-click entries (group
  `IDG_VS_CODEWIN_NAVIGATETOLOCATION`, beside Go To Definition) and how the window's dark theme looks are unchecked.
- **The buttons need the server running**, which starts with the first XML, JSON or Lua file opened. Before that they say so.
- **Go back knows only our own jumps.** Visual Studio's View, Navigate Backward knows its own.
- **Start the Editor Link again** turns the provider off and on (its `Enabled`, which tells Visual Studio at once). That Visual
  Studio starts it again at once for the open files is expected, not seen.
- **Microsoft marks three of the APIs it uses as previews** (language server provider, settings, Output window: `VSEXTPREVIEW_*`,
  suppressed in the project file). They may change in a later Visual Studio. The installer shows the extension as a preview.
- **Follow along on a caret move alone is unconfirmed.** Microsoft documents the text view listener as reacting "when the user or
  another extension modifies the document". If moving the caret does not count, Companion and the D'thorga: Here window follow when a file is opened or edited.
  Switching between open tabs without moving the caret sends nothing.
- **Settings are read when the server starts.** A change takes effect after Start the Editor Link again, or a restart of Visual
  Studio. Follow along is read each time. Where Tools, Options shows
  them in Visual Studio 2022 (its newer Options pages) is unchecked.
- **The `.vsix` is not the same bytes twice**: Visual Studio's packer stamps a time-based `cacheTag` and random ids into
  `extension.json`, `catalog.json` and `manifest.json`, and zip times. `DThorgaEditorLink.dll` itself is built to the same bytes
  (checked, 5 Dec 2026, at two `SourceRevisionId`s).
- **It carries Microsoft's assemblies.** The `.vsix` includes the VisualStudio.Extensibility libraries and their dependencies, as
  every extension of this kind does (about 3.8 MB). Microsoft's own are under Microsoft's Visual Studio add-ons licence; the .NET
  libraries are MIT.
- **Not on the Visual Studio Marketplace**: publishing is the owner's to decide.
