# next-work: what can be started now, and why the rest waits

"What next?", answered by plain code from what is already written down: the [design lists](design-progress.md), the [claims board](claims.md), the
[sessions at work](sessions.md), the [handoff queue](design-progress.md#the-handoff-queue) and the [questions](decisions.md) that wait. D'thorga Companion's
What next page is drawn from it. The design is phobos-companion's `docs/what-next.md`.

## Read this first

- **Nothing here starts a session**, and no AI is asked.
- **It has no second rule.** Ready, held back and clashing are `design-progress plan`'s; what needs you is [phone-summary](phone-summary.md)'s count.
- **Ready is only what the lists say.** When a slice waits for something no list knows, such as your word in a chat, `mark not-ready` holds it back.
- **A slice that names no files is never called ready.** Name them with `mark files`, or in its list.

## How it sorts

1. **Groups.** Ready slices of one project that change the same files would wait for each other, so they stand together. `joinedBy` names the files.
2. **Turns.** A group takes the first turn (`wave` 1) unless it changes what a group before it changes, or a file a **running** session has claimed.
   `comesAfter` names each, with the file. A claim of a session that does not run, or cannot be told, is under `alsoHeld` and moves nothing.
3. **The order.** What you put first, the newest on top; then the turns, in the lists' order; then handoffs in your own words, oldest first.

A claim on a list, a version or a test row moves nothing: it is let go within the hour.

## Why a slice is held back

| `kind` | It means |
| --- | --- |
| `waits` | Its list names something open: a card, a pick, or words of its own |
| `after` | It comes after a slice that is not built yet |
| `yours` | You said so. `why` is in your words |
| `taken` | A session took its handoff, and still runs |

A handoff taken by a session that no longer runs holds nothing back: the slice is offered again, with who took it under `taken`.

## The last reading

Reading every list takes seconds, and minutes while the PC is busy. So `show` keeps what it read in the kit's cache. **`show --kept` reads no list**: it
sorts the last reading again, with the marks, sessions, claims and handoffs as they are now. `planAt` is when that was, and `null` when there is none.
`changed` says whether a list, a card, a pick or an answer was written since.

## Your own marks

| `mark` | What it keeps | Taken back with |
| --- | --- | --- |
| `not-ready` | Your reason, from standard input | `ready` |
| `first` | That it comes before all others | `in-order` |
| `files` | The files it changes, from standard input: one on each line, or with commas. Another repository's name goes before its path | `no-files` |

They are kept in `next-work.json` in D'thorga Companion's folder (`PHOBOS_NEXT_WORK` names another file, for tests). Nothing else is written. Agents never
run `mark`: it is the person's own word.

## Reports and options

<!-- generated: options next-work -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `show` | What needs the person, which slices can start side by side now, which come one after another, and what is held back and why. | reads only |
| `mark` | The person's own word about one slice, and nothing else is written. not-ready: it is not ready, with the words on standard input; ready: takes that back; first: puts it before all others; in-order: takes that back; files: the files it changes, on standard input, one on each line; no-files: takes that back. Writes the person's own word about one slice in D'thorga Companion's folder (next-work.json). | only on the owner's own press |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root FOLDER` | `show` | a repository (repeatable; default: every one on the games list that has design lists) |  |
| `--kept` | `show` | sort the last reading of the lists again, which takes a second; `changed` says whether they were written since |  |
| `--no-groups` | `show` | every slice by itself |  |
| `KIND` | `mark` | which word. One of `files`, `first`, `in-order`, `no-files`, `not-ready`, `ready`. |  |
| `ID` | `mark` | the slice's ID |  |
| `--repository NAME` | `mark` | the repository whose list holds it. Required. |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
