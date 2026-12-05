# D'thorga Editor Link for Visual Studio

**D'thorga Editor Link** (dthorga) is a small Visual Studio extension. It starts the D'thorga language server from phobos-modkit
(`python -m phobos_modkit lsp serve`) when a game's data file is open, so Visual Studio can show what the kit knows about it, and it
links Visual Studio with D'thorga Companion: Companion follows the place you are at, and **Open in D'thorga Companion** takes
Companion to it. The design and the server are in [docs/editors.md](../../docs/editors.md).

**Not yet tested in Visual Studio.** It builds, and its link to the server was run against a stand-in server outside Visual Studio;
nothing here has been seen on screen.

## Before you start

- **Visual Studio 2022 version 17.14 or newer, or Visual Studio 2026.** Not 17.9 to 17.13: 17.14's packages are the first with
  settings an extension can offer, and 17.14 is the last feature release of Visual Studio 2022, so an updated Visual Studio 2022 has it.
- **pygls must be installed in the Python it runs**: `python -m pip install pygls==3.0.0`. Without it the server says so and stops;
  the reason is in the Output window.
- **The server starts when an XML, JSON or Lua file is opened.** Not for C# (see [Files it starts for](#files-it-starts-for)).
- **Change a setting, then restart Visual Studio**: settings are read when the server starts. After a failed start the extension
  stays off until Visual Studio restarts.
- **What it says goes to the Output window**, pane **D'thorga Editor Link** (View, Output, "Show output from").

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
| **Python** | The Python that runs the server: a full path, or a name found on PATH | Empty: `python` |
| **Kit folder** | The folder holding `phobos_modkit` (phobos-modkit's `python` folder) | Empty: found (below) |
| **Game** | The game's id (for example `rimworld`), for a folder D'thorga Companion's games list does not hold | Empty: the games list decides |
| **Follow along** | Tells D'thorga Companion where the caret is | On |

**How the kit is found** when Kit folder is empty: from the folder Visual Studio opened (its workspace folders), then the folder of
the file being edited, and each folder above them, the first of: its own `external/phobos-modkit/python`, a `phobos-modkit/python`
beside it, or its own `python` (phobos-modkit itself). It must hold `phobos_modkit/lsp`. When none is found, the Output window says so
and how to set it.

The server is started with `PYTHONPATH` set to the kit folder (ahead of any `PYTHONPATH` already set), `PYTHONIOENCODING=utf-8`,
and the kit folder as its working folder. Visual Studio's `initialize` gets `initializationOptions` `{"editor": "visualstudio"}`,
plus `"game"` when the Game setting is set.

## What it does

- **The language server**: Visual Studio's own LSP client talks to the server; everything Visual Studio supports (below) comes
  from it with nothing more from us.
- **Follow along**: when the caret has stayed still for half a second, it sends the notification `dthorga/following` with
  `{"uri", "line", "character"}` (0-based), in every text file, C# included, once the server is running.
- **Open in D'thorga Companion** (Tools menu, when a file is open): sends `workspace/executeCommand` `dthorga.openInCompanion`
  with `[{"uri", "line", "character"}]` for the caret. If the server is not running it says why.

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

So in Visual Studio a thing's history is reached through **Open in D'thorga Companion**, not a lens. Hover pictures (texture
previews) are unknown until tried. The table is Microsoft's; it does not say which Visual Studio version it describes, and newer
versions may support more: the capabilities line in the Output window is the true answer for the version you run.

## Limits

- **Not yet tested in Visual Studio**, in either version.
- **Microsoft marks three of the APIs it uses as previews** (language server provider, settings, Output window: `VSEXTPREVIEW_*`,
  suppressed in the project file). They may change in a later Visual Studio. The installer shows the extension as a preview.
- **Follow along on a caret move alone is unconfirmed.** Microsoft documents the text view listener as reacting "when the user or
  another extension modifies the document". If moving the caret does not count, Companion follows when a file is opened or edited.
  Switching between open tabs without moving the caret sends nothing.
- **Settings are read when the server starts.** A change takes effect after Visual Studio restarts. Where Tools, Options shows
  them in Visual Studio 2022 (its newer Options pages) is unchecked.
- **The `.vsix` is not the same bytes twice**: Visual Studio's packer stamps a time-based `cacheTag` and random ids into
  `extension.json`, `catalog.json` and `manifest.json`, and zip times. `DThorgaEditorLink.dll` itself is built to the same bytes
  (checked, 5 Dec 2026, at two `SourceRevisionId`s).
- **It carries Microsoft's assemblies.** The `.vsix` includes the VisualStudio.Extensibility libraries and their dependencies, as
  every extension of this kind does (about 3.8 MB). Microsoft's own are under Microsoft's Visual Studio add-ons licence; the .NET
  libraries are MIT.
- **Not on the Visual Studio Marketplace**: publishing is the owner's to decide.
