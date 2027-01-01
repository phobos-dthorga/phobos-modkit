# Known: what two records say together about one thing

One question for a test row, a version, an error in the log or a mod: **what is known about this?** The answer joins records that
could not say it alone, most important first, and says how sure each join is. D'thorga Companion shows it as one line on the thing and
in full beside the page. The design, with every statement's number (JS1 to JS20), is D'thorga Companion's
[joined-statements.md](https://github.com/phobos-dthorga/phobos-companion/blob/main/docs/joined-statements.md).

## Read this first

- **"By time" says what came first, never what did it.** An error first noted after an install is not shown to be that install's.
- **A statement is never surer than its source.** Where a join cannot be made it says "can't tell" and why, never a blank or "none".
- **A verdict stands.** That a row's code changed since is said, and nothing more: it does not go back to waiting.
- **Two speeds.** A page of lines joins only what is quick. Following a method through git, the settings' history and the recordings are read
  only for the one thing named. So whether a row's code changed since its verdict is not in the page's lines.
- **It holds no facts of its own.** Each part comes from the tool that owns it, and it only reads.

## Commands

```text
python -m phobos_modkit known rows --root REPO                     the line of every test row that has one
python -m phobos_modkit known rows --root REPO --id 980            everything about one row
python -m phobos_modkit known versions --root REPO                 the line of each changelog's newest versions
python -m phobos_modkit known versions --root REPO --changelog PATH --version 1.2.0 [--entry "its opening words"]
python -m phobos_modkit known faults --game GAME --root REPO       the line of every error in the newest log
python -m phobos_modkit known faults --game GAME --root REPO --signature ID
python -m phobos_modkit known mods --game GAME --root REPO         the line of each mod with something to say
python -m phobos_modkit known mods --game GAME --root REPO --mod PACKAGE
```

## The line: the first that is true

| Thing | In this order | No line when |
| --- | --- | --- |
| Test row | not in your game yet; its code changed since your verdict; seen working by the game; ready to test; names no version | it is accepted, closed, or has a verdict its code has not left behind |
| Version | not in your game yet; new errors naming it in its first run; rows wait for your word; every row passed; none waits | nothing names it and it is in the game |
| Error | first noted in this run, and what was installed just before; noted since a day; can't tell when it started | it is a warning: only errors are followed from run to run |
| Mod | its last update changed a method we patch; named by errors in the last run | neither is so, as for most of a list |

## The answer

`--json` gives, without a thing named, `things`: each with its key (`id`, or `changelog` and `version`) and its `line`. With one named,
`thing` and `statements`. `read` is when the records were read, `limits` what the answer cannot see, and `supported` is false for a game
with no reader, with the reason in `limits`. A statement:

| Field | What it holds |
| --- | --- |
| `id`, `kind` | Its number in the design, and a name for a program with words of its own |
| `values`, `words` | What fills that program's words; and this kit's own, for a kind it does not know |
| `sure` | `exact`, `time`, `name` or `unknown` |
| `tone` | `plain`, `look`, `good` or `warn`: what it asks of the reader, always with words that say it too |
| `source`, `read` | Which records, and when they were read. Only for one thing named |
| `to` | Where it leads, each with a `kind`: `version`, `row`, `code`, `commit`, `signature`, `mod` (ours by `folder`, another's by `package`), `recording`, `design`, `publish`, `patched`, `log`; and its `repository` where that is not the answer's own |
| `line` | Whether it is the one line |

[`test-pass report`](test-pass.md) carries the same row lines, and `waiting`: the rows still asking for a word, by product and version.

## What is kept between runs

| Kept | Until |
| --- | --- |
| Every row's short account, from the last `test-pass report` or worked out here | The test list, its evidence map or the products change. Verdicts are read afresh each time; notes the game has written since are not in it, so `read` says when |
| A repository's settings' history | The next commit |
| The newest log, grouped | The log changes |
| What the last updates changed of what we patch | The assembly archive or our patches change. The first time may decompile, which takes most of a minute |

## What a next game needs

Rows and versions need nothing: a changelog and a test list are enough. For errors and mods, a module beside the game's adapter, named in
`KNOWN_GAMES` (`games/__init__.py`), with any of: `last_log`, `arrived`, `recordings`, `mods_by_id`, `key`, `patched`, `touched`, `ties`,
`temporary_patches` and `EXACT_CLUES` (`games/rimworld/known.py` says what each gives). What a missing one would have said is told in
words. For a mod's own version in the log, the game's library writes it at each start, as D'thorga Framework does.

## Reports and options

<!-- generated: options known -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `rows` | A repository's test rows: can I test it now, has its code changed since my verdict. | reads only |
| `versions` | A repository's versions: in my game, tested, what came with it. | reads only |
| `faults` | The newest log's errors: when each was first noted, what changed just before. | reads only |
| `mods` | The mod list: whose last update changed what we patch, whom the last errors name. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | `rows`, `versions` | the repository (default: the current folder) |  |
| `--id VALUE` | `rows` | one row, by its number: everything about it |  |
| `--settings VALUE` | all | a JSON settings file naming paths |  |
| `--top N` | all | rows to list (default 40); the JSON holds them all | `40` |
| `--changelog VALUE` | `versions` | with `--version`: the changelog, as a path in the repository |  |
| `--version VALUE` | `versions` | one version: everything about it |  |
| `--entry VALUE` | `versions` | with `--version`: one entry of it, by its opening words |  |
| `--newest N` | `versions` | only each changelog's newest N versions, 0 for all (default 60) | `60` |
| `--game VALUE` | `faults`, `mods` | the game, as the kit knows it (rimworld). Required. |  |
| `--root VALUE` | `faults` | a repository of ours, for its code and patches (repeatable) |  |
| `--signature VALUE` | `faults` | one error or warning, by its ID in the log report: everything about it |  |
| `--root VALUE` | `mods` | a repository of ours, for what it patches (repeatable) |  |
| `--mod VALUE` | `mods` | one mod, by its package ID: everything about it |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--game`, `--settings`, `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
