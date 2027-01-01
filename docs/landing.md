# land: finished work checked, committed and pushed

`land` takes one session's finished files from a shared checkout to `main` in one command: it keeps them, waits for the PC's one heavy run,
joins them with what `main` holds by then, runs the repository's gate, commits, pushes, and brings the checkout forward. The turn itself is
[`claims run`](claims-line.md)'s.

## Read this first

- **Run it in the background, once your changes and their changelog entry are done**: `land start --by SESSION -F MESSAGE.txt --lands
  "PRODUCT VERSION" -- YOUR FILES`. Do not commit first.
- **It pushes.** It never uses `--no-verify`, never force-pushes, and nothing is pushed when the gate fails.
- **Your files are kept as they are at that moment**, so the checkout is free for your next piece of work at once.
- **A file two sessions changed is refused at the start**, naming the other. Then give your part yourself (below). It never guesses.
- **It says at once where it would [clash](clashes.md)** with another session's unfinished work, and goes on all the same.
- **It says which files you changed and did not name** (1.388.0), and again when it stops. `resume` takes only named files: `drop`, then `start` with all.
- **When it stops, it says where and why.** Mend it in the checkout, then `land resume --by SESSION`.
- **Exit codes**: 0 on main; 1 stopped; 3 refused before anything began; 75 the turn never came.

## Examples

```text
python -m phobos_modkit land look --by "gs-s6 build" -- src mods/PhobosVehicles      what would go, and what would be refused
python -m phobos_modkit land start --by "gs-s6 build" -F msg.txt --lands "D'thorga Framework 0.1014.0" -- src/PhobosFramework config/designs/gs.json
python -m phobos_modkit land start --by "gs-s6 build" -F msg.txt --rows 3800-3805 -- mods/PhobosVehicles docs/development/in-game-test-pass.md
python -m phobos_modkit land start --by "kit work" -F msg.txt --lands "phobos-modkit 1.370.0" --tag v1.370.0 -- python docs CHANGELOG.md
python -m phobos_modkit land resume --by "gs-s6 build"
python -m phobos_modkit land forward --root D:/repos/my-mods
```

## When a file holds two sessions' work

| Your way round | For |
| --- | --- |
| `--rows 3800-3805,3810` | A list numbered by plain whole numbers, as a test list is: only these rows are yours. Words outside them must be unchanged. A changelog beside it is taken as if `--rows` were not there (1.394.2) |
| `--own PATH=FILE` | Anything else: `FILE` is a copy you made with only your changes in it |
| `--whole PATH` | All of it is to go, and the other session agrees |

A file you name of which nothing would land is refused, with the reason; one in a folder you name is said ("LEFT OUT"), and the landing goes on.

