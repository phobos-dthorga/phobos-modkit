# ideas: work that no design list holds

An idea seen in passing is lost when its session ends. This keeps it where the person sees it: on D'thorga Companion's What next page, under "Unlisted
ideas". The design is phobos-companion's `docs/what-next.md`.

## Read this first

- **Nothing starts an idea.** It has no go. The person makes a handoff of it in their own words, keeps it, or waves it away.
- **The newest five stand**, and those the person keeps. An older one leaves by itself.
- **One waved away is not offered again.** The same idea, or one with most of its longer words, is refused. The last 200 are remembered.

## Where one comes from

**A session leaves one as it ends**, where it saw something worth doing that no list holds. One at most, and none is a good answer:

```text
python -m phobos_modkit ideas leave --by "Lamp pictures" < idea.txt
```

The first line is the idea, in a sentence of up to 240 letters. The lines under it say why. Each handoff's last line asks the session for this.

**Or the person asks an AI for one.** `ideas ask` gives what it is told, whole: the names of planned work that is not built, project by project, and the
ideas there were. No code, no conversation, no folder of this PC. `ideas answered` keeps what it says, in the form
`{"idea": "...", "why": "...", "repository": "..."}`. The kit asks no AI itself.

They are kept in `ideas.json` in D'thorga Companion's folder (`PHOBOS_IDEAS` names another file, for tests). Agents run `list` and `leave` only.

## Reports and options

<!-- generated: options ideas -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | The unlisted ideas that stand: the newest 5, and those the person keeps. | reads only |
| `leave` | Leaves one for the person: on standard input, the idea in a sentence on the first line, then why. Nothing starts it. Writes one idea in D'thorga Companion's folder (ideas.json). | writes |
| `ask` | What an AI is given to think of one: the names of planned work, and the ideas there were; nothing is sent. | reads only |
| `answered` | Keeps the idea that an AI's answer on standard input holds. Writes one idea in D'thorga Companion's folder (ideas.json). | only on the owner's own press |
| `keep` | Keeps one past the newest 5. Marks one in D'thorga Companion's folder (ideas.json). | only on the owner's own press |
| `wave` | Waves one away: it is not offered again. Takes one out in D'thorga Companion's folder (ideas.json). | only on the owner's own press |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--by VALUE` | `leave` | the session's name |  |
| `--by VALUE` | `answered` | which AI thought of it |  |
| `ID` | `keep`, `wave` | the idea's ID, from `list` |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- [Common options](common-options.md) explains `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
