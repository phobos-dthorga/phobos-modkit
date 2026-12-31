# Claims: who is working on what

The claims board, with its rule in `rules/every-session.md`. D'thorga Companion's Home shows the board.

## Read this first

- **Take a claim before using a shared version number, test row or file; release it once committed.** Several agent sessions
  share one machine and one set of repositories; the board replaces asking each of them in a message.
- **A thing is its words**, compared ignoring case and spacing: say it the way others will ("phobos-modkit 1.44.0", "phobos-rimworld
  row 237", "D'thorga Framework 0.174.0").
- **A file is named with its repository for you** (1.281.0; the owner's card `claims-one-name`): `take` and `release`, run inside
  a repository, turn a path ("config/decisions.json", or an absolute one) into "phobos-rimworld config/decisions.json", the path from
  the repository's top, so two sessions writing it differently hold one claim. Inside a submodule's checkout
  (`external/phobos-modkit/python`) the repository is the one that holds it; in a worktree, its repository. A bare path claimed
  before still clashes with the same path in any repository, and is let go by its own words.
- **A session names itself as other sessions address it** (`phobos-rimworld-11`), so a refused claim tells you whom to ask. **A name
  another running session uses is refused** (1.364.0).
- **Nothing expires by itself.** A claim older than a day is shown as old, and the board says whether its session runs; `--force` takes
  it over or lets it go once that session is not running and will not come back to it, or has agreed.
- **A gate, a build or a test on the owner's PC goes through `claims run`**, which waits its turn and lets go by itself (1.365.0): [the
  line](claims-line.md).
- **"Not running" is never "ended"**: a closed session can be [resumed](#whether-a-session-runs) days later.
- **A board that cannot be read is never an empty one** (1.333.0): see [A damaged board](#a-damaged-board).

## Examples

```text
python -m phobos_modkit claims list
python -m phobos_modkit claims take "phobos-modkit 1.44.0" --by phobos-rimworld-11 --note "claims board"
python -m phobos_modkit claims release "phobos-modkit 1.44.0" --by phobos-rimworld-11
python -m phobos_modkit claims release --all --by phobos-rimworld-11
python -m phobos_modkit claims mine                   what this session still holds, and where its work here would clash (docs/clashes.md)
python -m phobos_modkit claims files --root REPO      whose each uncommitted change in a shared checkout is
python -m phobos_modkit claims run "PC heavy run" --by phobos-rimworld-11 -- python scripts/check-all.py
```

**Each record names its PC** (1.384.0), and another PC's session is never called ended here. **Do not share the folder of records between two PCs.**

## Reports and options

<!-- generated: options claims -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | Every claim, oldest first, with its age. | reads only |
| `take` | Holds a thing for a session. Adds or refreshes one claim on the board, putting a damaged board's last good copy back first. | writes |
| `release` | Lets a thing go. Removes a session's claims from the board, putting a damaged board's last good copy back first. | writes |
| `mine` | What this session still holds, and where its unfinished work here would clash with another's. Writes down on this session's claims that it runs again, in this process. | writes, with `--session-start` |
| `files` | Whose each changed file of a shared checkout is, and which of its worktrees are behind. | reads only |
| `run` | Waits in line for a thing, runs a command in its turn, and lets go however it ends. Runs the command given, in its turn; puts one claim on the board and takes it off again. | runs other programs |
| `needs` | For a check inside a run: states whose work its fault needs, so the run waits for that by itself. One line in the file the run around it reads when it fails; nothing without one. | writes |
| `next` | The person's own press: puts one waiting session next, or takes its mark off again. Marks one waiting session to go next, or takes its mark off again. | only on the owner's own press |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--json` | all but `run` | print JSON instead of Markdown |  |
| `--no-redact` | all but `run` | show the home folder instead of ~ |  |
| `WHAT` | `take` | the thing, in a few words ("phobos-modkit 1.44.0") |  |
| `--by VALUE` | `take`, `run` | the session, as other sessions address it. Required. |  |
| `--note VALUE` | `take`, `run` | what it is for, in a few words |  |
| `--force` | `take` | take over a claim a session left behind |  |
| `WHAT` | `release` | (optional) the thing, as it was taken |  |
| `--by VALUE` | `release` | the session letting go. Required. |  |
| `--all` | `release` | everything the session holds |  |
| `--force` | `release` | let go of a claim another session left behind |  |
| `--by VALUE` | `mine` | the session's name, where its agent program gives no ID of its own |  |
| `--session-start` | `mine` | for a hook at a session's start: says nothing when it holds nothing, and writes down that the session runs again |  |
| `--how` | `mine` | says how sessions work together too, for one whose own instructions do not (the plugin's start asks for it) |  |
| `--root VALUE` | `files` | the checkout, or any folder in it (default: the current folder) | `.` |
| `WHAT` | `run` | the thing only one may use at a time ("PC heavy run") |  |
| `COMMAND ...` | `run` | (optional) after --: the command and its arguments; its exit code is this one's too |  |
| `--after X` | `run` | what must come first: a version once main holds it ("phobos-modkit 1.365.0"), or a session once its run passed (repeatable) |  |
| `--let-pass X` | `run` | let this one go first while it can, and wait no longer once it fails, leaves or is not running (repeatable) |  |
| `--lands VERSION` | `run` | the version this run brings ("D'thorga Framework 0.1018.0"), so a lower number goes first (repeatable) |  |
| `--more` | `run` | another run of this session is coming, so one waiting for it waits on |  |
| `--limit MINUTES` | `run` | end the command after so long (exit code 124); without it nothing does |  |
| `--go-anyway` | `run` | leave out the waits its last run's failed check stated, where the fault was put right another way |  |
| `WHAT` | `needs` | in the words of a claim: a version ("phobos-modkit 1.372.0") or a claimed file |  |
| `--why VALUE` | `needs` | why the check needs it, in a few words |  |
| `WHO` | `next` | the waiting session's name, or its place's ID as `--json` lists it |  |
| `--what VALUE` | `next` | the line it waits in (default: "PC heavy run") | `PC heavy run` |

- Names in capitals are given bare, without a flag, in the order shown.
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Outputs

With `--json` ([common options](common-options.md)), `list`'s `data.claims` holds each claim's `what`, `by`, `taken` (UTC), `note`
when given, `hours`, `old`, `state` (`running`, `notRunning` or `unknown`) and `session`; `data.board` is the file. `data.lines` holds each line's `what`, `holder` and `waiting`, in the order they will go, and `data.runs` the last
runs. `mine` gives `data.claims` and `data.places`. `take` and `release` answer `data.ok`, with `refusal` when refused. A
damaged board adds `data.unreadable` to `list`, and `data.mended` to the `take` or `release` that put it right.

## Effects

### The board

One file, `claims.json` in D'thorga Companion's folder (`claimsPath`, `PHOBOS_CLAIMS`): `{"format": 1, "claims": [...]}`. Every
change holds `claims.json.lock` (made with exclusive create, waited on for up to ten seconds, broken when a crashed run left it more
than a minute old) and writes the board whole, on the disk before it takes the old one's place (`files.atomic_write`). The board as
it was before that change stays beside it as `claims.json.last-good`.

### Whether a session runs

Each claim keeps its `session`: the agent program, the session's own ID, its process number and when it was last seen. Which programs, and
which environment variables say so, are rows of `python/phobos_modkit/agent-programs.json`: a new program is a new row.

**Our hooks answer only a row with `hookSession`** (1.381.0), the field of their input that holds the same ID. **Read first what that program
takes silence for**: in JetBrains Junie it approves.

| The board says | When |
| --- | --- |
| running | Its process is there, and began before the session was last seen, so a number given to another program is told apart |
| not running; it may be resumed | The process has gone, or was later seen with another session (`/clear` does that) |
| cannot tell | The program gives no process number, or an older kit took the claim. It works by name, as before |

Two claims are one session's when their IDs match, else when their names do. Every `take` and `release` writes down that the session was seen.
macOS does not say when a process began, so a reused number is taken for the session there.

**At a session's start**, one hook in the owner's own Claude settings says what it still holds, and nothing when it holds nothing:
`claims mine --session-start`.

### Whose each changed file is

`claims files` answers it for every file git sees as changed (1.366.0), and changes nothing:

| It says | When |
| --- | --- |
| one session's | A claim names the file, or a folder it lies in |
| nobody's | No claim does. Its last editor is named where there is a note |
| two sessions' | Two claims do, or another session than the claim's edited it last |

- **The notes** come from a hook, `claude-hooks/note-edit.js`: a file's path, the session and the time, nothing of the file. They lie in
  `edit-notes` beside the board, on this PC only, and count for seven days.
- **An edit made by a script or a shell command leaves no note.** So "nobody's" is a question to ask, never leave to throw a file away.
- **Its worktrees** are listed when they are behind or ahead of the main branch as last fetched, or hold unfinished files, and so is
  a turn left behind.

### A damaged board

On 24 Dec 2026 a power cut left the board full of random bytes, and `list` said "nothing held". Now, when it is damaged, or gone
while its copy is there:

| Report | With a last good copy | Without one |
| --- | --- | --- |
| `list` | Shows the copy's claims and their time; changes nothing | Says the board cannot be read; exits 3 |
| `take`, `release` | Set the damaged file aside (`claims.json.damaged-<UTC time>`), put the copy back, say so, then do what was asked | Refuse, and leave the file alone |

**The copy is one change behind**: after it is put back, check that what you hold is still listed. A board another program only holds
open is never set aside: try again.

## Failures and exit codes

- A refused `take` or `release`, or a `list` of a damaged board with no copy, exits 3.
- `run` answers its command's own code; 75 when the command never ran, 124 when `--limit` ended it, 130 when stopped by hand.
