# Pictures: whether the pictures of our own screens are older than the code that draws them

A game can take pictures of a repository's own screens (in phobos-rimworld, the UI kit's gallery, when RimWorld is started with an
argument), for the guides that show them. This command says which sets of those pictures are older than their code, for an agent,
a repository's gate report and the owner.

## Read this first

- **It never fails a gate.** A stale set is a reason to take its pictures again, never a fault (the owner's card of 6 Dec 2026:
  "the game takes them, the gate checks"). Pictures may lag behind the code for a while; the guides that show them say so.
- **In a gate, use `--gate` in a step marked `"advisory": true`** ([the gate](gate.md)): it prints one line per set that is not
  fresh and exits 1 when there is one, and the gate shows those lines as a note and still passes.
- **The game takes the pictures; `take --apply` only starts it.** The set names its game and the argument that starts its picture
  run; the game writes into a staging folder in the kit's cache (no spaces to quote, nothing half-written in the repository) and
  closes itself, and `take` then copies what it wrote into the set's folder. Refused while the game runs.
- **A change still in the working tree counts too**: a set whose sources were changed and not committed shows as "changed, not
  committed", so a session sees it before its commit makes the set stale.
- **The player's own log, saves, settings and mod list are kept** (1.194.0): the game runs on a data folder of its own in the
  staging folder (`data`: the player's mod list and settings copied in, the sound off), and under [game-runs](game-runs.md)' log
  guard, which puts the player's Player.log and Player-prev.log back exactly afterwards and keeps the run's own in `logs`.
- **Taking them uses the graphics card and starts the game with the owner's mod list**: only on the owner's word, never while they
  play; the night queue they run may do it.

## Examples

```text
python -m phobos_modkit pictures list --root ../phobos-rimworld              # every set: fresh, stale, never taken, missing
python -m phobos_modkit pictures list --root ../phobos-rimworld --set ui-kit # one set
python -m phobos_modkit pictures list --root ../phobos-rimworld --json       # for the Companion
python -m phobos_modkit pictures list --root ../phobos-rimworld --gate       # one line per set not fresh, for an advisory gate step
python -m phobos_modkit pictures take --root ../phobos-rimworld --set ui-kit          # what a run would start, and where it copies
python -m phobos_modkit pictures take --root ../phobos-rimworld --set ui-kit --apply  # starts the game; it takes them and closes
```

## Reports and options

<!-- generated: options pictures -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | Each set of pictures: fresh, stale, never taken, or with pictures missing. | reads only |
| `take` | Starts the set's game so it takes its pictures, then copies them into the set's folder. Starts the game, which writes into the kit's cache; then copies its pictures into the set's folder. | runs other programs, with `--apply` |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository whose config/pictures.json lists the sets. Required. |  |
| `--set VALUE` | `list` | only the set of this name |  |
| `--gate` | `list` | for an advisory gate step: one line per set that is not fresh, and exit 1 when there is one |  |
| `--set VALUE` | `take` | the set to take. Required. |  |
| `--apply` | `take` | start the game and copy the pictures; without it, what it would do |  |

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
      "take": "pictures take --set ui-kit --apply",
      "game": "rimworld",
      "argument": "-dthorga-kit-pictures={folder}"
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
| `game` | Optional, for `take`: the game to start, as `mod-list games` names it; its own program is started |
| `argument` | Optional, for `take`: the argument that starts the game's picture run, with `{folder}` where the staging folder goes |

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

`list` reads the repository's list, the folders it names and git's log and status for the sources, and writes nothing.

`take` without `--apply` only says what it would start. With `--apply` it empties its own staging folder's pictures (in the kit's
cache, `pictures/REPOSITORY/SET`), starts the game's own program with the set's argument, waits up to 30 minutes for the game to
close itself, then copies the pictures its `pictures.json` names, and that file, into the set's folder. It never writes to the
game's folders.

## Failures and exit codes

| Code | When |
| --- | --- |
| 0 | The report was printed, whatever the sets' states; with `--gate`, every set is fresh |
| 1 | With `--gate` only: a set is not fresh, and its line was printed |
| 2 | The command line was wrong |
| 3 | Refused: `config/pictures.json` is missing or malformed, or `--set` names no set; for `take`, the set names no game or argument, the game's program is not found, the game is running, it did not close within 30 minutes, or it closed without writing `pictures.json` (its log says why) |

## Limits

- It compares times, not pixels: a change to a source that draws nothing new still makes a set stale.
- It knows only the pictures `pictures.json` names; a piece the game should have taken and did not is the game's to list.
- A next game needs only its own picture run writing `pictures.json`, and a row in its repository's `config/pictures.json`.
