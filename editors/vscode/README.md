# D'thorga Editor Link for VS Code

D'thorga Editor Link (dthorga) brings what the D'thorga tool kit knows about a mod repository into VS Code, and lets D'thorga
Companion follow along. **Every action has a button**, and the keys come in two sets: VS Code's usual ones, or an easier set that
never needs Fn, an F-key or three keys at once. The whole design is in
[docs/editors.md](../../docs/editors.md).

## Before you start

- **pygls must be installed** in the Python the add-on runs: `python -m pip install pygls==3.0.0`. Without it the status bar says
  "D'thorga: not running", and the add-on's log (the D'thorga panel's **Show the Editor Link's log** button) says why.
- **The kit is found by itself** in a repository that pins it (`external/phobos-modkit`), or beside the open folder. Otherwise set
  **D'thorga Editor Link: Kit Folder**.
- **The first reading of a large repository takes a while** (about 20 seconds for phobos-rimworld): the status bar says
  "D'thorga: reading" until then, and a tick when it is ready.
- Works in VS Code 1.89 or newer, and in Cursor, VSCodium and Insiders.

## Where the buttons are

| Where | What you click |
| --- | --- |
| **The D'thorga panel**: the dragon's eye in the bar down the left | What the cursor is in, with a button for each place: where it is declared, every other place that names it, the commits that changed it (each opens Companion), the kit's findings in the file. Under **Things to do**, every action, labelled. Along its top: Follow along on or off, the keys, the D'thorga menu |
| **Hovering over a name** | The card ends in **Go to it**, **Where it's named** and **Open in Companion** |
| **The line above each class, method and Def** | How many commits changed it, the newest changelog entry, its connections. Clicking it opens that thing in Companion |
| **The D'thorga button** at the top right of a file, **"D'thorga" in the status bar**, or **right-click** | One menu of every action, each with its key |

## Handoffs waiting for a session

**Handoffs**, under "Here" in the D'thorga side bar, lists what **Hand off** on Companion's Designs page saved, newest first.
Click one to read its prompt. Open its arrow for the buttons (they are also on the right-click menu, and on **D'thorga: Handoffs
waiting for a session** in the command palette):

| Button | What it does |
| --- | --- |
| **Copy** | The prompt, to paste into a session. Its first line tells the session to mark it taken, so copying alone changes nothing |
| **Start in Claude Code** | A new Claude Code panel with the prompt filled in. **Nothing is sent until you press Enter.** The first time, VS Code asks whether Claude Code may open the link: **Open**, and tick the box not to be asked again. Shown only with the Claude Code extension installed |
| **Open the record at its rows** | The design it follows, at its row; a list to pick from when it has several |
| **Mark taken** | Takes it off the list, as "the owner, in VS Code" |

The list follows the queue by itself; **Look for handoffs again** is at its top. The last ten taken are folded under **Taken**.

## Screen notes for a session

**Screen notes**, under "Handoffs", lists what you flagged or asked in Companion (**Something's off**, **Ask a session**) that no
session has dealt with. Click one to read what a session is given. A note you marked **may change** shows a pencil, and its files.

| Button | What it does |
| --- | --- |
| **Copy** | The note as words for a session |
| **Start in Claude Code** | A new Claude Code panel with the note filled in. **Nothing is sent until you press Enter** |
| **Look at its picture** | The page as it was |

## What it knows

| Where | What you get |
| --- | --- |
| Def and Keyed XML files | Each Def and translation key in VS Code's Outline (in the Explorer). Where a Def's name, a class it names, a parent or a key is declared, and everything that names it |
| C# files | From a DefOf field, `DefDatabase<T>.GetNamed("X")` or `"Key".Translate()` to the Def or the key. C# itself stays with your C# add-on |
| Hovering | What a name is, where it is declared and its first lines, its connections counted; a picture a Def names (`texPath`) |
| While writing | The kit's findings underlined: words players read (information, or a faint hint for light ones), declared effects nothing reads and new copies of what is kept in one place (warnings). They report and never block |
| Moving around | With **Follow Along** on, Companion's Follow along panel shows what it knows of where you are |

## Keys

Choose with **D'thorga Editor Link: Keys**, or the keyboard button at the top of the D'thorga panel. The usual keys keep working in
either set.

| Action | Usual keys | Easier keys |
| --- | --- | --- |
| Go to where it's declared | F12 | Alt+D |
| Show every place that names it | Shift+F12 | Alt+W |
| Go back to where I was | Alt+Left | Alt+B |
| List what this file holds | Ctrl+Shift+O | Alt+X |
| Find a Def or method by name | Ctrl+T | Alt+S |
| Open it in D'thorga Companion | (none) | Alt+Q |
| The D'thorga menu | (none) | Alt+A |

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| D'thorga Editor Link: Keys | Usual | Usual keys, or easier keys (Alt and a letter on the left) |
| D'thorga Editor Link: Follow Along | on | Tells Companion which file and line you are at. Also a button on the panel |
| D'thorga Editor Link: Python | empty (`python`) | The Python that runs the server |
| D'thorga Editor Link: Kit Folder | empty (found by itself) | The folder holding `phobos_modkit` |
| D'thorga Editor Link: Game | empty (from Companion's games list) | The game, for a folder the games list does not have |

## Building and installing

```text
python editors/vscode/build.py
```

builds `dthorga-editor-link-<version>.vsix` in the kit's build folder (`%LOCALAPPDATA%\phobos-modkit\target\editors`, or the
folder `PHOBOS_MODKIT_BUILD` names), never in the repository. Install it in VS Code from the Extensions view's **...** menu,
**Install from VSIX...** It is not on the Marketplace.

## Limits

- A .vsix is not the same bytes twice: its packer stamps the time. What is inside is.
- Pictures on hover come from `file:` links; whether VS Code shows them in a hover is untested.
- The easier keys take Alt+S from VS Code's menu bar (Selection): that menu still opens with the mouse.
