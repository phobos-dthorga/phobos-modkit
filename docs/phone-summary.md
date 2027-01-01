# phone-summary: how the PC is, small enough for a phone

What needs you, what the sessions do, who has the PC, how the last night went, and how much memory and room is left. It is one small reading that may
leave the PC, for a phone app and for [D'thorga Companion's](https://github.com/phobos-dthorga/phobos-companion) note by e-mail. The design is its
`docs/companion-squared.md`.

## Read this first

- **No path, no file's content, no command and no word of a conversation is in it.** Anything that looks like a path is taken out of what is left.
- **Names do go**: of sessions, of projects, and the words of a question. `needs` holds none of these, only how many.
- **It has a size at most.** Each list is cut, and says how many more there are.
- **It sends nothing.** It prints; what asks for it decides where it goes.

## What counts as needing you

One count, worked out here and nowhere else ([next-work](next-work.md) shows the same things whole):

| It counts | It does not |
| --- | --- |
| A session that waits for your answer | A session that has finished its turn |
| An open question in a repository's [decisions](decisions.md) | One you answered |
| A [landing](landing.md) that stopped, once its session no longer runs | One whose session runs, and will mend it |

**Every question says it can be answered only at the PC.** No card can say otherwise yet: a mark somebody forgot must never let a "go" through.

## For a program that reads it

`--json` gives `format` (1), `kit` and `at` first, so a reader older or newer can tell. A list is `{"shown": [...], "more": N}`. What a system does not
say, such as free memory on macOS, is `null`.

## Reports and options

<!-- generated: options phone-summary -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `show` | What needs the person, the sessions, the line, the last night and the PC, with no path and no words of a conversation. | reads only |
| `needs` | Only how many things need the person, and whether they are at this PC. | reads only |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
