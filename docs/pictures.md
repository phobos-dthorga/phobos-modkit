# Pictures: whether the pictures of our own screens are older than the code that draws them

A game can take pictures of a repository's own screens (in phobos-rimworld, the UI kit's gallery, when RimWorld is started with an
argument), for the guides that show them. This command says which sets of those pictures are older than their code, for an agent,
a repository's gate report and the owner.

## Read this first

- **It never fails a gate.** A stale set is a reason to take its pictures again, never a fault (the owner's card of 6 Dec 2026:
  "the game takes them, the gate checks"). Pictures may lag behind the code for a while; the guides that show them say so.
- **In a gate, use `--gate` in a step marked `"advisory": true`** ([the gate](gate.md)): it prints one line per set that is not
  fresh and exits 1 when there is one, and the gate shows those lines as a note and still passes.
- **The game takes the pictures; this command never does.** It reads the `pictures.json` the game writes beside them, and git.
- **A change still in the working tree counts too**: a set whose sources were changed and not committed shows as "changed, not
  committed", so a session sees it before its commit makes the set stale.
- **Taking them uses the graphics card and starts the game**: ask the owner first, or leave it to the night queue they run.

## Examples

```text
python -m phobos_modkit pictures list --root ../phobos-rimworld              # every set: fresh, stale, never taken, missing
python -m phobos_modkit pictures list --root ../phobos-rimworld --set ui-kit # one set
python -m phobos_modkit pictures list --root ../phobos-rimworld --json       # for the Companion
python -m phobos_modkit pictures list --root ../phobos-rimworld --gate       # one line per set not fresh, for an advisory gate step
```

## Reports and options

<!-- generated: options pictures -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | Each set of pictures: fresh, stale, never taken, or with pictures missing. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository whose config/pictures.json lists the sets. Required. |  |
| `--set VALUE` | all | only the set of this name |  |
| `--gate` | all | for an advisory gate step: one line per set that is not fresh, and exit 1 when there is one |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

### The repository's list: `config/pictures.json`

```json
{
  "schemaVersion": 1,
  "sets": [
    {
      "name": "ui-kit",
      "folder": "docs/modding/images/kit",
      "sources": ["src/PhobosFramework/Kit"],
      "what": "The D'thorga UI kit's pieces, for the modders' guide.",
      "take": "start RimWorld with -dthorga-kit-pictures=FOLDER"
    }
  ]
}
```

| Field | What it is |
| --- | --- |
| `name` | The set's name, for `--set` and the report |
| `folder` | Where its pictures live, from the repository's root |
| `sources` | The paths whose changes make the pictures stale; empty means only "never taken" and "missing" are reported |
| `what` | Optional: a line saying what the pictures are for |
| `take` | Optional: how to take them again, shown for every set that is not fresh |

### What the game writes: `FOLDER/pictures.json`

`taken` (an ISO time; UTC when it names no zone), `pieces` (each a `KEY.png` in the folder), and any other text fields the game
adds (phobos-rimworld writes `framework`, its version), shown as `made_by`.

## Outputs

The Markdown names each set's state, when its pictures were taken and when its code last changed; for each set that is not fresh,
the missing pictures, the uncommitted changes and how to take them again. The JSON envelope's `data.sets` holds one object per set:
`name`, `folder`, `state`, `taken`, `changed`, `pieces`, `missing`, `uncommitted`, `made_by`, `what`, `take`.

### The states

| State | Meaning |
| --- | --- |
| `fresh` | Taken after the last commit to its sources, every picture there, nothing uncommitted |
| `stale` | Its sources were committed after the pictures were taken |
| `changed, not committed` | Taken after the last commit, but its sources have changes in the working tree |
| `pictures missing` | `pictures.json` names a picture that is not in the folder |
| `never taken` | The folder holds no readable `pictures.json` |

## Effects

Reads the repository's list, the folders it names and git's log and status for the sources. Writes nothing; never starts a game.

## Failures and exit codes

| Code | When |
| --- | --- |
| 0 | The report was printed, whatever the sets' states; with `--gate`, every set is fresh |
| 1 | With `--gate` only: a set is not fresh, and its line was printed |
| 2 | The command line was wrong |
| 3 | Refused: `config/pictures.json` is missing or malformed, or `--set` names no set |

## Limits

- It compares times, not pixels: a change to a source that draws nothing new still makes a set stale.
- It knows only the pictures `pictures.json` names; a piece the game should have taken and did not is the game's to list.
- A next game needs only its own picture run writing `pictures.json`, and a row in its repository's `config/pictures.json`.
