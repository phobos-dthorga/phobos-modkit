# Decisions: the questions waiting for the owner

One of the three [owner queues](owner-queues.md), which says how they work. D'thorga Companion's Decisions page reads and
answers them.

## Read this first

- **Add a decision whenever you make a choice the owner should be able to revise, or need their word to go on**: a question, two
  or more options, your lean and why, in the repository's `config/decisions.json`, committed with the work it is about.
- **Act on an answer, then remove the decision from the config in the same commit** ([owner queues](owner-queues.md)).
- **Never reuse a card's id, and give each card its `asked` day** (1.348.0): an answer counts only for the card it was given to
  ([below](#an-answer-counts-only-for-its-own-card)).
- **Every decision may be answered "other", with words.** Read the words: they are the owner's own choice.
- **A session learns of answers at its start** (1.254.0): a repository that keeps decisions runs `decisions brief` as a SessionStart hook, from its
  `.claude/settings.json`, or from an ignored `.claude/settings.local.json` where `.claude/` is tracked. **It gets the hook in the commit that
  adds its first `config/decisions.json`** (owner, 15 Dec 2026). It prints each question with its answer (1.377.0), or nothing. **Any session may
  act on it**: answers belong to the record that asked. `sessions setup` prints a hook for every repository.
- **An answer given in conversation** is recorded the same way: `decisions answer --root . --id ID --option OPTION --words "..."`.

## Examples

```text
python -m phobos_modkit decisions list --root ../phobos-companion --root ../phobos-rimworld
python -m phobos_modkit decisions list --at-work
python -m phobos_modkit decisions answer --root ../phobos-companion --id page-keys --option renumber
python -m phobos_modkit decisions brief --root ../phobos-rimworld
```

`--at-work` needs no games list. A session's own worktree adds the questions that main never had. `told` says whether a repository's sessions hear of answers.

A repository's start-up hook, in its `.claude/settings.json` (a consumer pinning kit 1.381.0 or later at `external/phobos-modkit`):

```json
{"hooks": {"SessionStart": [{"hooks": [{"type": "command",
  "command": "python \"$CLAUDE_PROJECT_DIR/external/phobos-modkit/python\" decisions brief --session-start"}]}]}}
```

## Reports and options

<!-- generated: options decisions -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `list` | Every decision, open ones first, with any answer. | reads only |
| `answer` | Records the owner's answer. Appends the owner's answer to the Companion's decisions file. | writes |
| `raise` | A question the owner raised in the Companion, kept in its folder. Appends a question the owner raised to the Companion's decisions folder. | writes |
| `brief` | A few lines for a session's start: answers to act on, by the record that asked; nothing when none. | reads only |
| `settle` | A raised question is written into the repository's config/decisions.json. Marks a raised question as written into the repository, in the Companion's folder. | writes |
| `check` | The gate's step: exit 1, with the reason, when the reader would refuse config/decisions.json, or a card's id was answered before. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | `list`, `brief` | a repository (repeatable; default: the current folder) |  |
| `--at-work` | `list` | also every repository a session works in, or was turned back in in the last week, and no default folder |  |
| `--root VALUE` | `answer` | the repository the decision belongs to. Required. |  |
| `--id VALUE` | `answer` | the decision. Required. |  |
| `--option VALUE` | `answer` | the chosen option's id, or 'other' with `--words`. Required. |  |
| `--words VALUE` | `answer` | anything the owner added |  |
| `--root VALUE` | `raise`, `settle` | the repository the question is about. Required. |  |
| `--id VALUE` | `raise` | the question's id: lower-case letters, digits and hyphens. Required. |  |
| `--question VALUE` | `raise` | the question, in a line. Required. |  |
| `--context VALUE` | `raise` | what it is about: the finding, where it is |  |
| `--from VALUE` | `raise` | where it was raised, such as the Companion's Code health page |  |
| `--session-start` | `brief` | for a start-up hook: silent in an agent program this kit does not know |  |
| `--id VALUE` | `settle` | the raised question. Required. |  |
| `--root VALUE` | `check` | the repository. Required. |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

### The config: `config/decisions.json`

```json
{"schemaVersion": 1, "decisions": [
  {"id": "page-keys", "question": "Renumber the page keys to follow the grouped bar?",
   "context": "The bar is now grouped into Play, Code and Tools; the keys still follow the old order.",
   "options": [{"id": "renumber", "label": "Renumber them", "detail": "1 to 9 in the bar's order"},
               {"id": "keep", "label": "Keep them", "detail": "No key changes"}],
   "lean": "renumber", "why": "The number keys would match what you see",
   "from": "docs/design-record.md", "asked": "2026-11-19"}]}
```

Ids are lower-case letters, digits and hyphens, unique in the file; `other` is kept for "something else".

### The answers

One JSON line each (`format`, `id`, `option`, `words`, `time` in UTC), appended to `decisions/<repository>.jsonl` in the
Companion's folder (`companionDecisionsPath`, `PHOBOS_DECISIONS`). The last line for a decision decides. A worktree reads its
repository's. Two repositories whose folders share a name share one file.

### An answer counts only for its own card

An answer is **set aside**, and the card stays open, when:

- its option is not one of the card's (`other`, the owner's own words, always is); or
- it was given before the card's `asked` day. That day counts from its first moment anywhere on Earth: an answer's time is in UTC,
  where Australia's morning is still the evening before. A question raised in the Companion counts from when it was raised.

`list` says so, and `check` refuses the card: **choose a new id**. `check` and `answer` also refuse an `asked` day that has
not begun. Two uses of one id on one day with the same options cannot be told apart.

## Outputs

`--json` gives the envelope: `data.waiting` counts the open ones; `data.repositories` holds, for each, `repository`, `root` and
`decisions`, each with `id`, `question`, `context`, `options` (`id`, `label`, `detail`), `lean`, `why`, `from`, `asked`, `answer`
(`option`, `words`, `time`, or null) and `setAside` (the same with `why`, or null). `answer` answers `data.ok`, with `refusal` when refused.

## Failures and exit codes

- A malformed config is refused with its reason, never half-read. **In `list` and `brief` the refusal is that repository's
  alone** (1.281.0): its entry has no decisions and a `refusal` saying why, and every other repository is listed as ever.
- `check` exits 1 with the reader's reason when it would refuse the file, and 0 when it reads it or there is none. Every
  repository's gate runs it as its step "decisions file", on what is staged too (`docs/gate.md`).
- **A card may name the design slices it blocks** (1.284.0): `"slices": ["wi-s2"]`, carried through `list` (JSON, and
  `[blocks slice ...]` in Markdown). `check` refuses one no list in `config/designs` holds; a slice counts as answered once no card
  names it (`docs/design-progress.md`). Cards without the field still read.
- `answer` exits 3 when it is refused, with `data.refusal` saying why.
