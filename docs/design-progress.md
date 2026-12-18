# design-progress: how far along each design project is

A design record splits its work into **slices with stable IDs**. This command reads them from **a list tools can read**, one file
per project, and says for each slice how far along it is (designed, answered, built, seen in play) and what it waits on. D'thorga
Companion's Designs page will read its JSON. Asked for by phobos-rimworld's owner (18 Dec 2026), designed in that repository's
`docs/development/design-progress.md` (DP1-DP11), and built from its slice `dp-s1` (the owner's go of 18 Dec 2026: "Go ahead with
dp-s1").

## Read this first

- **Only two things are typed by hand**: whether a slice is `firm` or a `sketch`, and where it was built (`built`: a mod and a
  version). Everything else is worked out.
- **"Answered" and "seen in play" are not worked out yet.** They come from the cards that name a slice and from the owner's
  test-list verdicts, in later slices (`dp-s2`, `dp-s4`). Until then `list` leaves those columns empty and its JSON gives `null`,
  with the reason under `notYet`. **An empty step is never "untested"** (the shared rule, 7 Dec 2026).
- **An ID is never reused or removed.** A slice that goes stays in the list as `dropped` (with `why`) or `merged` (with `into`).
  `check` refuses a list that loses an ID the last commit held.
- **A sketch can never be marked built, name a version or have a go.** Firm it first, in the commit that plans it.
- **Change the list in the same commit as the work**, and take a claim on its file first (`claims take
  "config/designs/wi.json" --by SESSION`). One file per project keeps sessions apart.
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
     "waits": ["the hall pictures, pick wi-halls"], "rows": ["IN10-IN17"]},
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
| `records` | The design records it spans, as paths in the repository |
| `since` | Optional. For each mod, the first version whose changelog the gate will hold to the list (`dp-s2`), so older prose is never read |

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
| `built` | Where it was built: a list of `{"mod": ..., "version": "1.2.3"}`. Only on a slice without pieces |
| `pieces` | Optional, one level only. A piece has `id` (the slice's ID, a dot and a number: `wi-s2.3`), `name`, `rows`, `built`, and a `state` of `firm`, `dropped` or `merged` |

## The steps, and what a slice waits on

| Step | How it is known now |
| --- | --- |
| Designed | The slice is `firm` |
| Answered | Not worked out yet: from the cards whose `slices` name it (`dp-s2`) |
| Built | A slice without pieces names its versions; a slice with pieces has every firm piece's versions. Dropped and merged pieces are left out |
| Seen in play | Not worked out yet: every test row it names has a passed verdict (`dp-s4`, the owner's card `dp-seen`) |

A firm slice not yet built **waits on** "a go" while its `go` is `"waits"`, on each slice in `after` not yet built, and on its
`waits`. A sketch shows its `waits` only. The steps need not come in order: a slice may be built with a card still open.

## What `check` refuses

`check` is the reading the gate will run (the gate step itself comes with `dp-s2`). It reads what is staged when the commit guard
asks (`PHOBOS_TREE=staged`), the working tree otherwise, and exits 1 with the reason for:

- a list that is not JSON, has another `schemaVersion`, or a field of the wrong kind (a version not `1.2.3`, a date not
  `YYYY-MM-DD`, a state not listed);
- a file not named after its project, two projects with one ID, or an ID used twice anywhere in the repository's lists;
- a slice ID that is not its project's, a piece ID that is not its slice's, or a piece with pieces;
- a sketch marked built, naming a version or holding a go; a slice with pieces that also names versions of its own;
- an `after` or `into` naming a slice no list holds, or a slice after or merged into itself;
- **an ID the last commit's lists held that is gone now**, a deleted list included. With no last commit it says so and reads on.

## Examples

```text
python -m phobos_modkit design-progress list --root ../phobos-rimworld
python -m phobos_modkit design-progress list --root ../phobos-rimworld --root ../phobos-companion --json
python -m phobos_modkit design-progress check --root ../phobos-rimworld
python -m phobos_modkit design-progress brief --root ../phobos-rimworld
```

`list` and `brief` keep a repository whose lists are refused to its own line, with the reason, and show every other, as
`decisions list` does. `brief` prints nothing when no slice has a go still to build and none waits only on a go.

## A next game

Nothing to add here: its repository writes its own `config/designs/` files.

## Reports and options

<!-- generated: options design-progress -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | Every project's slices: designed and built, what each waits on, sketches and dropped ones apart. | reads only |
| `check` | The gate's reading: exit 1, with the reason, for a list that is wrong or lost an ID HEAD had. | reads only |
| `brief` | A few lines for a session's start: slices with a go still to build, and slices waiting for a go; nothing when none. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | `list`, `brief` | a repository (repeatable; default: the current folder) |  |
| `--root VALUE` | `check` | the repository. Required. |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
