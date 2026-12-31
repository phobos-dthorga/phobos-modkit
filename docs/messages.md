# messages: words left for an agent session

Tell a session something without stopping it. The words are kept, and the session hears of them at its next step. D'thorga Companion's Sessions
page leaves yours; a session leaves its own with `send`. The design is phobos-companion's `docs/starting-and-speaking.md`.

## Read this first

- **It needs lines in your settings**: `python -m phobos_modkit sessions setup` prints them. A session whose settings lack them hears nothing, and
  no message can be left for it.
- **A session that has finished its turn cannot be woken.** It hears as you write to it, or as it is opened again.
- **A message approves nothing**, whoever left it. Nobody signs one, and any program of yours could write one, so a permission, a question and a
  plan still wait for you.
- **The hook never says a word of a message.** It says who left one and the command that prints it.
- **"Shown" and "read" are certain**: the first is our own hook's word, the second the reading command's.
- **Claude Code only, for now.** For any program whose hooks the kit does not know, the hook says nothing.

## What happens to a message

| State | It means |
| --- | --- |
| `kept` | Its words are written and pressed to the disk |
| `shown` | The hook gave the session its line |
| `read` | The session printed the words |
| `takenBack` | You, or the session that sent it, took it back before it was read. Its words are gone |

The hook runs after the tools a session used together, as you write to it, at the end of its turn and as it starts. What stops it half-way can only
have the line shown twice. As a session starts it hears again of what it was shown and never read. A helper that a session started hears nothing.

## Settings

| Setting | Values, the first where nothing is chosen |
| --- | --- |
| `messagesAtTurnEnd`: at the end of a session's turn | `mine`: yours keeps it working, once, to read it; another session's waits. `never`. `any` |
| `messagesKept`: how long the words are kept once read or taken back | `week`, `month`, `always`. One nobody read stays |

## The rules

- **A session may send another five an hour**, then it is refused and told to ask you. Two sessions could otherwise answer each other without end.
- **At most 4,000 letters.** Something longer is a file, and the message names it.
- **A session reads only its own**, and only you can have another's words printed.
- **[The night's story](story.md)** tells who left whom a message and whether it was read, never its words.

One file for each message lies in `messages` in D'thorga Companion's own folder, on this PC only: those not shown yet under `waiting`, in a folder
named by their session, the others under `kept`. `PHOBOS_MESSAGES` names another folder, for tests.

## Examples

```text
python -m phobos_modkit messages send --to "Paint the crane" --by "Fix the gate" "The gate is mended: land first"
python -m phobos_modkit messages read            what is kept for the session that asks
python -m phobos_modkit messages list            who left whom one in the last week, and whether it was read
```

## Reports and options

<!-- generated: options messages -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `send` | Leaves another session a message; at most five an hour from one session to another. Keeps one message for another session, in D'thorga Companion's messages folder. | writes |
| `leave` | Leaves a session the person's own message, its words on standard input. Keeps the person's own message for a session. | only on the owner's own press |
| `at-step` | What the hook asks: its input on standard input, and one line on standard output where a message is kept. Notes that a session was told of a message. | writes |
| `read` | Prints what is kept for the session that runs it, and notes it as read. Notes a message as read, and deletes those read longer ago than the setting says. | writes |
| `list` | Who left whom a message in the last week, and whether it was shown and read, without its words. | reads only |
| `words` | One message's words, for the person who asks for them. The words of one message, for the person. | reads only |
| `take-back` | Deletes a message's words while it has not been read, and notes that it was taken back. Deletes one unread message's words. | writes |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--to SESSION` | `send` | the session, by its name or its ID, as sessions show gives them. Required. |  |
| `--by NAME` | `send` | your session's own name, as others know it |  |
| `WORDS` | `send` | (optional) what it should know (default: read from standard input) |  |
| `--json` | all but `at-step` | print JSON instead of Markdown |  |
| `--no-redact` | all but `at-step` | show the home folder instead of ~ |  |
| `--to ID` | `leave` | the session, by its ID. Required. |  |
| `ID` | `read` | (optional) only this message (default: every one not read yet) |  |
| `ID` | `words`, `take-back` | the message, as list gives it |  |

- Names in capitals are given bare, without a flag, in the order shown.
- [Common options](common-options.md) explains `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
