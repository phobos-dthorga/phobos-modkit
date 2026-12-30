# sessions: every agent session at work on this PC

One answer to "who is doing what, and does one of them wait for me?". D'thorga Companion's Sessions page and Home's line are drawn from it.

## Read this first

- **It gathers and changes nothing**: the [claims board](claims.md), [the line](claims-line.md), [landings](landing.md), whether the person is
  [away](away.md), and Claude Code's own small file for each running session.
- **Claude Code's files are not a promise.** Their shape may change with any version, so they give a name and what the session is doing,
  and **nothing is ever decided by them**. When none can be read, names are those typed on the board, and the report says so.
- **Other files beside them hold keys, and are never opened**: only names of the form `<number>.json` are read.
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

## Examples

```text
python -m phobos_modkit sessions show            who has the PC, who waits, and what every session is doing
python -m phobos_modkit sessions checkouts       whose each unfinished file is, in every repository on the games list
```

`checkouts` asks git in every repository, four at a time, so it takes some seconds; `show` takes under one.

## Reports and options

<!-- generated: options sessions -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `show` | Who has the PC and who waits, the last runs, every session and what it holds, and whether the person is away. | reads only |
| `checkouts` | Whose each changed file is, in every repository on the games list. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root FOLDER` | `checkouts` | only this checkout (repeatable) |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