Who works on a file comes from the claims and from the notes a hook makes at each edit ([claims](claims.md#whose-each-changed-file-is)).

## What happens, in order

1. **Kept**: each named file, with the commit it was made from. A submodule of which somebody in the line brings a newer version is said here.
2. **The quick checks**, before any wait (1.384.0): the files joined with `main` in a small clean copy, and the steps the gate marks
   [`quick`](gate.md). A fault, or a clash with `main`, stops it in seconds. With `--after`, a fault is only said: it may be what you wait for.
3. **The turn.** `--after`, `--let-pass` and `--lands` are `claims run`'s.
4. **Where from**: the checkout itself when nobody else has unfinished work there, else a lasting clean copy (a git worktree in
   `cleanCopiesPath`, made with git's file watcher off). It says which, and why. A version `main` already holds stops it.
5. **Joined** with the newest `main`, by the repository's own rules (below). One place changed by both stops it, naming the line.
6. **Written again**: the `prepare` commands, for tables made from the whole repository.
7. **The gate.** Its whole output is kept, and its headings are shown when it fails.
8. **Committed and pushed.** When `main` moved meanwhile, back to 5, twice at most.
9. **Tagged**, with `--tag`.
10. **The shared checkout comes forward**, and the one its worktrees belong to. Everybody's unfinished files keep every line they have, joined
   with what `main` changed in them; what stood there before is kept a week. A file that holds main's change already stays as it is (1.377.3).
   Where both changed one place otherwise, **nothing** in the checkout is touched, and it says so. The landing still counts as done; `land forward` tries again.

Every step is written down in the landing's own folder (`landings` in `cleanCopiesPath`), so `resume` goes on after a crash or a power cut
from the last one, and never commits twice. A finished landing's record goes after a week.

## config/landing.json: what a repository says of itself

A next game or repository needs only this file.

| Key | What it is |
| --- | --- |
| `gate` | `{"run": [...], "cwd": "."}`: the one check. `{python}` is this Python, `{root}` the checkout it runs in |
| `quick` | The same shape: the gate's quick steps, run before the wait (1.384.0). Leave out steps that check what `prepare` writes |
| `items` | Files that are lists of numbered things, joined thing by thing: `path`, `start` (a pattern whose group 1 is the number), and `until` (a thing goes on to the next line this matches), `order` (`up` or `down`: where new ones go), `comma` (lines of a JSON object) |
| `versions` | Lines that state a version: `path`, `line` (group 1 is the version). Where both sides changed it, the higher stands |
| `both` | Files where two sessions each add a line at the same spot, such as a newest-first list of notes: `path` and `line` (every added line must match it). All are kept, the lander's first |
| `lists` | One line that holds a JSON list: `path` and `line` (group 1 is the list). What each side added or took out is done to one list |
| `adds` | Lines that end in a number both sides may raise, such as a word budget: `path` and `line` (group 1 is the number). Two raises add up (1.384.0) |
| `prepare` | Commands that write generated parts again. With any, text between `<!-- generated: ... -->` marks is taken from `main` first |
| `setup` | Commands a clean copy needs, each run again only when a file in its `when` changed (`npm ci`) |
| `lend` | Ignored files the clean copy borrows from the checkout, such as its local settings |
| `touch` | Files whose time is renewed before the gate, wherever it runs, where two checkouts share a build folder and the builder would take the newer build for both |

Numbered lists are never joined line by line: a plain join has put another session's rows in twice.

## Reports and options

<!-- generated: options land -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `start` | Keeps the named files' changes, waits in the line for the PC, checks them, commits and pushes them to main. Runs the repository's own gate in its turn, then commits the named files and pushes them to main. | runs other programs |
| `resume` | Goes on with a landing that stopped: takes the named files again as they are now, unless told not to. As start, for a landing that stopped. | runs other programs |
| `look` | What start would do with these files, and what it would refuse. | reads only |
| `list` | The landings kept here: where each stands, and what stopped it. | reads only |
| `drop` | Forgets a landing that will not go on. Deletes one landing's record, never a file of a checkout. | writes |
| `forward` | Brings a checkout up to its main branch, keeping every line of its unfinished files. Fetches, joins unfinished files with main's changes and moves the checkout's branch on. | writes |
| `go` | The part that has the PC; start and resume run it in their turn. Only inside start's or resume's turn. | runs other programs |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `PATH ...` | `start`, `look` | (optional) after --: the files that are this session's, or folders of them |  |
| `--rows NUMBERS` | `start`, `look` | of a numbered list, only these are this session's (3800-3805,3810; repeatable) |  |
| `--own PATH=FILE` | `start`, `look` | land FILE in place of what the checkout has at PATH (repeatable) |  |
| `--whole PATH` | `start`, `look` | all changes in this file go, though another session works on it too (repeatable) |  |
| `--by VALUE` | `start`, `resume` | the session, as other sessions address it. Required. |  |
| `--after X` | `start`, `resume` | what must come first, as claims run takes it (repeatable) |  |
| `--let-pass X` | `start`, `resume` | let this one go first while it can, and wait no longer once it fails, leaves or is not running (repeatable) |  |
| `--limit MINUTES` | `start`, `resume` | end it after so long (exit code 124) |  |
| `--message-file FILE` | `start` | a file with the commit's message. Required. |  |
| `--lands VERSION` | `start` | the version this brings ("phobos-modkit 1.369.0"; repeatable) |  |
| `--more` | `start` | another landing of this session is coming, so one waiting for it waits on |  |
| `--tag VALUE` | `start` | the tag to put on the commit once it is pushed (v1.369.0) |  |
| `--root VALUE` | `start`, `resume`, `look`, `forward` | the checkout, or any folder in it (default: the current folder) | `.` |
| `ID` | `resume` | (optional) which landing, where this checkout has several |  |
| `--as-taken` | `resume` | with the files as start took them, not as they are now |  |
| `--message-file FILE` | `resume` | another message |  |
| `--go-anyway` | `resume` | leave out what its failed check waited for, where the fault was put right another way |  |
| `--lands VERSION` | `resume` | another version, where the first was taken. Repeatable. |  |
| `--tag VALUE` | `resume` | another tag |  |
| `--by VALUE` | `look` | the session, as other sessions address it |  |
| `--json` | `look`, `list`, `drop`, `forward` | print JSON instead of Markdown |  |
| `--no-redact` | `look`, `list`, `drop`, `forward` | show the home folder instead of ~ |  |
| `ID` | `drop` | which landing, as list names it |  |

- Names in capitals are given bare, without a flag, in the order shown.
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
