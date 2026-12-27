# workshop-cards: a mod's Workshop page pictures, drawn from its card list, and which no longer match it

`draw` makes the pictures in a mod's Workshop description (a header scene, feature grids, a facts card) from a card list, with every
word laid on by script and never generated, and writes a record beside each naming its sources by SHA-256. `check` reads those
records against the card lists and says, card by card, what has moved since each picture was drawn. `draw --preview` draws into
the kit's own cache to look at, and `accept` then puts those pictures in place. `save` writes a card list sent to it, only when it is
whole and sound, and `pictures` lists the pictures a tile may take (1.250.0). `gaps`, `request` and `fill` (1.253.0) send the
tiles with no picture to a night run and take its picks back. Read by a person or an agent redrawing a page;
D'thorga Companion's Publish page calls them from its Pictures tab.

## Read this first

- **Drawing writes into the list's own folder** (its `folder`, `images` by default), replacing pictures of the same name. To look
  first, give `--out` a folder of your own, or `--preview` for the kit's own preview folder (1.249.0): nothing in the repository
  changes.
- **`accept` puts previewed pictures in place only while each still matches** (1.249.0): its card's words, every source it was drawn
  from and the picture its record names. One that does not stops the whole accept with nothing copied: draw the preview again.
  The preview folder is in the kit's cache (`modkitCachePath`), one per repository and list, and is emptied by each new preview.
- **`save` writes nothing unless the whole list is sound** (1.250.0): every card and field `draw` needs, each card's name fit to be
  a file name, and every source a PNG or JPEG inside the repository. It writes the list as the file holds it (two-space JSON), so a
  list saved unchanged is left alone.
- **Every path in a card list is the repository's own**, relative to `--root`, and one that leads outside it is refused (1.250.0). `draw` refuses a list outside the repository, and a
  card whose source is missing; nothing is drawn until every list given is whole. `check` reports a missing source instead.
- **`check` is a report, never a gate failure**, and exits 0 whatever it finds. "Out of date" means the picture would change if drawn
  again; **a blank tile and versions since drawing are hints**, counted but not called out of date.
- **"Versions since" needs the list's `changelog`**, the mod's changelog in the repository's release format; without it the check
  cannot see time pass. It counts versions dated *after* the drawing day, so one released the same day is not counted.
- **A changed card is seen only in pictures drawn from 1.242.0 on**, whose records keep the SHA-256 of the card's entry. Older
  records are counted as untracked until drawn again.
- **A paint tile's mask works as RimWorld's do**: red takes the first colour, green the second, and the rest of the picture keeps its
  own. A game whose masks work another way needs a mask kind added here.
- **Words inside a picture cannot be searched or translated**, so a page carries each grid's and facts card's words as text too,
  and a section or shot card's `points`.
  This command draws the pictures only; the page's text is the page's own.
- **Fonts are Windows' Arial, then DejaVu Sans**, then Pillow's own font. A machine without the first two draws the same layout in a
  different face, so its pictures differ from the owner's.
- **`request` writes a night request and never starts a run** (1.253.0): the run waits for the owner's go, and its tries reach
  the Picks page through the game's own tools. It reads how its game makes one from **`config/workshop-night.json`** in the
  repository; without that file `gaps` still lists the tiles and `request` refuses. **A tile already named in a request is never
  asked twice, unless the owner declined every try** ("none of these" on the Picks page, 1.262.0): then a later night may ask
  for it again, in words that differ from the declined ones. An entry already in a request file is never changed: entries are
  only added.
- **A tile's subject is typed in plain words** (what is seen: shapes, materials, colours), never made from its label: a subject
  that is the label itself, or under 8 characters, is refused.
