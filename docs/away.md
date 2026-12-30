# away: while nobody is at the PC

An agent's session that asks a question at night waits until the morning, and so does everything after it. While you are away, `away` turns
such a question back with words the session can act on, and answers a request for permission with no. **It never answers yes.**

## Read this first

- **You are away** after 30 minutes with no key or mouse (a setting: never, 15, 30 or 60), or at once when you press **I'm off to sleep** in
  D'thorga Companion.
- **The first ends at your next key.** The press lasts through a bumped mouse: it ends when you press **I'm here**, or at the first key more
  than four hours after the one before.
- **A question goes to the Decisions page**: the session writes it in its repository's `config/decisions.json`, with every option and its
  lean, and goes on with what does not depend on it.
- **A card that was open already when you left stays open.** No program can take it back.
- **A game controller is no key, and neither is answering from a phone.** If you do either for long, choose 60 minutes or never.
- **It works only once the hook is set up**, below.

## What is read, and what is kept

- Only **how long ago** a key or the mouse last moved, from the system's own count. Never which key.
- Of what was turned back: when, whose session, in which folder, and whether it was a question, a plan or a permission. **None of its
  words.** Kept a week, in `away.json` beside the claims board, on this PC only.

| System | How it can tell |
| --- | --- |
| Windows, macOS | The system says so |
| Linux | GNOME says so; elsewhere on X11, `xprintidle` where it is installed. Otherwise only the press works |

## Setting it up

**`python -m phobos_modkit sessions setup` prints the lines with this PC's own paths**, and says which are in your settings already (1.376.0).
They go in `~/.claude/settings.json`, need no Node.js, and work from D'thorga Companion's installed copy too, whose Sessions page shows them with
a Copy button. Where the file holds hooks already, join these to them, event by event.

The same through Node.js, as the owner's PC has it, with the path to a phobos-modkit checkout as `<kit>`:

```json
{"hooks": {
  "PreToolUse": [
    {"matcher": "AskUserQuestion|ExitPlanMode", "hooks": [
      {"type": "command", "command": "node", "args": ["<kit>/claude-hooks/while-away.js"], "timeout": 15}]}
  ],
  "PermissionRequest": [
    {"hooks": [
      {"type": "command", "command": "node", "args": ["<kit>/claude-hooks/while-away.js"], "timeout": 15}]}
  ]
}}
```

The second was tried in VS Code on 30 Dec 2026 (Claude Code 2.1.358): its answer reached the session at once, beside the extension's own
dialog. A fault in the hook lets the question reach you, as it always did. **Lines outside the `hooks` object do nothing**, and `away show` then
says that nothing is turned back.

**Only Claude Code is answered** (1.381.0). Another agent program may read the same file; it is told nothing, and what was asked there goes its
usual way. What silence means is each program's own: in JetBrains Junie it approves.

## Examples

```text
python -m phobos_modkit away show          whether you count as away, and what was turned back
```

## Reports and options

<!-- generated: options away -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `show` | Whether the person is at this PC, and which questions and permissions were turned back while they were not. | reads only |
| `sleep` | They are off to sleep: away from now on, until they say otherwise or the first key of the morning. Questions and permission requests of agents' sessions are turned back from now on. | only on the owner's own press |
| `here` | They are here. Questions and permission requests reach the person again. | only on the owner's own press |
| `judge` | What claude-hooks/while-away.js asks: the hook's input on standard input, its answer on standard output. Notes that a question or permission was turned back: when, whose and in which folder. | writes |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--json` | `show`, `sleep`, `here` | print JSON instead of Markdown |  |
| `--no-redact` | `show`, `sleep`, `here` | show the home folder instead of ~ |  |

[Common options](common-options.md) explains `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
