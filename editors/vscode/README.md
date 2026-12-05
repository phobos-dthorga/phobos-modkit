# D'thorga Editor Link for VS Code

D'thorga Editor Link (dthorga) brings what the D'thorga tool kit knows about a mod repository into VS Code, and lets D'thorga
Companion follow along. **Not yet tested in VS Code on screen.** The whole design is in [docs/editors.md](../../docs/editors.md).

## Before you start

- **pygls must be installed** in the Python the add-on runs: `python -m pip install pygls==3.0.0`. Without it the add-on's log
  (**D'thorga: Show the Editor Link's log**) says so and nothing else happens.
- **The kit is found by itself** in a repository that pins it (`external/phobos-modkit`), or beside the open folder. Otherwise set
  **D'thorga Editor Link: Kit Folder**.
- **The first reading of a large repository takes a while** (about 20 seconds for phobos-rimworld): answers come once the log
  says "Ready".
- Works in VS Code 1.89 or newer, and in Cursor, VSCodium and Insiders.

## What it does

| Where | What you get |
| --- | --- |
| Def and Keyed XML files | The outline lists each Def and translation key. **F12** on a Def's name, a class it names, a parent or a key goes to where it is declared; **Shift+F12** lists everything that names it |
| C# files | **F12** on a DefOf field, `DefDatabase<T>.GetNamed("X")` or `"Key".Translate()` goes to the Def or the key. C# itself stays with your C# add-on |
| Hovering | What a name is, where it is declared and its first lines, its connections counted; a picture a Def names (`texPath`) |
| Above each class, method and Def | A line saying how many commits changed it, the newest changelog entry, and its connections. Pressing it opens that thing in Companion's Code map |
| While writing | The kit's findings underlined: words players read (information, or a faint hint for light ones), declared effects nothing reads and new copies of what is kept in one place (warnings). They report and never block |
| Right-click, **Open in D'thorga Companion** | Companion opens what the cursor is in |
| Moving around | With **Follow Along** on, Companion's Follow along panel shows what it knows of where you are |

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| D'thorga Editor Link: Python | empty (`python`) | The Python that runs the server |
| D'thorga Editor Link: Kit Folder | empty (found by itself) | The folder holding `phobos_modkit` |
| D'thorga Editor Link: Game | empty (from Companion's games list) | The game, for a folder the games list does not have |
| D'thorga Editor Link: Follow Along | on | Tells Companion which file and line you are at |

## Building and installing

```text
python editors/vscode/build.py
```

builds `dthorga-editor-link-<version>.vsix` in the kit's build folder (`%LOCALAPPDATA%\phobos-modkit\target\editors`, or the
folder `PHOBOS_MODKIT_BUILD` names), never in the repository. Install it in VS Code with **Extensions: Install from VSIX...** It is
not on the Marketplace.

## Limits

- A .vsix is not the same bytes twice: its packer stamps the time. What is inside is.
- Pictures on hover come from `file:` links; whether VS Code shows them in a hover is untested.