- **Drawing needs Pillow** (the owner's choice by card, 14 Dec 2026, kit-wide): `python -m pip install Pillow`. Without it `draw`
  refuses in words, and `check`, `accept` and every other command of the kit still run (1.246.1).

## Examples

```text
python -m phobos_modkit workshop-cards draw --root REPO --list workshop/PhobosWeather/cards.json      draw one mod's pictures in place
python -m phobos_modkit workshop-cards draw --root REPO --list LIST --out K:/look/weather             draw them somewhere else to look first
python -m phobos_modkit workshop-cards draw --root REPO --list LIST --preview                        draw them into the kit's preview folder
python -m phobos_modkit workshop-cards accept --root REPO --list LIST                                put the previewed pictures in place
python -m phobos_modkit workshop-cards accept --root REPO --list LIST --card header                  put only one card's picture in place
python -m phobos_modkit workshop-cards save --root REPO --list LIST --stdin < edited.json               write an edited list, checked first
python -m phobos_modkit workshop-cards pictures --root REPO --list LIST                              the pictures a tile may take
python -m phobos_modkit workshop-cards text --root REPO --list LIST                                  what the text under each picture should say
python -m phobos_modkit workshop-cards write-text --root REPO --list LIST                            write it under the pictures on the page
python -m phobos_modkit workshop-cards gaps --root REPO --list LIST                                  tiles with no picture, and their night runs
python -m phobos_modkit workshop-cards request --root REPO --list LIST --stdin < tiles.json            ask a night run for some of them
python -m phobos_modkit workshop-cards fill --root REPO --list LIST                                  name each arrived pick as its tile's icon
python -m phobos_modkit workshop-cards draw --root REPO --list A/cards.json --list B/cards.json --json  draw two lists, JSON for a program
python -m phobos_modkit workshop-cards check --root REPO                                              every card list in the repository: what is out of date
python -m phobos_modkit workshop-cards check --root REPO --list workshop/PhobosWeather/cards.json --json  one list, for a program
```

## Reports and options

<!-- generated: options workshop-cards -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `draw` | Draws every card of a list, each with its record. Writes each card's picture and record into the list's folder, into `--out`, or with `--preview` into the kit's own preview folder. | writes |
| `check` | Which pictures no longer match their card lists, card by card. | reads only |
| `accept` | Puts a list's previewed pictures in place, each only while it still matches its card. Copies previewed pictures and their records into the list's folder, and writes each one's words as text under it on the page. | writes |
| `save` | Writes a card list read from standard input, only when it is whole and sound. Writes the card list from standard input, only when it is sound. | writes |
| `pictures` | The pictures a list's tiles may take: the mod's own, or its `pictures` folders. | reads only |
| `text` | Each card's words or points, as the text under its picture on the page should read. | reads only |
| `write-text` | Writes each card's words as text under its picture on the page. Writes the text under each picture in the list's page. | writes |
| `gaps` | The grid tiles with no picture, each gap, waiting, tried or arrived from a night run. | reads only |
| `request` | Writes a night request for tiles with no picture, read from standard input; never runs it. Adds entries to a night request file in the game's requests folder, as its config/workshop-night.json says; never starts a run. | writes |
| `fill` | Names each tile's arrived night pick as its icon, in the card list. Names each shipped pick as its tile's icon in the card list. | writes |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | `draw` | the repository the card list and its sources are in (default: this folder) | `.` |
| `--list VALUE` | `draw` | a card list, relative to the repository (repeatable). Required. |  |
| `--out VALUE` | `draw` | draw into this folder instead of each list's own (to look before accepting) |  |
| `--preview` | `draw` | draw into the kit's own preview folder for the list, emptied first, for `accept` to put in place |  |
| `--date VALUE` | `draw` | the date the records give, YYYY-MM-DD (default: today) |  |
| `--root VALUE` | `check` | the repository the card lists are in (default: this folder) | `.` |
| `--list VALUE` | `check` | a card list, relative to the repository (repeatable; default: every cards.json in it) |  |
| `--root VALUE` | all but `draw`, `check` | the repository the card list is in (default: this folder) | `.` |
| `--list VALUE` | `accept`, `pictures`, `text`, `write-text`, `gaps`, `request`, `fill` | the card list, relative to the repository. Required. |  |
| `--card VALUE` | `accept` | accept only this card's picture (repeatable; default: every picture previewed) |  |
| `--list VALUE` | `save` | the card list to write, relative to the repository. Required. |  |
| `--stdin` | `save` | read the card list's JSON from standard input. Required. |  |
| `--card VALUE` | `write-text` | write only this card's text (repeatable; default: every card that has text) |  |
| `--stdin` | `request` | read {"night": N or null, "tiles": [{"card", "label", "subject"}]} from standard input. Required. |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
- Only one of `--out`, `--preview` at a time (`draw`).
<!-- end generated -->

## Inputs

### The card list (`cards.json`)

| Field | What it holds |
| --- | --- |
| `folder` | Where the pictures go, beside the list (default `images`) |
| `crest` | The house crest for header cards, a repository path |
| `made` | The opening of every record (a card's own `made` wins) |
| `changelog` | The mod's changelog, a repository path, for `check`'s versions since drawing (optional) |
| `pictures` | The folders `pictures` offers a tile's picture from (optional; by default the changelog's folder, the mod's own) |
| `page` | The mod's Workshop page, beside the list, whose text under each picture `text` reads and `write-text` writes (default `page.bbcode`) |
| `longestLead` | The most characters a bold lead in that text may take (default 48, the RimWorld setup card's; a welcome kit reads the leads as features) |
| `cards` | The cards, drawn in order; each has a `name` (its file name) and a `layout` |

`check` with no `--list` reads every `cards.json` in the repository, outside hidden folders, `external/` and `node_modules/`.

### The layouts

| Layout | Needs | Also takes | Drawn as |
| --- | --- | --- | --- |
| `header` | `source`, `title` | `line` | 1270 x 430 JPEG: the scene, the crest, "D'thorga", the title and line on a shade at the left |
| `section` | `source`, `headline` | `line`, `points` | 1270 x 400 JPEG: the scene with the headline and line at the bottom left |
| `shot` | `source` | `box` (left, top, right, bottom), `headline`, `line`, `points` | PNG 1270 wide: a screenshot, cropped, with a band above for the headline |
| `grid` | `headline`, `tiles` | `line`, `columns` (3) | PNG 1270 wide: tiles of a picture, a label and a line, 250 high each |
| `facts` | `headline`, `facts` | `line`, `columns` (4) | PNG 1270 wide: big brass figures with a label under each |

1270 is twice the width Steam draws a description's picture at (about 635), so pictures stay sharp on dense screens.

**`points` (1.339.0) are the bullets under a section or shot picture on the page**, so a page can give each feature a painted
picture and a few bullets, all from the list. A point is words alone, or a `label` and a `line` (a bold lead, which a welcome kit
reads as a feature). A card with points needs a `headline`. Points are not drawn: changing them leaves the picture current.

### A grid tile

A tile has a `label` and may have a `line`, and one of:

- `icon`: one picture, scaled to fit 128 by 128;
- `paint`: `colours` (two RGB triples), `layers` (each a `picture` and an optional `mask`, laid over the first in order),
  `components` (each a `path`, a `centre` and a `size` as fractions of the picture, and an optional `rotate` in degrees; the picture
  grows to fit a part past its edge) and `references` (files the tile was placed from, recorded but not drawn).

A tile with neither shows its words only, and `check` names it as a blank tile.

### A fact

A fact has a `label`, and a `figure`, a `count`, or both:

- `figure`: the words drawn, typed by hand ("200", "3 days"). Nothing can check a typed figure on its own.
- `count`: `{"files": GLOB}` counts the repository's files matching the glob; `{"files": GLOB, "pattern": REGEX}` counts the
  pattern's matches in them (read as UTF-8, `^` and `$` at each line). With no `figure`, `draw` draws the count and its record keeps
  it, so `check` sees the count move; with a `figure` too, `check` holds the figure to the count. A glob outside the repository is
  refused.

## Outputs

### draw

Each card makes `<name>.png` or `<name>.jpg` and `<name>.record.md` in the list's folder (or `--out`). The record names the date
drawn, the layout, the card list, the SHA-256 of the card's entry, any counted figures, each source with its SHA-256, and the
picture's own SHA-256.

The JSON envelope's `data`: `ok`, and `lists`, each with `list` and `pictures`. A picture has `card`, `layout`, `file`, `width`,
`height`, `bytes`, `sha256`, `cardSha256`, `counted` ({label: figure}) and `sources` (each a `path` and its `sha256`). A list
drawn with `--preview` has `preview: true`, and its pictures' `file` is in the preview folder. A refusal
gives `ok: false`, `refusal` and `drawn` (the lists drawn before it, none while every list is checked first).

### check

The title gives the pictures out of date and the tiles without a picture; then a table per list of each card's findings.

| Finding | Out of date? | Means |
| --- | --- | --- |
| `never-drawn` | yes | The card has no picture |
| `no-record` | yes | A picture with no record, so nothing says what it was drawn from |
| `edited-after-drawing` | yes | The picture is not the one its record names |
| `source-missing` | yes | A file the card names is not in the repository |
| `source-changed` | yes | A source's SHA-256 is not the recorded one: the picture shows an older version of it |
| `sources-differ` | yes | The card now names other files than it was drawn from |
| `words-changed` | yes | The card's entry is not the one drawn (records from 1.242.0 on) |
| `count-differs` | yes | A counted figure moved, or a typed figure no longer matches its count |
| `no-card` | yes | A picture in the folder that no card names (left from a card removed or renamed) |
| `text-differs` | no, the page | The text under the picture on the page is not the card's words (1.252.0) |
| `text-missing` | no, the page | The page shows the picture with no text of its words under it |
| `not-on-page` | no, the page | The page does not show the picture at all |
| `lead-too-long` | no, the page | A bold lead the text would carry is longer than `longestLead` |
| `empty-tile` | no, a hint | A grid tile with no picture |
| `versions-since` | no, a hint | The mod's versions dated after the drawing day, and the newest |

The JSON envelope's `data`: `ok`, `totals` (`pictures`, `stale`, `emptyTiles`, `typedFigures`, `textToWrite`, `untrackedWords`) and `lists`, each
with `list`, `changelog`, `typedFigures`, `untrackedWords` and `cards`. A card has `card` (null for `no-card`), `layout`, `file`,
`title` (its headline or title, null for `no-card`), `drawn` (the record's date), `stale`, `findings` (each a `kind` and its `detail`)
`preview` (the full path of the picture previewed for it, or null) and `text` (for a grid or facts card on a page: `wanted`, the
lines its words make, `onPage`, the lines the page has under the picture or null, and `state`; else null).

### text and write-text

**The page carries each grid's and facts card's words again as text under its picture**, since words drawn into a picture cannot
be searched, translated or read aloud. The card list is the one place they are written; these make the page's text from it.

```text
[h3]<headline>[/h3]
[list]
[*][b]<label>:[/b] <line>.          a grid tile (a line with no full stop at its end gains one)
[*][b]<figure>[/b] <label>.         a facts figure (a counted one shows the count as it is now)
[/list]
```

A card's text is the first `[h3]` to `[/list]` after the line that shows its picture, before the next picture or `[h2]`. Lines
between the picture and the `[h3]` (a caption) are the author's, and are kept. **Leave a blank line before a section you write by
hand**: past a blank line only an `[h3]` of the card's own headline is its text (1.340.1), so yours is never written over. A section or shot card with `points` has text
too: its headline, then `[*]<words>.` or `[*][b]<label>:[/b] <line>.` for each point. A header card, and a section or shot card
with no points, has none: the words under those are prose. `text` gives each card's `state`: `same`, `differs`, `missing` (the picture with nothing after it),
`no-picture` (the page does not show it) or `no-page`. Its JSON `data`: `ok`, `list`, `page` and `cards` ({name: `wanted`,
`onPage`, `state`, `longLeads`}). `write-text` replaces text that differs, puts missing text straight after its picture and any
caption, leaves a picture the page does not show for its author to place (`notShown`), and keeps the page's line endings. Its
`data`: `ok`, `list`, `page`, `written`, `unchanged`, `notShown` and `changed`. A bold lead longer than `longestLead` is refused,
and nothing is written.

### save

The title says `Saved` or `Unchanged`. The JSON envelope's `data`: `ok`, `list`, `cards` (how many) and `changed`. A refusal gives
`ok: false` and `refusal`; nothing is written.

### pictures

The title gives how many pictures a tile may take. The JSON envelope's `data`: `ok`, `list`, `folders` (those read), `pictures`
(each a `path` in the repository and its `bytes`, in path order) and `cut` (true when the list stopped at 5,000).

### gaps, request and fill (1.253.0)

Each grid tile with no `icon` or `paint` is in one of five states: **gap** (no request names it), **waiting** (a request names it
and no try is made), **tried** (tries are made: the owner picks on the Picks page), **declined** (1.262.0: the owner answered
"none of these" on the Picks page, the tile's `declinedWords` saying why; `request` may ask for it again in new words) and
**arrived** (the pick is at the place the request ships it to, so `fill` can name it as the tile's icon). When several nights
name one tile, the latest night's entry is the one read, by the night number in its file name. A request names its tile by
`art_plan.tile` (`list`, `card`, `label`), or in words as `art_plan.for`, `LIST, the tile "Label"`, as night requests written by hand do; it ships to
`art_plan.ships_as`, else the first `.png` its `how_it_ships` names, else the settings' `shipsAs`.

`gaps`: the JSON envelope's `data` has `list`, `settings` (the settings file, or null), `nextNight` and `nextFile` (where a request
goes by default), `counts` by state, and `tiles`, each with `card`, `index`, `label`, `line`, `state`, `request` and `entry` (the
file and entry naming it), `subject`, `shipsAs`, `tries` (how many), `tryFiles` (1.256.0: the first 12 try files, as paths in the repository, in name
order), `pick` (1.256.0: the Picks page's id for the tries, once `config/picks.json` offers them; else null) and `references`
(the style references a request would take, or took).

`request` reads `{"night": N or null, "tiles": [{"card", "label", "subject"}]}` from standard input. With no night it takes the
next one no request file is named for; a night whose run has made tries is refused, naming the next. Each entry is the settings'
`entry` (its seeds with `{night}` filled), `name`, `prompt` around the subject, `subject`, `references` (other tiles' icons in the
same card, then in the list, then `fallbackReferences`, up to `references`), and `art_plan` with `for`, `tile`, `ships_as`,
`how_it_ships` and `why`. Data: `night`, `file`, `added` (entry names) and `kept` (entries already there). Nothing is written
unless every tile is sound.

`fill` names each arrived pick as its tile's `icon` through `save`, so the whole list is read first; then `check` shows those cards
as drawn from other files until they are drawn again. Data: `filled`, each `card`, `label` and `icon`, and `changed`.

**The settings** (`config/workshop-night.json`, the game's own): `requests` (the folder), `file` (`night-{night}-...json`), `name`
(`{night}`, `{slug}`), `tries` (a glob with `{name}`, empty for none), `shipsAs` (`{folder}` is the card list's folder, `{slug}` the
tile's label as a file name), `size`, `references`, `fallbackReferences`, `entry`, `prompt` (with `{subject}` or `{Subject}`) and
`why`.

### accept

The title gives how many pictures were put in place; then the list, a line per picture. The JSON envelope's `data`: `ok`, `list` and
`accepted`, each with `card`, `file` (in the repository) and `sha256`, and `text`: **the text of each grid and facts card put in
place is written under its picture on the page too** (1.252.0), as `write-text` would, so a picture and its words change together
(null when the list has no page). A refusal gives `ok: false` and `refusal`, naming every picture that no longer matches and why,
or a bold lead too long for the page.

## Effects

`draw` reads the card lists and their sources in the repository, and writes pictures and records only into each list's folder,
`--out`, or the preview folder, which it empties of pictures and records first. `save` reads the list from standard input and
writes only that list's file. `pictures` only reads the folders it names. `text` only reads the list and its page;
`write-text` writes only the page, and only when its text changes; `accept` also writes the page that way. `accept` reads the preview and copies its pictures
and records into the list's folder, replacing those of the same name. `check` only reads: the card lists, their sources, the
pictures, their records, the previews and the changelogs named. `gaps` only reads the list, the settings, the request files and
the tries folder. `request` writes only the one request file it names; `fill` writes only the card list. None runs anything else
or fetches anything online.

## Failures and exit codes

| Exit | When | What to do |
| --- | --- | --- |
| 0 | `draw`: every card drawn. `check`: always, whatever it finds | |
| 2 | The command line was wrong | See `--help` |
| 3 | `accept`: nothing previewed, a card the list does not have, or a preview that no longer matches | Draw the preview again |
| 3 | `draw` without Pillow | Install Pillow |
| 3 | `save`: a list that is not JSON or not sound; `pictures`: a folder outside the repository | Mend the list; the refusal names what is wrong |
| 3 | `write-text` or `accept`: a bold lead longer than `longestLead`; `write-text` or `text`: a page outside the repository; `write-text`: no page, or a card with no text named | Shorten the lead in the list, or name the right page |
| 3 | `request`: no settings file, a tile that is not a gap (already asked for, or with a picture), a subject too short or the tile's own label, no reference to be had, an entry name the file already has, or a night that has run | The refusal names the tile; for a night that has run, it names the next |
| 3 | A list was refused: unreadable, not JSON, outside the repository, a card with no name or a name used twice, an unknown layout, a field a layout needs left out, a fact with no figure or count, a count that can't be read; for `draw` also a source not in the repository or not a picture, or `--out` or `--preview` with more than one list | Mend the list; the refusal names the card and the field |

## Limits

- **A typed figure is not checked**, and a feature added to a mod is not seen until a card names it: "versions since" is the hint
  that one may be missing.
- **A source is followed by its file**: a change to the game's own art, or to a picture outside the repository, is not seen.
- **Mask kinds**: only the red-and-green two-colour mask. A next game with masks of another kind adds one here, as data in its tiles.
- **Every game**: nothing in it names a game. A next game needs only its own card lists, sources, a changelog in the release format
  and, for a header, a crest; to send tiles to a night run, its own `config/workshop-night.json` and a night runner that reads the
  entries it writes (engine, prompt, references, seeds) and ships a pick to `art_plan.ships_as`.
- **A tile's tries are counted, not shown**: the Picks page shows them.
