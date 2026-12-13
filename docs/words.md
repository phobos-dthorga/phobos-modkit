# words: is every text your players read true, worth saying and plain?

**Read this first.**

- **It reads every text a repository shows its players**, puts beside each one the code or data that decides whether it is true, points at
  what is likely to be wrong, and keeps the answers given about it.
- **A program cannot say that a text is true.** It finds and points; you or an agent session reads and answers.
- **An answer is for the words and the proof that were read.** When either changes, the text is asked about again.
- **Nothing in the repository changes.** A text that is wrong is put right by whoever maintains it, in a commit of its own.
- **`check` is for a gate (1.234.0)**: it fails only on the findings that are always wrong (`avoided`, `nobody-asks`, `repeated`), and a
  text that is right anyway is accepted in `config/words.json`, with why. Every other finding stays a reason to look, never a failure.

```
python -m phobos_modkit words summary --root REPO --game rimworld
python -m phobos_modkit words list --root REPO --finding nobody-asks --finding names-nothing
python -m phobos_modkit words show --root REPO --id PhobosDosing_SettingMinimumCareDesc
python -m phobos_modkit words judge --root REPO --id PhobosDosing_SettingMinimumCareDesc --by agent:my-session --true no --note "The game calls it ..."
python -m phobos_modkit words check --root REPO
```

Without `--game`, the repository's own `config/words.json` says which game it is for.

## The three questions

Each is answered `yes`, `no` or `unsure`, and any of them can be left out.

| Question | Asks | A no means |
| --- | --- | --- |
| `true` | Is what it says what the code and data do? | It is wrong, out of date, or promises more than happens |
| `worth` | Does a player need it, in that place? | Cut it, shorten it, or say it somewhere else |
| `plain` | Does somebody who knows none of our words understand it? | Say it in other words |

## What it points at

| Finding | What was seen | What it usually is |
| --- | --- | --- |
| `nobody-asks` | Nothing in the repository asks for the text | A text left over from something removed, or a key misspelt in the code |
| `names-nothing` | It quotes a name (`"Detailed logs"`, `**Detailed logs**`) that no text here has | A button or setting renamed since, or a name of the game's own, which `config/words.json` can list |
| `avoided` | It has words `config/words.json` says to avoid | What the repository's own rules say |
| `figure` | It states a figure that nothing shown beside it has | A figure set elsewhere, which may have moved. Compare it with where it is set |
| `promise` | It says will, never, always, only, every, cannot | Often right, and where a wrong text hurts most |
| `long` | It is over 600 characters | Perhaps two texts, or a page of the guide |
| `twice` | The same 40 letters or more stand under another text | One of them may be put right and the other forgotten |
| `repeated` | A word stands twice in a row, in the same case ("the the"), never across a placeholder | A slip, almost always. A name that really repeats is accepted |
| `bracket-hole` | A placeholder stands alone in brackets, `({TRADER})`, and no text has the same words without it | A value the game leaves empty for some things, which then shows as "()". Give the text a twin without the brackets, for the code to choose when the value is empty, or drop them |

**A finding is a reason to look, never a verdict.** `list` puts first what somebody doubted, then what changed since it was judged, then
the texts in which the most was seen.

## The check, for a gate

`words check` fails (exit 1) when a text has `avoided`, `nobody-asks` or `repeated` and `config/words.json` does not accept it: these are
wrong whatever the text means, so a program can fail on them. It also names an accept that excuses nothing any more, to be taken out.
`--finding` narrows it to some of the three, and `--in` to a folder. It reads no kept answers, so it is the same on every machine.

