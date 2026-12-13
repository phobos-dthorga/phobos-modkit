# workshop-cards: a mod's Workshop page pictures, drawn from its card list

Draws the pictures in a mod's Workshop description (a header scene, feature grids, a facts card) from a card list, with every word
laid on by script and never generated, and writes a record beside each naming its sources by SHA-256. Read by a person or an
agent redrawing a page; D'thorga Companion's Publish page will call it from its Pictures tab.

## Read this first

- **Drawing writes into the list's own folder** (its `folder`, `images` by default), replacing pictures of the same name. To look
  first, give `--out` a folder of your own: nothing in the repository changes.
- **Every path in a card list is the repository's own**, relative to `--root`. A list outside the repository is refused, and so is
  a card whose source is missing; nothing is drawn until every list given is whole.
- **A paint tile's mask works as RimWorld's do**: red takes the first colour, green the second, and the rest of the picture keeps its
  own. A game whose masks work another way needs a mask kind added here.
- **Words inside a picture cannot be searched or translated**, so a page carries each grid's and facts card's words as text too.
  This command draws the pictures only; the page's text is the page's own.
- **Fonts are Windows' Arial, then DejaVu Sans**, then Pillow's own font. A machine without the first two draws the same layout in a
  different face, so its pictures differ from the owner's.
- **Needs Pillow** (the owner's choice by card, 14 Dec 2026, kit-wide): `python -m pip install Pillow`.

## Examples

```text
python -m phobos_modkit workshop-cards draw --root REPO --list workshop/PhobosWeather/cards.json      draw one mod's pictures in place
python -m phobos_modkit workshop-cards draw --root REPO --list LIST --out K:/look/weather             draw them somewhere else to look first
python -m phobos_modkit workshop-cards draw --root REPO --list A/cards.json --list B/cards.json --json  draw two lists, JSON for a program
```

## Reports and options

<!-- generated: options workshop-cards -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `draw` | Draws every card of a list, each with its record. Writes each card's picture and record into the list's folder, or into `--out`. | writes |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository the card list and its sources are in (default: this folder) | `.` |
| `--list VALUE` | all | a card list, relative to the repository (repeatable). Required. |  |
| `--out VALUE` | all | draw into this folder instead of each list's own (to look before accepting) |  |
| `--date VALUE` | all | the date the records give (default: none) |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

### The card list (`cards.json`)

| Field | What it holds |
| --- | --- |
| `folder` | Where the pictures go, beside the list (default `images`) |
| `crest` | The house crest for header cards, a repository path |
| `made` | The opening of every record (a card's own `made` wins) |
| `cards` | The cards, drawn in order; each has a `name` (its file name) and a `layout` |

### The layouts

| Layout | Needs | Also takes | Drawn as |
| --- | --- | --- | --- |
| `header` | `source`, `title` | `line` | 1270 x 430 JPEG: the scene, the crest, "D'thorga", the title and line on a shade at the left |
| `section` | `source`, `headline` | `line` | 1270 x 400 JPEG: the scene with the headline and line at the bottom left |
| `shot` | `source` | `box` (left, top, right, bottom), `headline`, `line` | PNG 1270 wide: a screenshot, cropped, with a band above for the headline |
| `grid` | `headline`, `tiles` | `line`, `columns` (3) | PNG 1270 wide: tiles of a picture, a label and a line, 250 high each |
| `facts` | `headline`, `facts` (`figure`, `label`) | `line`, `columns` (4) | PNG 1270 wide: big brass figures with a label under each |

1270 is twice the width Steam draws a description's picture at (about 635), so pictures stay sharp on dense screens.

### A grid tile

A tile has a `label` and may have a `line`, and one of:

- `icon`: one picture, scaled to fit 128 by 128;
- `paint`: `colours` (two RGB triples), `layers` (each a `picture` and an optional `mask`, laid over the first in order),
  `components` (each a `path`, a `centre` and a `size` as fractions of the picture, and an optional `rotate` in degrees; the picture
  grows to fit a part past its edge) and `references` (files the tile was placed from, recorded but not drawn).

A tile with neither shows its words only.

## Outputs

Each card makes `<name>.png` or `<name>.jpg` and `<name>.record.md` in the list's folder (or `--out`). The record names the layout,
the card list, each source with its SHA-256, and the picture's own SHA-256.

The JSON envelope's `data`: `ok`, and `lists`, each with `list` and `pictures`. A picture has `card`, `layout`, `file`, `width`,
`height`, `bytes`, `sha256` and `sources` (each a `path` and its `sha256`). A refusal gives `ok: false`, `refusal` and `drawn` (the
lists drawn before it, none while every list is checked first).

## Effects

Reads the card lists and their sources in the repository; writes pictures and records only into each list's folder, or `--out`.
Runs nothing else and fetches nothing online.

## Failures and exit codes

| Exit | When | What to do |
| --- | --- | --- |
| 0 | Every card drawn | |
| 2 | The command line was wrong | See `--help` |
| 3 | A list was refused: unreadable, not JSON, outside the repository, a card with no name or a name used twice, an unknown layout, a field a layout needs left out, a source not in the repository or not a picture; or `--out` with more than one list | Mend the list; the refusal names the card and the field |

## Limits

- **It does not know whether a card is still true**: a figure typed into a facts card, or a feature since added, is not checked.
- **Mask kinds**: only the red-and-green two-colour mask. A next game with masks of another kind adds one here, as data in its tiles.
- **Every game**: nothing in it names a game. A next game needs only its own card lists, sources and, for a header, a crest.
