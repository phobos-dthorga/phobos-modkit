# Screen notes: what the owner flagged or asked about in D'thorga Companion

One of the three [owner queues](owner-queues.md), which says how they all work. The Companion writes the notes; agent sessions
read and resolve them.

## Read this first

- **Agent sessions read the open notes at the start of a session** in any repository the Companion shows: `python -m
  phobos_modkit screen-notes list`. Each note's picture is `picture.png` in its folder; read it to see the page as the owner saw it.
- **One start-up hook in the owner's own Claude settings brings them to every session by itself** (1.263.0; the owner, 15 Dec
  2026: their note on the Mods page reached no session working in the game's repository, and by card, "One hook in my own
  settings", since only 3 of 23 repositories pin the kit). `screen-notes brief --root DIR --session-start` takes wherever the
  session opened: inside a listed repository (a worktree included) it prints the open notes on that repository's game's pages,
  and every game's for **D'thorga Companion's own repository**, since any note may be the Companion's to fix; in the games list's
  root but no listed repository, every open note; anywhere else, nothing. A note from a page with no game is told everywhere, list or none
  (1.377.1). The shared rule is in `rules/every-session.md`. **A repository needs no hook of its own**: one that has
  one (from 1.261.0) drops it, so the notes are not told twice.
- **`brief --root REPO` without `--session-start`** (1.261.0) is for a look by hand: an unlisted folder gets every note.
- **A long page's picture comes in parts** (Companion 0.187.0): `picture.png` first, then `picture-2.png`, `picture-3.png` and on,
  top to bottom, each about as tall as it is wide, so a reader that fits a picture to its window keeps the words readable. `show`
  and `list --json` name them all (`pictures`); read every part.
- **The owner may paste a line naming one note**, copied by the Companion: `screen-notes show ID` prints that note whole, with the
  text of the part it is about, so nothing has to be read off the picture.
- **A note may be a question** (`kind` `question`, 1.166.0): answer the owner, and give the answer to `resolve --how` too, so the
  Companion shows it beside the question.
- **A note marked May change lets a session change the files it names without asking first** (1.340.0; the owner's card of 23 Dec
  2026, "The note says 'may change'"). `list`, `show` and `brief` say which files, in which repository. The session takes the claim
  `screen note ID` first, changes only those files, and says in its answer what it changed and in which version; anything else it
  raises as before. The rule is in `rules/every-session.md`. **One thing wrong with a mark and there is none**: a file outside the
  repository, an empty list, a name that is no repository's.
- **Resolving never deletes.** `resolve` writes `resolved.json` beside the note, saying how it was dealt with; `reopen` removes that
  file again. The owner can look back at every note.
- **The folder is not a setting.** Notes live in the Companion's own folder (`screen-notes`), where the Companion writes them;
  `PHOBOS_SCREEN_NOTES` names another folder, for tests only.

## Examples

```text
python -m phobos_modkit screen-notes list            # open notes, newest first
python -m phobos_modkit screen-notes list --all      # dealt-with notes too
python -m phobos_modkit screen-notes show 20261203-051200   # one note whole, with the page's own text
python -m phobos_modkit screen-notes resolve 20261119-101500 --how "Moved the legend under the chart (Companion 0.22.1)"
python -m phobos_modkit screen-notes reopen 20261119-101500
python -m phobos_modkit screen-notes brief --root ../phobos-rimworld   # what a session there is told as it starts
```

The start-up hook, once, in the owner's own `~/.claude/settings.json`, run from this kit's own checkout (`KIT` is its folder):

```json
{"hooks": {"SessionStart": [{"hooks": [
  {"type": "command", "command": "cd \"KIT/python\" && python -m phobos_modkit screen-notes brief --root \"$CLAUDE_PROJECT_DIR\" --session-start 2>/dev/null || true"}]}]}}
```

## Reports and options

<!-- generated: options screen-notes -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | The open notes, newest first. | reads only |
| `show` | One note whole: its words, the page's own text and where its picture is. | reads only |
| `resolve` | Marks a note dealt with, saying how. Writes resolved.json beside one note; nothing is deleted. | writes |
| `reopen` | Marks a dealt-with note open again. Removes one note's resolved.json, so it is open again. | writes |
| `brief` | The open notes on a repository's game's pages, for a session's start; nothing when none. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--all` | `list` | the dealt-with notes too |  |
| `ID` | all but `list`, `brief` | the note's name, as list shows it |  |
| `--how VALUE` | `resolve` | how it was dealt with, or the answer to its question, in a sentence or two. Required. |  |
| `--root VALUE` | `brief` | the repository (default: the current folder) | `.` |
| `--every-game` | `brief` | every open note, whatever game its page showed: for D'thorga Companion's own repository, which draws them all |  |
| `--session-start` | `brief` | for one hook in the owner's own settings: `--root` is wherever the session opened; outside the owner's repositories, by the games list, only a note from a page with no game is told |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

### A note's folder

`screen-notes/<id>/`, the id being the local time it was taken (`20261119-101500`, with `-2` and so on when two land in one
second):

| File | Written by | Holds |
| --- | --- | --- |
| `picture.png` | the Companion | the whole page, or the part asked about, scrolled parts included, as it was when the key was pressed |
| `note.json` | the Companion | `format`, `time`, `game`, `page`, `address`, `words`, `version`, `window`; since 1.166.0 `kind` (`off` or `question`) and `shown` (the text of the part it is about, or empty); since 1.340.0 `mayChange`, only where the owner ticked it: `repository`, its name, and `files`, 1 to 50 paths inside it; and `editing`, only where the page has a text editor: `name`, `source`, `unsaved`, `cut` |
| `resolved.json` | `screen-notes resolve` | `format`, `time`, `how` |

## Outputs

Add `--json` for the envelope: `data.notes` holds, for each note, `id`, `time` (UTC), `game`, `page`, `address` (the Companion's
`dthorga://` address of the page), `words` (may be empty), `kind` (`off` unless the note says `question`), `shown` (may be empty), `mayChange` (`repository`, `files`, or null), `editing` (`name`, `source`, `unsaved`, `cut`, or null), `version` (the Companion's), `window` (`width`, `height`), `picture`
(its path, or null), `folder` and `resolved` (`time`, `how`, or null); `data.open` counts the open ones. `show` adds `data.give`, a session's prompt.
