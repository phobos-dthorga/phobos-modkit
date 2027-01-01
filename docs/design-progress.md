# design-progress: how far along each design project is

A design record splits its work into **slices with stable IDs**. This command reads them from **a list tools can read**, one file
per project, and says for each slice how far along it is (designed, answered, built, seen in play) and what it waits on. D'thorga
Companion's Designs page will read its JSON. Asked for by phobos-rimworld's owner (18 Dec 2026), designed in that repository's
`docs/development/design-progress.md` (DP1-DP11), and built from its slice `dp-s1` (the owner's go of 18 Dec 2026: "Go ahead with
dp-s1").

## Read this first

- **Only two things are typed by hand**: whether a slice is `firm` or a `sketch`, and where it was built (`built`: a mod and a
  version). Everything else is worked out.
- **The gate holds the lists to the changelogs** (1.284.0, slice `dp-s2`): name the slice in the changelog of the version that
  builds it, as `slice wi-s2.3` (or `toward slice wi-s2` for work that leaves it unfinished), **in a mod's version opening
  paragraph, never in an item**, and mark it built in the same commit. [The gate step](#the-gate-step-held-to-the-changelogs).
- **"Answered" comes from the cards** (1.284.0): a firm slice is answered once no card in `config/decisions.json` names it or a
  piece of it in its `slices`. **"Seen in play" comes from the owner's test-list verdicts** (1.286.0, slice `dp-s4`, the owner's
  card `dp-seen`; rows accepted without them are counted beside it as `accepted`, 1.334.0): **name the test rows in the slice's `tests`**, and it is seen in play once every one has a passed verdict, with a
  count until then. A slice that names no rows stays empty, and its JSON gives `null` with the reason under `notYet`. **An empty
  step is never "untested"** (the shared rule, 7 Dec 2026). [Seen in play](#seen-in-play).
- **An ID is never reused or removed.** A slice that goes stays in the list as `dropped` (with `why`) or `merged` (with `into`).
  `check` refuses a list that loses an ID the last commit held.
- **A sketch can never be marked built, name a version or have a go.** Firm it first, in the commit that plans it.
- **Change the list in the same commit as the work**, and take a claim on its file first (`claims take
  "config/designs/wi.json" --by SESSION`). One file per project keeps sessions apart.
- **`handoff ID` gives one slice's prompt for a session** (1.288.0, phobos-rimworld's slice ho-s1): paste it into a session, or let
  D'thorga Companion copy it. **With no go it is a planning handoff**: the session plans and writes cards, never builds. [The
  handoff](#the-handoff).
- **A slice says what it changes in `touches`** (1.289.0, phobos-rimworld's slice ho-s2): paths, `"record: PATH"` for a shared
  system, or `{"repository": ..., "path": ...}`, **written by hand when the slice is planned**. The mods it raises follow from the
  products' folders. [What a slice touches](#what-a-slice-touches).
- **`plan` sorts the ready slices into waves that can run side by side**, across every repository on the games list with lists,
  and names each clash: one after the other, the same mod (soft), the same files (hard), held now on the claims board. [The
  plan](#the-plan).
- **The git cross-check holds `touches` to what git shows** (1.291.0, phobos-rimworld's slice ho-s3): for each built slice, the
  files the commits that named it changed. A file its `touches` missed is reported, never refused; a planned slice is shown what a
  built one changed that it overlaps; a slice with no `touches` says so. `plan` and `handoff` carry it. [The git
  cross-check](#the-git-cross-check).
- **A handoff can be queued for a session to take** (1.295.0, phobos-rimworld's piece ho-s4.1): `queue-add ID` saves it in D'thorga
  Companion's `handoffs` folder, `queue-brief --session-start` lists those not taken as a session starts, and `queue-take ID --by
  NAME` marks one taken. **Take one only when the owner says so.** [The handoff queue](#the-handoff-queue).
- **Game-free**: nothing here names a game. A next game needs only its own list files.

## The list

`config/designs/<project>.json` in a repository; the file is named after its project's ID.

```json
{
  "schemaVersion": 1,
  "project": {
    "id": "wi",
    "title": "World industry",
    "records": ["docs/development/world-industry.md", "docs/development/world-industry-slice-2.md"],
    "since": {"PhobosFramework": "0.786.0"}
  },
  "slices": [
    {"id": "wi-s1", "name": "Watch only", "state": "firm",
     "go": {"date": "2026-12-17", "words": "Go ahead with slice 1"},
     "rows": ["IN1-IN9"],
     "pieces": [
       {"id": "wi-s1.1", "name": "The halls' ledger", "built": [{"mod": "PhobosFramework", "version": "0.760.0"}]},
       {"id": "wi-s1.2", "name": "The towns' ledger", "built": [{"mod": "PhobosFramework", "version": "0.762.0"}]}
     ]},
    {"id": "wi-s2", "name": "Halls build", "state": "firm", "go": "waits", "after": ["wi-s1"],
     "waits": ["the hall pictures, pick wi-halls"], "rows": ["IN10-IN17"], "tests": ["1520", "1521"]},
    {"id": "wi-s5", "name": "Trade between halls", "state": "sketch"},
    {"id": "wi-s6", "name": "Rail", "state": "dropped", "why": "the owner chose roads only"},
    {"id": "wi-s7", "name": "Mines", "state": "merged", "into": "wi-s2"}
  ]
}
```

### The project

| Field | What it is |
| --- | --- |
| `id` | Its fixed ID: lower-case letters and digits, with hyphens between (`wi`, `sub`, `sub-yd`). Unique across the repository, and the file's name |
| `title` | Its name, for people |
| `records` | The design records it spans, as paths in the repository. Here, as in every list, a thing named twice is read once (1.360.1) |
| `since` | Optional. For each mod (any name its product goes by), the first version whose changelog the gate reads for this project, so older prose is never read. A mod it does not name is read in full. **A version a list marks built that is older than its `since` is taken on the list's word** (1.287.0): it must still be in the changelog, and `check` notes how many such marks each list has. This is how a record written before its list is converted (DP11): set `since` to the next version not yet written, and mark the old builds from what their changelogs say |

### A slice

| Field | What it is |
| --- | --- |
| `id` | The project's ID, then `-s` and a number: `wi-s2`. A project with parts puts the part's prefix in between: `sub-yd-s2`. Numbered in the order planned, never the order built |
| `name` | What it builds, in a few words |
| `state` | `firm` (the default: a plan the owner has seen), `sketch` (an idea that may still change shape), `dropped` or `merged` |
| `why` | For `dropped`: the reason. Required |
| `into` | For `merged`: the slice it went into. Required, and must be a slice some list holds |
| `go` | `"waits"` (the default) until the owner gives it; then `{"date": "YYYY-MM-DD", "words": "the owner's words"}`, recorded in the commit that starts the work |
| `after` | Slices it comes after: it waits while any is not built. Each must be a slice some list holds |
| `waits` | Anything else it waits on, in free words ("the hull drawing, card sh-outside-drawing"); shown as written |
| `rows` | The record rows it builds (`IN10-IN17`), so a page can open the record there |
| `tests` | Optional (1.286.0). The test-list rows that show it working, by their `#` (`"1520"`), for "seen in play". A row in another repository's test list is `{"repository": "phobos-companion", "row": "12"}` (1.310.0). [Seen in play](#seen-in-play) |
| `touches` | Optional (1.289.0). What it changes: paths in its repository, `"record: PATH"`, or `{"repository": ..., "path": ...}`. [What a slice touches](#what-a-slice-touches) |
| `built` | Where it was built: a list of `{"mod": ..., "version": "1.2.3"}`, `mod` being any name its product goes by (`config/products.json`). Add `"repository": "phobos-modkit"` for a version of another repository (1.284.0). **Work that changed no product's files** (design lists, records) names its commit instead, `{"commit": "2698a1a8e"}` (1.292.0, [built by its commit](#a-slice-built-by-its-commit)). Only on a slice without pieces |
| `pieces` | Optional, one level only. A piece has `id` (the slice's ID, a dot and a number: `wi-s2.3`; from 0 where a record counts from 0, 1.287.0), `name`, `rows`, `tests`, `touches`, `built`, and a `state` of `firm`, `dropped` or `merged`. It may also have its own `go`, `after` and `waits` (read since 1.389.0; the slice's `go` covers a piece that names none) |

## The steps, and what a slice waits on

| Step | How it is known now |
| --- | --- |
| Designed | The slice is `firm` |
| Answered | No card in `config/decisions.json` names the slice or a piece of it in its `slices` (1.284.0). Empty for a sketch, and `null` with a reason when the cards cannot be read |
| Built | A slice without pieces names its versions; a slice with pieces has every firm piece's versions. Dropped and merged pieces are left out |
| Seen in play | Every test row in its `tests` and its firm pieces' `tests` has a passed verdict (1.286.0, `dp-s4`, the owner's card `dp-seen`); `false` while any has not; `null` for a slice that is not firm, names no rows, or none of whose rows' test lists can be read. [Seen in play](#seen-in-play) |

A firm slice not yet built **waits on** "a go" while its `go` is `"waits"`, on each slice in `after` not yet built, and on its
`waits`. **It is judged on what is left to build** (1.389.0): when every piece not yet built waits, the slice waits on them, each with its
reason; while one piece can be built, it does not, and the others say what they wait on. A firm slice or a sketch also waits on each card naming it ("card wi-halls", or "card wi-halls (answered, to act on)") and
each pick naming it ("pick wi-hall-art", or "(picked, to apply)"), built or not. The steps need not come in order: a slice may be
built with a card still open.

**For a page, `list --json` gives each wait as an object too** (1.285.0, phobos-rimworld's slice dp-s3, DP10), in `waitsFor`
beside the words in `waitsOn`, in the same order:

| Field | What it holds |
| --- | --- |
| `kind` | `go`, `slice` (another slice in `after`), `card`, `pick`, `words` (a list's own `waits` text), or `piece` (one of its own, 1.389.0) |
| `id` | The slice, card, pick or piece it names; `null` for a go and for words |
| `done` | `true` for a card already answered or a pick already picked, which waits on a session to act on it |
| `owner` | `true` when it waits on the owner: a go, a card not answered, a pick not picked |
| `words` | The same words as in `waitsOn` |

**`needsYou`** is `true` for a firm slice not yet built with at least one wait on the owner: D'thorga Companion's Home gives each a
"Needs you" row. **`lastChanged`**, on each project, is the date of the last commit that changed its list file (`YYYY-MM-DD`, or
`null` outside git or before the list is committed), so a page can put the most recently worked on first.

## Seen in play

Added in 1.286.0 (phobos-rimworld's slice `dp-s4`, the owner's card `dp-seen`: "When every test row it names has a passed
verdict; counts shown otherwise").

- **A slice names its test rows in `tests`**, by the row's `#` in the repository's test list (the one `config/test-evidence.json`
  names). A piece may name rows too; the slice counts its own and its firm pieces' rows, each once. Dropped and merged pieces are
  left out. `rows` stays for the record's rows: the two are different lists.
- **Only a verdict passes a row, never a sighting.** A row's standing is its own last cell in the test list (as `test-pass` reads
  it), and the owner's latest verdict in D'thorga Companion's file for the repository stands over it until `test-pass apply` writes
  it in. A row "seen working by the game, awaiting the owner's word" has not passed, nor has one the test list **accepted**, by proof or
  as seen often (the shared rule, `rules/every-session.md`). **The rows and verdicts are read by the
  test-pass code** (`testpass.parse_rows`, `testpass.read_verdicts`, `test-pass`'s own verdicts path), never a second copy (DP9).
- **`list --json` gives the count** in each slice's `seen`: `{"named": 3, "passed": 2, "partial": 1, "failed": 0, "accepted": 0, "missing": [], "unread": []}`,
  `missing` being the named rows their test list does not hold and `unread` those that could not be looked up (1.310.0); `null` when `seenInPlay` is `null`. The Markdown report shows "yes"
  once every row passed, and "2 of 3 passed" until then.
- **`check` notes, never refuses, a named row the test list does not hold**, since it can never pass. A test list that cannot be
  read is no refusal either: `list` says why under `notYet`.
- **A row may be in another repository's test list** (1.310.0, phobos-rimworld's slice `dp-s6`, the owner's card
  `sp-seen-on-screen`), for a slice built elsewhere: `{"repository": "phobos-companion", "row": "12"}`. The repository is found as a
  built entry's is (a submodule, then the games list), and its rows and verdicts are read as its own Tests page keeps them: the
  Companion's file named after it, never a verdicts path set for this one. Row 12 there and row 12 here are two rows. **A
  repository not on this PC, or with no test list, is noted by `check`, never refused**: its rows are `unread`, the slice shows its
  count until they can be looked up, and where none of a slice's rows can be, `seenInPlay` is `null` with the reason.

## Cards and picks name their slices

A card in `config/decisions.json` and a pick in `config/picks.json` may carry `"slices": ["wi-s2", "wi-s3.1"]`, the slices or
pieces it blocks (1.284.0, DP6). `decisions list` and `picks list` carry it through, in their JSON and as `[blocks slice ...]`.
**Their gate steps refuse a slice ID no list in `config/designs` holds**, a repository with no lists included. A card asked from a
listed project's record that names no slice is only noted by `design-progress check`: some cards are about the whole project.

## The gate step, held to the changelogs

**A repository with a `config/designs` folder gets a "design progress" step in its gate** (1.284.0, slice `dp-s2`, DP7), added by
the kit as "decisions file" is, and run again at the commit on what is staged. It runs `check`, which reads the changelogs of the
repository's products (`config/products.json`) and holds each list to them:

| Refused | Put it right by |
| --- | --- |
| A version a list marks built whose changelog does not name the slice or piece | Writing `slice ID` in that version, or correcting the version |
| A version a list marks built that the changelog does not have | Writing the version, or correcting the list |
| A slice a changelog of this repository names that its list does not show as built at that version | Adding the version to its `built`, or writing `toward slice ID` |
| A slice ID of a listed project that no list holds | Correcting the ID, or adding the slice |
| A slice named in a mod's item | Moving it to the version's opening paragraph: a mod's items are players' news |
| A `mod` in `built` or `since` that no product goes by | Using the product's name or ID |

- **Where a slice is named**: in a mod's changelog (product kind `mod`) only the version's opening paragraph counts, the words
  before its first section or item. In any other product's changelog the whole version is read, as a tool's changelog has no
  opening paragraphs.
- **Naming a slice that has pieces** passes at a version where one of its pieces is marked built.
- **A slice ID of another repository's project** (one no list here holds by its project's ID) is never read.
- **`since`** keeps older prose out: a changelog is read for a project from the version its `since` names for that product, and a
  built mark older than it is not held to its changelog's words (1.287.0), only to the version being there.

### A slice built in another repository

The owner's card `dp-other-repository` ("Name the repository", 18 Dec 2026): a built entry names it,
`{"repository": "phobos-modkit", "mod": "Phobos ModKit", "version": "1.284.0"}`, and `since` may name that repository's product
too. The step finds the repository **as a submodule of this one first**, as it is pinned (`.gitmodules`), **then on the owner's
games list**, and reads its products and changelog there. **A repository on neither is noted, never refused**, so CI without the
games list still passes. Its changelog is read only for the projects that name it, **as it is committed** (1.372.0): a session's unfinished entry in
the checkout beside this one stops nothing. A slice it names that the list here does not mark built yet is noted, never refused.

### A slice built by its commit

Added in 1.292.0 (phobos-rimworld's slice `ho-s5`; the owner's card `ho-s5-built-where`, 20 Dec 2026: "Let a slice be built by its
commit"). Some slices change only the design lists or records, as writing `touches` on other slices does, and no product owns those
files: a version raised for them would tell players something changed when nothing did. **Such a slice names its commit**:

```json
{"id": "ho-s5", "name": "...", "state": "firm", "built": [{"commit": "2698a1a8e"}]}
```

- **Seven to forty hexadecimal digits**, kept in lower case, with `repository` for a commit of another repository and no other
  field. A commit cannot name itself, so the mark goes in a commit after it.
- **`check` holds it to git**: refused when the repository's history does not hold the commit, when it changed no files (a merge),
  or when it changed a file a product owns (by the products' folders and `paths`, as `touches` are read): that work names that
  product's version instead. A repository not on this PC is noted, as for a version.
- **No changelog names it**, so nothing is held to a changelog's words. **The cross-check reads the commit itself** for what it
  changed, less the slice's own list, a submodule's pin and the version files.
- `list --json` gives the entry as written (`{"commit": ...}`), beside the `{"mod", "version"}` ones: **a reader of `built` must not
  assume every entry names a mod**.

## What `check` refuses

`check` is the gate's step ([above](#the-gate-step-held-to-the-changelogs) for the changelogs). It reads what is staged when the commit guard
asks (`PHOBOS_TREE=staged`), the working tree otherwise, and exits 1 with the reason for:

- a list that is not JSON, has another `schemaVersion`, or a field of the wrong kind (a version not `1.2.3`, a date not
  `YYYY-MM-DD`, a state not listed);
- a file not named after its project, two projects with one ID, or an ID used twice anywhere in the repository's lists;
- a slice ID that is not its project's, a piece ID that is not its slice's, or a piece with pieces;
- a sketch marked built, naming a version or holding a go; a slice with pieces that also names versions of its own;
- an `after` or `into` naming a slice no list holds, or a slice after or merged into itself;
- **an ID the last commit's lists held that is gone now**, a deleted list included. With no last commit it says so and reads on;
- a built entry's `repository` that is not a folder's name, or a `commit` that is not seven to forty hexadecimal digits, or a
  commit entry with a field besides `repository`;
- **every disagreement with the changelogs** in the table above, each listed under "Where".

## What a slice touches

Added in 1.289.0 (phobos-rimworld's slice `ho-s2`, row HO3 of its `docs/development/design-handoffs.md`; the owner's go of 19 Dec
2026: "Go ahead with ho-s2 as a new session"). An optional `touches` on a slice or a piece: the folders and files its work changes.
**It is written by hand when the slice is planned** (the owner's card `ho-touches`: "Written by hand, checked against git"), so it
is a plan, never a promise.

```json
{"id": "ll-s2", "name": "The tag trailer", "touches": [
  "src/PhobosFramework.Vehicles/Hold/",
  "mods/PhobosVehicles/Defs/",
  "record: docs/development/machine-systems.md",
  {"repository": "phobos-companion", "path": "src/lib/designs/"}]}
```

| Entry | What it means |
| --- | --- |
| `"src/Mod/Hold/"` | A folder (or a file) in the list's own repository. A folder ends in `/`; one without still covers what is inside it |
| `"record: PATH"` | A shared system, named by its record, for work on a model many slices share. Two slices naming the same record clash as files do; a record never clashes with a path |
| `{"repository": ..., "path": ...}` | A path, or `"record: PATH"`, in another repository, by its folder's name |

- **Read by the list reader, never a second copy**: `list --json` carries each slice's and piece's `touches` as objects
  (`repository`, `path`, `record`). A slice's touches are its own and its firm pieces', each once.
- **Refused by `check`**: a path that leaves the repository (`..`, a drive, a leading `/`), a pattern (`*`, `?`, `[`), an empty
  one, a repository that is not a folder's name, and an object with any field but `repository` and `path`.
- **The mods it raises follow from its paths**, by the products' folders (`config/products.json`): a product owns a path inside its
  changelog's folder or matching its `paths` (as `products.owns` reads it), and a folder holding a product's files touches that
  product too. **A path no product owns, in a repository with one product, is that product's** (a tool's repository is one
  product); in a repository with several, it raises none.
- **Two touches overlap** when they are in one repository and one is the other or inside it, case ignored.

## The plan

Added in 1.289.0 (slice `ho-s2`, row HO4). `design-progress plan` reads **every repository on the owner's games list that has
design lists** (the owner's card `ho-across-repositories`: "every repository on the PC"), or the `--root`s given; with no games
list it plans the current folder, and says so. Deterministic, with no AI, through the same reader as `list` and the claims board's
own reading (`claims.meanings`, `claims.file_of`).

| Part | What it is |
| --- | --- |
| Ready | Firm slices not built, with a go, every slice in `after` built, and every other wait cleared: as `handoff` reads "build", so a ready slice hands off without a warning. An answered card or a picked pick counts as cleared (to act on first); an open card, an open pick or a list's own `waits` words hold it back, and so does every piece left to build having a wait of its own (1.389.0). `waitingPieces` names those of a ready slice that wait |
| Waves | The ready slices, then those waiting only on slices placed in an earlier wave. A greedy sort in the order the lists plan them: each slice goes in the first wave after the slices it comes after where no slice changes the same files (HO4: the best sort is not needed for a handful) |
| Held back | Slices with a go and a wait open, with those waits; a slice after one held back waits with it, and slices after one another in a ring are held back, never looped |
| Waiting for the owner's go | Firm slices with no go, by repository |

**The four clashes**, each shown under the slice it holds back (the later one in the lists' order):

| Clash | Kind | How it is found | Its words |
| --- | --- | --- | --- |
| `after` | hard | The slice comes after one not built yet | "Build ll-s1 first" |
| `files` | hard: a later wave | Their `touches` overlap, or name the same record | "Both change `src/.../Hold/` (with ll-s1)" |
| `mod` | soft: the same wave | Their paths raise one product | Said once per mod, not on each row (1.295.0): "D'thorga Vehicles, raised by 3 slices: wave 1: ll-s1, ll-s2; wave 2: ll-s3" |
| `held` | shown only | A claim on the board covers the slice's list file, a path or record it touches, or a mod it raises at a version newer than its changelog's | "Held by Six picks applied, 24 min: ..." |

- **A same-mod clash never splits a wave**: the shared rule lets a batch share a version, so the sessions agree one version. A claim
  is shown, never moving a slice, since it is let go once committed.
- **The same-mod clash is said once per mod** (1.295.0): nearly every slice of a game raises its framework (on phobos-rimworld, 20
  Dec 2026, 19 slices raised D'thorga Framework), so on every row it buried the hard clashes. A section after the waves names each
  mod two or more slices raise, with those slices by wave; **each slice's row keeps its `after`, `files` and `held` clashes**.
- **A slice with no `touches` is never read as safe**: its row says "touches not named: file and mod clashes unknown", and the
  Limits say how many there are.
- `--json` gives `ready`, `waves` (each a list of slices with `repository`, `project`, `touches`, `raises`, `after`, `wave` and
  their `clashes`, which leave out `mod` from 1.295.0), `clashes` (every kind, `mod` included), `sameMod` (1.295.0: each mod two
  or more slices in the waves raise, once, as `mod`, `repository` when it is another repository's, and `slices`, each with
  `repository`, `id` and `wave`), `heldBack`, `waitingForGo` and `limit`, for D'thorga Companion's Run together view (slice
  `ho-s4`).
- Whether two slices' designs agree is not a list's to say: that is Ask a session's (HO6).

## The git cross-check

Added in 1.291.0 (phobos-rimworld's slice `ho-s3`, row HO5 of its `docs/development/design-handoffs.md`; the owner's go of 19 Dec
2026: "Can ho-s3 be run in unison with ho-s5? Propose it as a new session if it can then, please"). `touches` is a plan written by
hand (the owner's card `ho-touches`: "Written by hand, checked against git"); this is the check against git. Deterministic, with no
AI, and it only reads.

**How a built slice's commits are found.** A slice is named in its changelog where it was built (the gate step holds that). For
each changelog a slice's `built` marks name, its own and its pieces', every line naming the slice or a piece (`slice ab-s1`,
`slice ab-s1.2`, `toward slice ab-s1`, a name wrapped onto the next line too) gives its commit: the one that last wrote that line,
as git blame says (`changes.line_commits`, the reading `changes`' own entries come from, so it looks past the commits a
repository's `.git-blame-ignore-revs` lists). A mod's opening paragraph and a tool's entry are read alike.

**What it changed** is every file those commits changed (`changes.commit_paths`, renames followed), less what any build changes:

| Left out | Why |
| --- | --- |
| The changelog itself | Every build writes it |
| The slice's own design list | The built mark goes there |
| A submodule's pin | Its own repository's changelog names the work there |
| `config/maintained-constants.json` and its version targets | A version raise writes them. A repository with no such catalogue has them reported like any other file |

| What it says | When |
| --- | --- |
| **Missed** | A built slice changed a file its `touches` neither name nor hold (a path the same as it or a folder over it, or a record that is that file). Reported, never refused: the list was a plan |
| **Overlaps** | A firm slice not built has `touches` that name or hold a file a built slice changed: shown with the built slice and those files, so the guess can be corrected, or that work read first |
| **No `touches`** | A built slice with none lists what it changed, with nothing to hold it against; a planned one says that whether it overlaps anything cannot be known, **never read as safe** |
| **Notes** | A changelog not on this PC; a mod no product is known by; a slice built before its list (its project's `since`), whose changelog does not name it; a naming line not committed yet; a changelog that names it nowhere |

- **`plan`** gives sections for each of these after the waves, a wave's clash column says "Touches what built ab-s1 changed", and
  `--json` gives `crossCheck` (`built`, `planned`, `limits`) and each slice in a wave its `builtOverlaps`.
- **`handoff`** gives a built slice's missed files in place of a prompt, and a planned slice's overlaps under part 4, "What to read
  first"; `--json` gives `crossCheck` (`built`, `planned`, `limits`) for that slice.
- **Kept in the kit's cache** (`installs/answers-<repository>-<tag>.sqlite`, the store `changes list` keeps its answers in): a
  changelog's lines by the newest commit that touched it and its size and time on disk, a commit's paths by its hash. On
  phobos-rimworld (33 slices with built marks, 19 Dec 2026) the cross-check took 12.7 s with nothing kept and 0.3 s after.
- **Its limits**, which the report states: a commit that only reworded a naming line stands in for the one that wrote it, unless
  `.git-blame-ignore-revs` lists it; work committed apart from the commit that names the slice is not seen.

## The handoff

Added in 1.288.0 (phobos-rimworld's slice `ho-s1`, rows HO1 and HO2 of its `docs/development/design-handoffs.md`; the owner's go
of 19 Dec 2026: "Go ahead with ho-s1 as a new session"). `design-progress handoff ID` writes one slice's prompt, **deterministic and
with no AI**: everything in it is read from the lists, the cards and picks, and the repository's own files. A piece's ID hands off
its slice. `--root` may be given more than once; the first repository whose lists hold the ID is used.

**It reads through the same reader as `list`** (`progress`, with the same cards, picks and test rows), never a second copy, so a
wait the Designs page shows is the wait the prompt shows.

### Its six parts, in order (HO1)

| Part | What it holds | Read from |
| --- | --- | --- |
| 1. What to build | The slice's ID and name, its project, its records with the slice's rows, its pieces and which are built | The list |
| 2. Where it stands | The go (date and words, or "not given"); each slice in `after`, built with its versions or not built; every other wait, cleared or not | `waitsFor` |
| 3. The cards for it | Answered cards to act on first, with the owner's answer; open cards by id and question; picks picked and open | `config/decisions.json`, `config/picks.json` and their answers |
| 4. What to read first | The records at their rows; the shared rules' `every-session.md`, and its "Before" rows for `designs.md`, `changelogs.md` and `words.md`; every rules file the root `AGENTS.md` links, marked where a record is in its folder | The root `AGENTS.md`; `rules/every-session.md` in the repository or a submodule |
| 5. What to claim | The list file (and the records, for a plan); the next version of each mod the project has raised before or names in `since`, after its newest changelog version | The list, `config/products.json`, the changelogs |
| 6. What finishing means | Mark it built and name `slice ID` in the version's opening paragraph; the gate (as the root `AGENTS.md` names it: "gate is `...`") chained before the commit; tell the owner of every setting changed; release the claims | The root `AGENTS.md` |

`--json` gives the same parts as fields under `data`: `mode`, `stops`, `slice`, `project`, `standing`, `cards`, `readFirst`,
`claims` and `finishing`, for D'thorga Companion's Hand off button (slice `ho-s4`), and from 1.291.0 `crossCheck` ([the git
cross-check](#the-git-cross-check)).

**With `touches`** (1.289.0, slice `ho-s2`): part 1 lists them; part 4 lists only the rules files whose folders they fall in (and
the one where the record is), a record it touches, and another repository's `AGENTS.md` where it touches that repository; part 5
claims the paths it touches (`claims.files`, and `claims.otherFiles` for another repository's) and the next version of each mod
they raise. **A slice with no `touches`** still gets every rules file the root `AGENTS.md` links and the mods the project has
raised before, and the prompt says why (`readFirst.limit`, `claims.limit`); `readFirst.touches` is then `null`.

### A slice that is not ready (HO2)

The owner's answer to card `ho-blocked` (19 Dec 2026, as the agent leaned): never refused outright.

| `mode` | When | The prompt |
| --- | --- | --- |
| `build` | A go, and every wait cleared (answered cards and picked picks count as cleared, to act on first) | "Hand off" |
| `warn` | A go, and some wait open: a slice in `after` not built, a card not answered, a pick not picked, a list's own `waits` | "Hand off, with waits not cleared", opening with them in bold (`stops`) and telling the session to stop at that point |
| `plan` | No go, or a sketch | "Hand off to plan": plan and write cards, never build; claim the list and the records, no versions |
| `built` | Already built | Says so; nothing to hand off |

A dropped or merged slice, and an ID no list holds, are refused (exit 1, with the reason under `refusal`).

### A slice built wholly in another repository (HO10)

Added in 1.312.0 (phobos-rimworld's slice `ho-s7`, row HO10 of its `docs/development/design-handoffs.md`). **Where every entry of a
slice's `touches` names the same other repository, the handoff is for a session there**, not in the repository its list is in.

| Part | What changes |
| --- | --- |
| The opening | "for a session in" that repository, in **its own checkout**, never a submodule of it here; where the list, record and cards are |
| 4. What to read first | That repository's `AGENTS.md`, its shared rules and the rules files its touches fall in; the record is named with the list's repository |
| 5. What to claim | The list file by the list's repository, the paths by the other one, and the next version of the product they raise there (one that no product owns is the product whose changelog is the root `CHANGELOG.md`) |
| 6. What finishing means | That repository's changelog, gate and release rule; then **a second, small commit in the list's repository**, which marks the slice built, moves the pin where it is a submodule, and runs that repository's own gate |

- **Have the second commit ready first**: once the list's repository reads a changelog that names the slice, its gate refuses every
  commit until the list says built.
- **What stays with the list's repository**: a slice with paths in two repositories, even two others; a slice with no `touches`;
  and **a planning handoff**, since its record and cards are there.
- **A piece asked for by its ID is handed off alone** when its own `touches` all lie in one other repository and the slice's do
  not. `slice.handed` says which of the two the handoff is for.
- **Its release rule** is the sentence of its `AGENTS.md` that begins "Tag each version" or "Tag each release", with the
  `release.md` or `releases.md` the same point names, and the shared rule beside it. With no such sentence, the handoff says so.
- **Where that repository is read from**: its checkout on the games list, which has the newest versions; else a submodule, at its
  pin. **One on neither is said, never refused**: the handoff stays with the list's repository and names that one's gate only.

`--json` gives `repository` (where the session is), `listRepository` (where the list is) and `builtIn`: `null`, or `repository`,
`onThisPc`, `gate`, `changelogs`, `release` (`words`, `document`) and `pin`.

## The handoff queue

Added in 1.295.0 (phobos-rimworld's slice `ho-s4`, piece `ho-s4.1`, row HO7 of its `docs/development/design-handoffs.md`; the
owner's answer to card `ho-delivery`, 19 Dec 2026, "Copy and a queue", and their go of 20 Dec 2026). A handoff can be **saved** as
well as copied, so it waits for a session even while no session or editor is open. D'thorga Companion's Hand off button saves one
(piece `ho-s4.2`); the session-start hook lists those not taken yet; a session that takes one marks it taken, so the page shows who
has it. Deterministic, with no AI.

- **The prompt is the handoff's**: `queue-add` runs `handoff ID` through the same reader and saves its Markdown, so a queued prompt
  is the prompt `handoff` prints. **The Companion calls `queue-add` rather than writing a file itself.**
- **Nothing is ever deleted.** Taking rewrites the file with who took it and when; the owner can look back at every handoff.
- **One untaken handoff per slice**: adding a slice already queued and not taken is refused, naming the one queued. A handoff
  that is already built is refused too; a dropped or merged slice and an ID no list holds, as for `handoff`.
- **Modes**: `build` (the handoff's "build", and its "warn", whose waits not cleared are kept under `stops`) or `plan`.
- **Several slices can be one handoff** (1.393.0): `queue-add ID ID ...`, for up to six slices with a go and nothing open, in one repository. The first is
  `slice` and the others `slices`; any of their IDs finds it. Each slice's own handoff follows whole.
- **The editors show the queue too** (1.306.0, slice ho-s6): D'thorga Editor Link asks the language server for it, with Copy, Start
  in Claude Code, Open the record at its rows and Mark taken ([editors](editors.md#handoffs-13060)).

### A handoff in somebody's own words

Added in 1.382.0 (slice `cc-s5`; phobos-companion's `docs/starting-and-speaking.md`). It needs no design list: `queue-write` takes a name, a project's
folder and words from standard input. D'thorga Companion's Sessions page writes them, and opens any waiting handoff in Visual Studio Code.

- **It is format 2**: `slice` and `project` are empty, `root` is the project's whole path, and its id ends in `-own`. An older kit lists it as unread.
- **Opened is not taken.** `queue-opened` notes when an editor last opened one, as `opened`. It leaves the list once a session takes it.
- **`queue-not-needed`** marks one nobody needs: `notNeeded`, and taken by "nobody", which is how an older kit reads it. Nothing is deleted.
- **`queue-page`** gives the page what waits, each with its folder (`null` where it is not on this PC), its words with the first line that takes it
  (`give`), and two lines that say how to print the rest, for a link with no room (`giveShort`).
- **`queue-beside`** says which of them cannot run side by side: `plan`'s own clashes, read from either end, and no second rule.
- **Which window one opens in** is a setting, `handoffOpensIn`: `project` (its own, first brought to the front), `front`, or `both`.

### The folder and a handoff's file

`handoffs/` in D'thorga Companion's own folder (`%LOCALAPPDATA%\<the Companion's id>\handoffs` on Windows, as `screen-notes`
is); `PHOBOS_HANDOFFS` names another folder, for tests only. It is not a setting: the Companion and the kit must agree on it.

**One file per handoff**, `<id>.json`, the id being the local time it was queued and the slice: `20261220-101500-ho-s4`, with
`-2` and so on after the time when two land in one second (`20261220-101500-2-ho-s4`).

```json
{
  "format": 1,
  "id": "20261220-101500-ho-s4",
  "repository": "phobos-rimworld",
  "listRepository": "phobos-rimworld",
  "project": "ho",
  "slice": "ho-s4",
  "name": "Companion: Hand off, Run together and Ask a session about these on the Designs page",
  "mode": "build",
  "stops": [],
  "prompt": "# Hand off: ho-s4 ...the Markdown prompt...",
  "queued": "2026-12-19T23:15:00+00:00",
  "queuedBy": "D'thorga Companion",
  "taken": null
}
```

| Field | What it is |
| --- | --- |
| `format` | `1`, or `2` in somebody's own words. A reader refuses another |
| `id` | The file's name without `.json`: `YYYYMMDD-HHMMSS`, an optional `-N`, then the slice's ID |
| `repository` | The folder name of the repository the session works in, as the games list and claims board name it: [another than the list's](#a-slice-built-wholly-in-another-repository-ho10) for a slice built wholly there |
| `listRepository` | The repository whose list and record hold the slice (1.312.0). A file saved before then has none, and is read as its `repository` |
| `project`, `slice`, `name` | The project's ID, the slice's ID (a piece's ID queues its slice, as `handoff` does) and its name |
| `slices` | Only for several slices in one: the IDs after the first (1.393.0) |
| `prepared` | `true` where [next-work prepare](next-work.md#prepared-by-itself) made it with nobody's press. A person's press for the same slices replaces one that nobody opened |
| `mode` | `build` or `plan` |
| `stops` | The waits not cleared, for a build handed off with a warning; empty otherwise |
| `prompt` | The handoff as Markdown, home folder shown as `~`, as `handoff ID` prints it |
| `queued` | When it was queued, UTC, ISO 8601 to the second |
| `queuedBy` | Who queued it: `--by`, else `D'thorga Companion` |
| `queuedSession` | Only where it was queued inside an agent session: that session, as `{program, id, pid, pc, seen}` (1.388.0). `taken.session` is the same for the one that took it |
| `taken` | `null` until taken; then `{"by": "the session's name", "time": "UTC ISO 8601"}` |

A file is written whole to `<id>.json.partial` and then moved over, so a reader never sees half of one. A file that is not JSON,
has another `format` or lacks a field is skipped by `queue-list` and named under `unread`.

### The four reports

| Report | What it does | `--json` gives, under `data` |
| --- | --- | --- |
| `queue-add ID [ID ...] --root REPO [--name WORDS] [--by NAME] [--with-words]` | Runs the handoff for each ID and saves them as one. With `--with-words`, the words on standard input come first in it, whole, under "From the person, first:" (1.391.0). Exit 1, with `refusal`, when refused; an untaken one already queued is named in `existing` | `handoff`: the record as saved |
| `queue-list [--all] [--root REPO ...]` | The handoffs not taken yet, newest first (`--all`: taken ones too); with `--root`, only those repositories' | `handoffs`, `open` (how many are not taken), `folder`, `unread` |
| `queue-take ID --by NAME [--force]` | Marks one taken. ID is a handoff's id, or a slice's ID for its newest untaken handoff. Exit 1 when already taken, unless `--force` | `handoff`: the record as it now reads |
| `queue-brief --root DIR [--session-start]` | The handoffs not taken for a session's start; nothing when none. `--session-start` reads the folder as `screen-notes brief --session-start` does: inside a repository on the games list, that repository's; in the games list's root, every one; anywhere else, none | `repository`, `open`, `handoffs` |

**Taking one** is how a session says it has it: the owner says "take handoff ho-s4", and the session runs
`design-progress queue-take ho-s4 --by "<its own name>"`, prints the prompt with `queue-list --json` or the file, and follows it,
claims included. Taking claims nothing by itself: part 5 of the prompt says what to claim.

The start-up hook, beside the screen notes' one in the owner's own `~/.claude/settings.json`, run from the kit's own checkout
(`KIT` is its folder):

```json
{"type": "command", "command": "python \"KIT/python\" design-progress queue-brief --session-start"}
```

## Examples

```text
python -m phobos_modkit design-progress handoff ho-s2 --root ../phobos-rimworld
python -m phobos_modkit design-progress handoff wi-s3 --root ../phobos-rimworld --json
python -m phobos_modkit design-progress plan
python -m phobos_modkit design-progress plan --root ../phobos-rimworld --json
python -m phobos_modkit design-progress list --root ../phobos-rimworld
python -m phobos_modkit design-progress list --root ../phobos-rimworld --root ../phobos-companion --json
python -m phobos_modkit design-progress check --root ../phobos-rimworld
python -m phobos_modkit design-progress brief --root ../phobos-rimworld
```

`list` and `brief` keep a repository whose lists are refused to its own line, with the reason, and show every other, as
`decisions list` does. `brief` prints nothing when no slice has a go still to build and none waits only on a go.

## A next game

Its repository writes its own `config/designs/` files. **For a full handoff it also needs** (1.288.0): a root `AGENTS.md` whose
bullets link each folder's rules file (`[`src/AGENTS.md`](src/AGENTS.md)`) and which names its gate as "gate is `...`", and the kit
pinned as a submodule so `rules/every-session.md` is found. Without them the handoff still works, and says it found none.

## Reports and options

<!-- generated: options design-progress -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | Every project's slices: designed and built, what each waits on, sketches and dropped ones apart. | reads only |
| `check` | The gate's step: exit 1, with the reason, for a list that is wrong, lost an ID HEAD had, or disagrees with the changelogs. | reads only |
| `brief` | A few lines for a session's start: slices with a go still to build, and slices waiting for a go; nothing when none. | reads only |
| `handoff` | One slice's ready prompt for a session: what to build, where it stands, its cards, what to read first, what to claim and what finishing means; a planning handoff with no go. | reads only |
| `plan` | The slices ready to build, the waves they can be built in side by side, and where two would clash: one after the other, the same mod, the same files, or held now on the claims board. | reads only |
| `queue-add` | Saves one handoff in the queue in D'thorga Companion's folder, for a session to take: one slice's, or several slices' together; refused for a built slice, or one queued already and not taken. Writes one handoff's file in D'thorga Companion's handoffs folder. | writes |
| `queue-list` | The queued handoffs not taken yet, newest first. | reads only |
| `queue-take` | Marks a queued handoff taken, saying by whom, and prints its prompt. Rewrites one handoff's file, saying who took it and when; nothing is deleted. | writes |
| `queue-brief` | The queued handoffs not taken yet, for a session's start; nothing when none. | reads only |
| `queue-write` | Saves a handoff in somebody's own words, from standard input, for any project: no design list is needed. Writes one handoff's file in D'thorga Companion's handoffs folder. | writes |
| `queue-opened` | Notes that an editor opened a handoff's words in a session's box; nobody has taken it yet. Rewrites one handoff's file, saying when an editor opened it. | writes |
| `queue-not-needed` | Marks a handoff nobody took as needed no more; nothing is deleted. Rewrites one handoff's file, saying nobody needs it; nothing is deleted. | only on the owner's own press |
| `queue-page` | The handoffs that wait, each with its project's folder and the words a session is given, and the projects one can be written for. | reads only |
| `queue-beside` | Which waiting handoffs cannot run beside which, by plan's own reckoning. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | `list`, `brief` | a repository (repeatable; default: the current folder) |  |
| `--root VALUE` | `check` | the repository. Required. |  |
| `ID` | `handoff` | the slice's ID (a piece's ID hands off its slice) |  |
| `--root VALUE` | `handoff`, `queue-add` | a repository to look in (repeatable; default: the current folder) |  |
| `--root VALUE` | `plan` | a repository (repeatable; default: every repository on the games list that has design lists, else the current folder) |  |
| `ID ...` | `queue-add` | the slice's ID (a piece's ID queues its slice); several are built by one session, in this order |  |
| `--name VALUE` | `queue-add` | what the handoff is called (default: its first slice's name) |  |
| `--by VALUE` | `queue-add` | who queued it (default: D'thorga Companion) |  |
| `--with-words` | `queue-add` | put the words on standard input first in it, whole, under "From the person, first:" |  |
| `--all` | `queue-list` | the taken ones too |  |
| `--root VALUE` | `queue-list` | only this repository's handoffs (repeatable; default: every one) |  |
| `ID` | `queue-take` | the handoff's id, or a slice's ID for its newest handoff not taken |  |
| `--by VALUE` | `queue-take` | the session taking it, by its name. Required. |  |
| `--force` | `queue-take` | take it even when another has it already |  |
| `--root VALUE` | `queue-brief` | the repository (default: the current folder) | `.` |
| `--session-start` | `queue-brief` | for the start-up hook in the owner's own settings: `--root` is wherever the session opened, read by the games list as screen-notes brief reads it |  |
| `--root FOLDER` | `queue-write` | the project's folder, where the session is to work. Required. |  |
| `--name VALUE` | `queue-write` | what the work is, in a few words. Required. |  |
| `--by VALUE` | `queue-write` | who wrote it (default: D'thorga Companion) |  |
| `ID` | `queue-opened`, `queue-not-needed` | the handoff's id |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
