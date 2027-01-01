# sessions: every agent session at work on this PC

Who is doing what, and does one of them wait for you? D'thorga Companion's Sessions page and Home's line are drawn from it.

## Read this first

- **It gathers and changes nothing**: the [claims board](claims.md), [the line](claims-line.md), [landings](landing.md), whether the person is
  [away](away.md), and Claude Code's own small file for each running session.
- **Claude Code's files are not a promise.** Their shape may change with any version, so they give a name and what the session is doing,
  and **nothing is ever decided by them**. When none can be read, names are those typed on the board.
- **Other files beside them hold keys, and are never opened**: only names of the form `<number>.json` are read.
- **One that gives itself no name is told by its folder**: "A session in my-mods".
- **No session is said to have ended.** It runs, does not run, or nobody can tell. A closed one can be resumed days later.

## What a session is doing

| State | It means |
| --- | --- |
| `you` | Its own program says it waits for an answer or a permission |
| `working` | It says so, or it has the thing a line is for |
| `line` | It waits its turn. It may work meanwhile |
| `idle` | It finished its turn |
| `off` | Its process is not running. A place in the line and its claims are kept |
| `unknown` | Typed by hand or by an older kit, or its program gives no process number |

In `show --json`, `deaf` says why no [message](messages.md) can be left for a session.

## Examples

```text
python -m phobos_modkit sessions show            who has the PC, who waits, and what every session is doing
python -m phobos_modkit sessions checkouts       whose each unfinished file is, in every repository listed or worked in
python -m phobos_modkit sessions notices         what is worth saying once
python -m phobos_modkit sessions family          which session came from which
python -m phobos_modkit sessions setup           the lines that let your sessions work together
```

`checkouts` asks git in every repository, four at a time, so it takes some seconds; `show` takes under one.

## Notices

`sessions notices` (1.388.0) is all plain code, and stops nothing. Each notice has a `key` that stays while its cause does, so a page can say it once and
remember "Not now". `facts` has its figures and names, so a page can say it in its own words and language.

| Notice | When |
| --- | --- |
| `waits` | A session has waited 20 minutes for an answer, while you are at the PC |
| `question` | An answer ended with a question to you in the last seven days, and you never wrote there again. **One you settled elsewhere still shows** |
| `stoppedTwice` | Its landing stopped twice running for the same reason, numbers and times aside |
| `long` | A running session's memory was shortened six times or more |
| `drive` | A drive is getting full, by [drive-space](drive-space.md)'s own measure |
| `notStarted` | A handoff has waited a day for a session to take it |

- **A question's one sentence is the only thing said in a conversation that is shown**, read as it is asked for and kept nowhere. AI programs are not offered this report.
- A question in the middle of an answer is missed. So is one more than half a megabyte back in its session's record.

## Which session came from which

`sessions family` draws a tree, with a branch for each design. **A session started from another does not end with it, and neither has a say over the other.**
Two things join them:

- **A [handoff](design-progress.md#the-handoff-queue)**: who wrote it, and who took it. One from before 1.388.0 names no session.
- **Offered words** (1.392.0): a session that began with exactly what another one offered, as Visual Studio Code's button to start one does. Words you
  changed first are not joined.

**A branch** is the design of the handoff, else of the first slice the first words name, else the parent's. A session nothing joins is only counted.
**No words are kept**, only marks that cannot be read back. The first reading of a month takes some seconds; after that only what is new is read.

## Which repositories it looks in

`sessions checkouts`, [`clashes show`](clashes.md) and [`decisions list --at-work`](decisions.md) make one choice (1.376.0): the repositories on the
games list, those the sessions at work stand in, and those where a question was turned back in the last week. **No list is needed**; a list that
is there and does not read is said. For a session in a submodule, the checkout that holds it comes too.

**What a main branch is called** is found the same way for all, and for [`story`](story.md): the remote's own word for it, `main` or `master` there,
or the name in git's `init.defaultBranch`. Of several remotes it is the one this PC's own main follows, then `origin`, then `upstream`. With none
it is this PC's own `main` or `master`. A branch that is merely checked out is never taken for it, nor the only one that was pushed while this
PC has a main.

## Letting sessions work together

`sessions setup` prints what to add to Claude Code's own settings, with this PC's own paths, and says what is there already. **It writes nothing**,
and of the settings file it looks only at the hooks, for whether these are among them and take in all they must, and at `disableAllHooks`, which
turns every one off. Whole paths are printed, never `~`. A fault in a line lets everything through.

| Part | What it does |
| --- | --- |
| Away | A question or a plan is [turned back](away.md) while you are away, and a permission is answered no |
| Answers | As it starts, a session reads your [answers](decisions.md) to the questions of its repository. A repository's own hook does as well |
| Notes | As it starts, a session reads your [screen notes](screen-notes.md) on its project |
| Holds | As it starts, a session reads what it still [holds](claims.md), and where its work would [clash](clashes.md) |
| Messages | At its next step, a session hears that a [message](messages.md) is kept for it (1.382.0) |

**Or one command** (1.384.0): **D'thorga Sessions**, a plugin of Claude Code with the same parts, from
[its own repository](https://github.com/phobos-dthorga/dthorga-sessions). `setup` shows the command where the kit is D'thorga Companion's own, counts the
plugin as set up, and says so when both ways are on, since each part then runs twice. `plugin --out` writes that repository from this kit's table.

A session takes a claim, or waits its turn, only where instructions say so. `setup` prints words for your own `CLAUDE.md`, with whole
commands (1.377.0).

## Reports and options

<!-- generated: options sessions -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `show` | Who has the PC and who waits, the last runs, every session and what it holds, and whether the person is away. | reads only |
| `checkouts` | Whose each changed file is, in every repository on the games list and every one a session works in. | reads only |
| `notices` | What is worth saying once: a session that waits, a question left unanswered, one grown long, a landing stopped twice for one reason, a drive getting full, a handoff never started. | reads only |
| `family` | Which session came from which, by the handoffs and the offered words between them, as a tree with a branch for each design. | reads only |
| `setup` | The lines that let sessions work together on this PC, and which of them are in Claude Code's settings. | reads only |
| `plugin` | Writes the plugin that holds those lines, and the marketplace that offers it, for its own repository. Writes the plugin's own files in the folder named, and nothing else. | writes |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root FOLDER` | `checkouts` | only this checkout (repeatable) |  |
| `--days N` | `family` | how far back (default: 30) | `30` |
| `--out FOLDER` | `plugin` | the checkout of that repository. Required. |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
