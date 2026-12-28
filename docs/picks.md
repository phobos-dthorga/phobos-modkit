# Picks: the pictures and sounds waiting for the owner to pick one

One of the three [owner queues](owner-queues.md), which says how they all work. D'thorga Companion's Picks page reads and answers
them.

## Read this first

- **A repository's art tools offer a pick whenever they make tries for the owner to choose from** (`picks offer`, or the `offer`
  function): an id, a title, picture or sound, the file in use (if any) and each try's file. It lives in the repository's
  `config/picks.json`, committed with the tries' records. Offering the same id again replaces it, for tries made again;
  a pick of the other kind under that id (a sound where a picture waits) is refused, so each kind needs ids of its own.
- **Apply a pick, then settle it in the same commit**: export the chosen try and record it as the repository records its art, then
  `picks settle` removes the pick ([owner queues](owner-queues.md)).
- **"none" is an answer too**, usually with words: what to try next.
- **An answer may pick several tries, ranked** (1.302.0; the owner, 22 Dec 2026: "the ability to choose multiple things" and "the
  ability to rank those multiple choices, too"), and says what the owner meant by them, their choice each time: **`use: "top"`**,
  the first ships and the rest are runners-up, liked in that order, to steer the next tries; **`use: "all"`**, every one ships, as
  variants (a sound's several takes, a picture that varies at random), in that order. `pick` is always the top one, so a tool
  that reads one pick still reads the right one; **a tool that applies picks reads `ranked` and `use` too**, and one that cannot
  ship variants yet says so and ships the top one. "none" is never ranked beside a try.
- **Cards that ship as the same file are one pick** (1.125.0; the owner's choice "One pick per file"): give each the same `slot`,
  the file it ships as. Answering one answers the others of its slot with "none", saying which was picked.
- **A slot is one file with its ending, never a folder** (1.349.0): two sheets given one folder counted as one pick, and picking
  one refused the other unseen. `offer` and `check` refuse a folder. **Leave `slot` out for a sheet of several things**, or
  anything a session has to put in. A folder already in the file is read as no slot, so each card stands alone.
- **A pick already in the game settles by itself** (1.125.0; "Settle it by itself"): `picks settle --applied` removes every
  answered pick whose picked try is the file in use, byte for byte, with the other cards of its slot. D'thorga Companion's Picks
  page runs it when it reads.
- **`list` with no `--root` reads every repository on the games list** (1.125.0; "Every repository on the games list"), and says
  which, naming one with no `config/picks.json`; with no games list, the current folder.
- **A path may be anywhere on this PC**, since tries are often made outside the repository (a working folder on another drive); a
  relative path is the repository's own. The list says whether each file is there. A program shows only the files the list names.

## Examples

```text
python -m phobos_modkit picks list --root ../phobos-rimworld
python -m phobos_modkit picks answer --root ../phobos-rimworld --id billy-kettle --pick 3
python -m phobos_modkit picks answer --root ../phobos-rimworld --id billy-kettle --pick none --words "the spout is still hidden"
python -m phobos_modkit picks answer --root ../phobos-rimworld --id billy-kettle --pick 5 --pick 3 --use all
python -m phobos_modkit picks offer --root ../phobos-rimworld --file pick.json
python -m phobos_modkit picks settle --root ../phobos-rimworld --id billy-kettle
```

## Reports and options

<!-- generated: options picks -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | Every pick, waiting ones first, with any answer. | reads only |
| `answer` | Records the owner's pick. Appends the owner's pick to the Companion's picks file. | writes |
| `offer` | Adds or replaces one waiting pick. Adds a waiting pick to the repository's config/picks.json. | writes |
| `settle` | Removes a pick once its answer is applied. Removes an applied pick, or with `--applied` every one in the game, from the repository's config/picks.json. | writes |
| `check` | The gate's step: exit 1, with the reader's reason, when it would refuse config/picks.json. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | `list` | a repository (repeatable; default: every repository on the games list, else the current folder) |  |
| `--root VALUE` | `answer` | the repository the pick belongs to. Required. |  |
| `--id VALUE` | `answer` | the pick. Required. |  |
| `--pick VALUE` | `answer` | the chosen try's id, or 'none' (say why with `--words`); repeat it for several, best first. Required. |  |
| `--use VALUE` | `answer` | with several: 'top', the first ships and the rest steer the next tries, or 'all', every one ships, as variants | `top` |
| `--words VALUE` | `answer` | anything the owner added |  |
| `--root VALUE` | all but `list`, `answer` | the repository. Required. |  |
| `--file VALUE` | `offer` | a JSON file holding one pick, as config/picks.json holds them. Required. |  |
| `--id VALUE` | `settle` | the pick (or `--applied`) |  |
| `--applied` | `settle` | every answered pick whose try is in the game, byte for byte |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

### The file: `config/picks.json`

```json
{"schemaVersion": 1,
 "grounds": [{"name": "Soil", "colour": "#5C4C3A"}, {"name": "Dark stone", "colour": "#303034"}],
 "picks": [
   {"id": "billy-kettle", "title": "The billy kettle", "kind": "picture",
    "inUse": "mods/Thing/Textures/Kettle.png",
    "tries": [{"id": "3", "label": "Try 3", "path": "K:/art/cards/kettle/export/billy-kettle-3.png", "note": "4 loose specks"}],
    "context": "A redraw: the old one's spout was hidden.", "from": "assets/thing/requests/redraw.json", "asked": "2026-11-23"}]}
```

| Field | Holds |
| --- | --- |
| `grounds` | Up to six colours a game's pictures are seen on (`#RRGGBB`), offered beside the Companion's own grounds |
| `id` | Lower-case letters, digits, dots, hyphens and underscores; a try's id is never `none` |
| `kind` | `picture` (any picture or DDS texture the Companion draws) or `sound` |
| `inUse` | The file it would replace, or null for something new |
| `also` | Optional, of a try (1.176.0): up to four other files to look at or hear beside it, each a `label` and a `path`. Never shipped: a sound's copy with the high notes moved down, its picture |
| `slot` | Optional (1.125.0): the file it ships as, relative to the repository, never a folder; cards with the same slot are one pick |
| `slices` | Optional (1.284.0): the design slices it blocks, as `["wi-s2"]`; `check` refuses one no list in `config/designs` holds (`docs/design-progress.md`) |
| `tries` | Up to 40: `id`, `label`, `path`, and a `note` (an edge check's figures, a seed) |
| `context`, `from`, `asked` | Why it was made, the request it came from, and when it was offered (today when left out) |
| `offered` | When it was last offered, put in by `picks offer` (1.176.0). An answer older than that was to other tries, and is left out |

### The answers

One JSON line each, appended to `picks/<repository>.jsonl` in the Companion's folder (`companionPicksPath`, `PHOBOS_PICKS`). The
last line for a pick decides, so a pick can be changed until it is settled. A line picking several tries (1.302.0) adds `ranked`,
the tries best first (its first is `pick`), and `use`, `top` or `all`; a line without them picked one.

## Outputs

### What `list` answers with

Each repository's `grounds` and `picks`, waiting ones first; every path made absolute with `there` (the file is on this PC), those in `also` too,
and `inUseThere`; `answer` (`pick`, `ranked`, `use`, `words`, `time`) or null, where `ranked` is `[pick]` for an answer of one and `[]` for
"none" (1.302.0); and `inGame` (1.125.0: the picked try is the file in use, byte for
byte; never for `use: "all"` with several, since the variants ship too). `data.readFrom` says where the repositories came from (`named`, `games list` or `this folder`), and each has `hasFile`.
`settle` says what it settled and with which answer, and a refusal says why in its title. **In `list` a refused
`config/picks.json` is that repository's alone** (1.282.0, as `decisions list` since 1.281.0): its entry has empty `grounds` and
`picks` and a `refusal` saying why, the Markdown names it, and every other repository is listed as ever. The Markdown list puts the owner's words after the pick, in
quotes (1.123.1): a "none" with its reason, or a wish beside a pick, must reach the session applying it.