What it cannot see: a sentence the code puts together from texts that are right one by one ("Year of the {YEAR}" given "Year of
the 5500"), and every finding that needs reading (`figure`, `promise`, `bracket-hole`), which stay in `list`.

## What counts as proof

- **A key with its words** (RimWorld's Keyed files, a translation file): the whole statements in the code or data that ask for the key,
  a dozen at most. A key built from pieces (`"Setting_" + name`) is found by its beginning, and says so.
- **A thing's own field** (a Def's `description`): the whole thing, 60 lines at most. A changed figure in it asks about its description again.

## How a text stands

| State | Means |
| --- | --- |
| `doubted` | Somebody answered no or unsure, and the owner has not settled it |
| `wrong` | The owner said no: it waits to be put right |
| `changed` | It was judged, and then its words or its proof changed |
| `new` | Nobody has judged it |
| `read` | A session read it and found nothing wrong |
| `settled` | The owner answered yes |

The owner's answer outweighs every session's.

## Judging well

- **One text at a time, with its proof read.** There is no way to judge many at once, so that a "yes" always means that it was read.
- **A session that says that a text is true says against what**: `--against src/Thing.cs:120`, the line that shows it. It is refused without.
- **A no or an unsure from a session needs a note** that says what is wrong, or what to say instead.
- Give `--text` the hash `show` printed, and the answer is refused when the words changed in the meantime.
- `--by` is `owner` only when the owner gave the answer. A session answers under its own name, `agent:NAME`.

## What is kept

One JSON line for each answer, appended to `words/<repository>.jsonl` in the Companion's folder (`companionWordsPath`, `PHOBOS_WORDS`), as
[picks, decisions and marks](owner-queues.md) are: `format`, `id`, `by`, the answers, `note`, `against`, the hashes of the text and the
proof, the first 400 letters of the words, and `time`. Each one's last line for a text counts. `--clear` takes it back. An answer given in
a git worktree is kept with the repository's own.

## The repository's notes: `config/words.json`

Optional. It says what only the repository knows.

```json
{
  "game": "rimworld",
  "skip": ["docs/**"],
  "avoid": [{"match": "\\bthe module\\b", "why": "players do not know what a module is"}],
  "names": ["Area revealed"],
  "accept": [{"id": "Mod_Echo", "finding": "repeated", "why": "the ship really is called Echo Echo"}]
}
```

| Field | Holds |
| --- | --- |
| `game` | The game, so that `--game` can be left out |
| `skip` | Files whose texts are not read |
| `avoid` | Patterns (any case) the texts should not have, each with why |
| `names` | Names of the game's own, or of another mod's, that a text may quote |
| `accept` | Texts `check` passes although it sees a finding in them: the text's `id`, the `finding` (one of the three it fails on) and `why` |

## Another game

A game needs one file, `python/phobos_modkit/games/<game>/words.json`, and no code: `ids`, the endings of the files that may ask for a key
(`code`), and where texts are (`texts`): the `files`, how they are read, and a `group` in a player's words.

| `read` | For |
| --- | --- |
| `keys-xml` | `<Key>words</Key>` |
| `keys-json` | One object, `"key": "words"`. `scope`, a pattern with a group named `scope`, tells two mods' same keys apart |
| `fields-xml` | Things whose fields are shown: `fields` is a pattern for the fields' names, `named` the field that holds a thing's name |

There is one for RimWorld and one for Ostranauts. A game that keeps its words another way (Lua tables, its own text format) needs a new way
of reading in `words.py`, with a test.

## Limits

- **Only the language the mods are written in** is read. Translations are not compared with it yet.
- A text that a program puts together is judged as the pieces it is made of.
- RimWorld's rule packs, whose sentences the game puts together at random, are not read.
- A thing's list items are told apart by their place in the list, so an item put in before them asks about the later ones again.

## Reports and options

<!-- generated: options words -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `summary` | How many texts there are, how they stand, and what was seen in them. | reads only |
| `list` | The texts most worth looking at, the doubted and the changed first. | reads only |
| `show` | One text with everything that shows whether it is true. | reads only |
| `judge` | Keeps one answer about a text, or takes it back. Appends one answer to the Companion's words file; nothing in the repository changes. | writes |
| `check` | Fails on a text with a finding that is wrong whenever it is seen (avoided words, nobody asks for it, a word twice in a row), unless config/words.json accepts it; for a gate. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | all | the repository. Required. |  |
| `--game VALUE` | all | whose table says where the texts are (rimworld, ostranauts); without it, the repository's config/words.json says |  |
| `--in FOLDER` | all but `show`, `judge` | only texts in files whose path begins so; may be repeated |  |
| `--state VALUE` | `list` | only texts that stand so; may be repeated. One of `changed`, `doubted`, `new`, `read`, `settled`, `wrong`. |  |
| `--finding VALUE` | `list` | only texts in which this was seen; may be repeated. One of `avoided`, `bracket-hole`, `figure`, `long`, `names-nothing`, `nobody-asks`, `promise`, `repeated`, `twice`. |  |
| `--shown-by PATH` | `list` | only texts that this file or folder holds, or shows to be true or not; may be repeated. Ask with the files you changed |  |
| `--find VALUE` | `list` | only texts whose words or id hold this |  |
| `--top N` | `list` | how many to show (20) | `20` |
| `--id VALUE` | `show`, `judge` | the text, as list names it. Required. |  |
| `--by VALUE` | `judge` | owner, or agent: and the session's name. Required. |  |
| `--true VALUE` | `judge` | is what it says what the code and data do? One of `no`, `unsure`, `yes`. |  |
| `--worth VALUE` | `judge` | does a player need it, there? One of `no`, `unsure`, `yes`. |  |
| `--plain VALUE` | `judge` | is it plain to somebody who knows none of our words? One of `no`, `unsure`, `yes`. |  |
| `--note VALUE` | `judge` | what is wrong, or what to say instead |  |
| `--against VALUE` | `judge` | the file and line that show that it is true (src/Thing.cs:120); a session must give it |  |
| `--text VALUE` | `judge` | the text's hash as show gave it: refused when the words have changed since |  |
| `--clear` | `judge` | take this one's answer back |  |
| `--finding VALUE` | `check` | fail only on this finding; may be repeated (default: avoided, nobody-asks, repeated) |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--game`, `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
