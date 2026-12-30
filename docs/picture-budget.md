# Picture budget: what would a plan's pictures hold in graphics memory?

Reckons a design's pictures before any of them is drawn or paid for: what each holds packed and unpacked, the total, and the canvas each
should have. For whoever plans a large machine, vehicle or building, and the agents who write its record.

## Read this first

- **A piece is one picture file**, not one thing in the game: forty tanks drawn from one file cost that file once. Parts that share a
  sheet are one piece, the sheet.
- **A picture that does not stay packed takes four times the memory or more.** The report names each one, and the canvas that puts it right.
- **It is arithmetic, not a measurement.** The figures come from the game's rule; no graphics card was asked.
- **A paint mask is a piece of its own**, with `"alpha": false` where it is encoded without one.
- **MiB here is 1,048,576 bytes.**

## Examples

```text
python -m phobos_modkit picture-budget --file furnace.json --game rimworld       by RimWorld's own rule
python -m phobos_modkit picture-budget --file furnace.json --rule my-game.json   by a rule file of your own
```

## Reports and options

<!-- generated: options picture-budget -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

Effect: reads only.

| Option | What it does | Default |
| --- | --- | --- |
| `--file VALUE` | the plan: a JSON list of pieces, or an object with one under pieces. Required. |  |
| `--game NAME` | the game whose own rule says how a picture is held, as rimworld |  |
| `--rule VALUE` | a rule file of your own, for a game the kit has none for |  |

- It also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--game`, `--json` and `--no-redact`, which many commands share.
- Only one of `--game`, `--rule` at a time.
<!-- end generated -->

## Inputs

### The plan

A JSON list of pieces, or an object with one under `pieces`:

```json
[
  {"name": "Furnace", "width": 3840, "height": 3072, "cells": [15, 12], "facings": 2},
  {"name": "Its paint mask", "width": 3840, "height": 3072, "alpha": false, "facings": 2},
  {"name": "Shell section", "width": 1024, "height": 512, "cells": [4, 2]}
]
```

| Field | What it says | When left out |
| --- | --- | --- |
| `width`, `height` | The picture's pixels | Refused |
| `name` | What the report calls it | "piece 1" and so on |
| `alpha` | Whether it has see-through parts | `true` |
| `facings` | How many facings have a file of their own | 1 |
| `copies` | How many such files ship besides, as one for each look | 1 |
| `cells` | The cells it is drawn over, across and up; fractions allowed | No pixels a cell are shown |

A field not listed here is refused, so a misspelt one is never lost.

### The rule

`games/<game>/picture-budget.json` in the kit, or the file named with `--rule`:

| Field | What it says | RimWorld's |
| --- | --- | --- |
| `packed` | The format, and the bytes of one block of four by four pixels, for `alpha` and `opaque` | BC7 and 16; BC1 and 8 |
| `plainPixelBytes` | One pixel's bytes when the picture is not packed | 4 |
| `staysPacked` | When the game keeps it packed: every zoom level whose `side` is `fromPixels` or more must be a multiple of `multipleOf`; levels from the first that is not are dropped, and with fewer than `leastLevels` left the picture is held unpacked. Left out, every picture stays packed | `height`, 4, 4 and 4 |
| `canvasStep` | The pixels a canvas's sides go up in | 256 |

`side` is `height`, `width` or `both`. RimWorld's `staysPacked` is the rule of Waylith, a replacement engine, and of the shortening
[rimworld-textures](rimworld-textures.md#shortened-mip-chains) does for it. Where each figure was read is under `sources` in the file.

## Outputs

- **As planned**: each piece's format, files, MiB packed and unpacked for all its files together, zoom levels kept, and pixels a cell.
- **Would not stay packed**: those the game would hold unpacked, and what the plan then holds.
- **The canvas each should have**: each side taken up to the next step, for the pieces not already there, with what they then hold.
- **For the design's record**: one line stating the budget, to paste as it is.

With `--json`, `data.pieces` holds each piece with `packed`, `unpacked` and `held` in bytes (`held` is `unpacked` when it would not stay
packed), `levels`, `levelsKept`, `staysPacked`, `pixelsACell` and its `canvas` with the same fields. `data` has the totals, those on the
canvases under `canvas`, and `recordLine`.

## Failures and exit codes

| Code | Means |
| --- | --- |
| 0 | Reckoned, whether or not every piece stays packed |
| 2 | Refused, saying which field of the plan or the rule is wrong, or that the game has no rule |

## Limits

- It does not know the largest picture a game or a graphics card takes, nor what else is loaded.
- Pixels a cell on a canvas are for the drawing filling it. With a clear border instead they stay as planned, and the picture is drawn
  over more cells.
- A next game needs one small file: its formats, its rule for staying packed, and its step.
