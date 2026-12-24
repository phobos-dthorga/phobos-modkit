# Patterns: surfaces that repeat, drawn from a description

Draws a floor, deck plate or matting from a few lines that say what it is and its spacing. The tile meets itself at every edge
because it is drawn that way, so nothing is trimmed or blended afterwards. For a repository's art scripts, and the agents who write
descriptions. Pictures with an outline of their own (an item, a machine) are not for this.

## Read this first

- **A spacing that does not divide the tile is refused**, with the nearest ones that do: that is what keeps it seamless. A tread's
  bars lean left and right by turns, so its pitch must fit an even number of times.
- **Everything is in finished pixels**, fractions allowed: the drawing is made four times larger and averaged down.
- **The same description draws the same picture**; `seed` picks another (which boards are darker, where the joints fall).
- **A large tile hides its own repeating.** Boards on a tile of eight cells look laid by hand; on one cell they make a grid.
- **Its colours and grain can come from a picture** ([Colours and grain from a picture](#colours-and-grain-from-a-picture)), so a
  drawn floor keeps a painted one's look. Say in the shipped picture's record which picture that was, and how that one was made.
- **It knows no game.** Pixels a cell, how large a picture the game wants, where it ships and its record are the repository's.
- **Drawing needs Pillow**: `python -m pip install Pillow`. Without it every report here refuses in words.

## Examples

```text
python -m phobos_modkit patterns check --file floors.json                    which descriptions can be drawn, and why not
python -m phobos_modkit patterns draw --file floors.json --out look          each as NAME.png and NAME-laid.png, three by three
python -m phobos_modkit patterns draw --file floors.json --out look --name Mat     only one of them
python -m phobos_modkit patterns seams Floor.png --tile 64x64                does a picture meet itself, whoever made it
```

## Reports and options

<!-- generated: options patterns -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `check` | Each description in a file: whether it can be drawn, and why not. | reads only |
| `draw` | Draws each description as NAME.png, and NAME-laid.png with copies side by side to look at. Writes only into the folder named with `--out`. | writes |
| `seams` | Whether a picture meets itself at its edges, whoever made it. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--file VALUE` | `check`, `draw` | the JSON file whose entries hold the patterns. Required. |  |
| `--name VALUE` | `check`, `draw` | only the pattern of this name |  |
| `--pictures DIR` | `check`, `draw` | the folder the pictures named under from are in; the file's own by default |  |
| `--out VALUE` | `draw` | the folder to write the pictures in, made if it is missing. Required. |  |
| `PICTURE ...` | `seams` | the pictures to look at |  |
| `--tile WxH` | `seams` | look only at the first tile of this size, in a picture that holds many |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- [Common options](common-options.md) explains `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

A JSON list of entries, or an object with one under `entries`. Each has a `name` (the picture's file name) and a `pattern`, its own
or under `art_plan`, so an art request file can hold its pattern. Entries with neither are passed over.

```json
[{"name": "Mat", "pattern": {
  "kind": "stripes", "tile": [64, 64], "pitch": 4, "raised": 2.5, "edge": 0.5,
  "colours": {"raised": "#555555", "groove": "#2c2c2c", "light": "#666666", "shade": "#404040"}}}]
```

Every kind has `kind`, `tile` (across and down, 2,048 at most), `colours` ("#RRGGBB", or three numbers) and `seed` (0).
`stripes` and `planks` also take `grain`.

| Kind | What it draws | Its measures | Its colours |
| --- | --- | --- | --- |
| `stripes` | Raised ribs with grooves between | `pitch` (rib to rib), `raised` (a rib's width; half the pitch), `edge` (0), `runs` (`down`) | `raised`, `groove`; with an edge, `light` and `shade` |
| `planks` | Boards end to end in rows | `width`, `length`, `seam` (1), `edge` (0), `streaks` of grain on each board (0), `vary` in percent of lightness from board to board (0), `stagger` of the joints (`random`, `half`, `third`, `none`), `runs` (`across`) | `plank`, `seam`; with an edge, `light`; with streaks, `streak` |
| `tread` | Steel plates with raised bars leaning by turns | `pitch` (bar to bar), `bar` (long, wide), `plate` (across, down; the whole tile), `seam` (1), `edge` (0), `rivet` radius (0), `vary` (0), `stagger` of the plates (`none`, `half`) | `plate`, `bar`, `shade`, `seam`; with an edge or rivets, `light` |

### Colours and grain from a picture

```json
"from": {"picture": "hull-floors/hull-floors-2.png", "box": [890, 205, 1490, 815], "runs": "across"},
"grain": 1, "colours": {"plank": 60, "seam": 1}
```

- `picture` is looked for beside the file, or in `--pictures`. `box` (left, top, right, bottom) keeps to one surface of it: leave out
  its frame and its background. `runs` says which way its boards or ribs run (`across`, or `down`).
- **A colour given as a number is the picture's own tone so far up from its darkest**, 0 to 100. Its seams are near 0, its boards in
  the middle, its lit edges near 100.
- **`grain` lays a patch of one of its boards or ribs on each drawn one**, chosen by the seed, some turned over; 1 is as strong as in
  the picture, 0 none. The boards are found by the dark lines between them.

## Outputs

- `check` and `draw` list each pattern with its step at the edges: how far the tone moves from the last line of pixels to the
  first, beside the largest step inside. JSON: `data.patterns` (`name`, `kind`, `tile`, `seams`, `refusal`) and `data.written`.
- `seams` says for each picture whether that step is no larger than those inside. JSON: `data.pictures` (`picture`, `seams`, `meets`).

## Effects

`check` and `seams` only read. `draw` writes PNG files into the folder named with `--out`, over any of the same name, and nowhere else.

## Failures and exit codes

| Code | When | What to do |
| --- | --- | --- |
| 0 | Every pattern can be drawn; every picture meets itself | |
| 1 | A pattern was refused (the others are still drawn), or a picture does not meet itself | The report names the measure and what would fit |
| 2 | The command line was wrong | See `--help` |
| 3 | The file cannot be read or holds no pattern, a name is not usable as a file's, a picture cannot be read, or Pillow is missing | The refusal says which |

## Limits

- It says a tile repeats without a seam, never that it looks right: that is judged by eye, in the game.
- `seams` compares the edge with what is inside, so a line drawn round every tile, which shows as a grid, passes: lay it and look.
- Tiles and grating are not drawn yet, and every picture is opaque. A next game needs only descriptions, and its own way to ship them.
