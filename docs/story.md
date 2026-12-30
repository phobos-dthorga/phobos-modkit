# story: what happened while you were away

One answer to "what did the sessions do last night, and what is left for me?". D'thorga Companion's page The night's story is drawn from it.
The design is phobos-companion's `docs/night-story.md`.

## Read this first

- **It gathers and changes nothing**, and no AI writes it: the same records always give the same story.
- **Each source may be missing**, and the story is told from the rest. With one agent program and git, and nothing else of ours, it works.
- **None of the words of your conversations are read out or kept.** Of an agent program's own records it takes times, the title of a session,
  the paths of files edited, the short names of commits, and which kind of fault stopped an answer.
- **"Landed" means it reached main.** A commit elsewhere says so: pushed but not on main, or on this PC only.

## Where each part comes from

| Part of the story | Its source | Kept for |
| --- | --- | --- |
| Commits | git, in every repository on the games list and every one a session worked in | as long as git does |
| Checks that passed or failed | [the line](claims-line.md), in `claims-runs.jsonl` beside the board | 8 days |
| Landings, and what stopped them | [land](landing.md) | a week |
| Questions and requests turned back, and when you were away | [away](away.md) | a week |
| Which sessions worked and when, and what interrupted one | each agent program's own records (Claude Code's today) | as long as that program keeps them |
| When the PC was started | the system | the last start only |

## The rules

- **Which stretch of time**: the last time you were away for two hours or more, if it ended in the last day or is still going. Coming back for
  less than half an hour does not end a night. Where nobody noted a time away, it is the last 12 hours, and the story says so.
- **When you came back** is the first key anybody looked after. Where nobody looked for over 15 minutes before it, the story says "some time after".
- **Whose a commit is**: its landing says so; else that session's own record shows it; else that session, and no other, wrote the commit's
  subject in a command or a file, and did so in the 24 hours before it was made; else it was made as that session's run in the same repository ended and
  passed. Otherwise nobody is named. Of one subject in several repositories, only a session that worked in this one is named.
- **An interrupted session went on** once it answered again, after you came back too. Only being opened again is not going on.
- **A session waits for your answer** when its own program says so now, though it asked before you left and did nothing since. Where no program
  says it, the story says that it could not be told.
- **Files edited** are those a session edited itself, its scratch files among them. What helpers it started edited is not counted.
- **A failed check was put right** when a later check of the same session in the same repository passed.
- **Commits another person made** are counted for each repository, not told.
- **A stretch of work** goes on through a quiet of up to 15 minutes, since a check can take so long.

## Examples

```text
python -m phobos_modkit story show                 the last time you were away
python -m phobos_modkit story show --hours 24      the last day, away or not
python -m phobos_modkit story nights               the times away that can still be told
```

It reads the session records of the time asked for: some seconds for a night, longer for a week.

## Another agent program

A reader in `session_records.py`, under the program's ID in `agent-programs.json`. It answers for one session between two moments: its name, its
folder, its stretches of work, files edited, commits seen, and what stopped an answer.

## Reports and options

<!-- generated: options story -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `show` | What every agent session did, landed, failed at and had turned back, in order, and what is left for the person. | reads only |
| `nights` | The times away kept from the last week, each of which show can tell. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--hours N` | `show` | the last N hours, whether they were away or not |  |
| `--night FROM` | `show` | one time away, by its beginning as nights gives it |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--json` and `--no-redact`, which many commands share.
- Only one of `--hours`, `--night` at a time (`show`).
<!-- end generated -->
