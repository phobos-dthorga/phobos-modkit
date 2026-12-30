# clashes: two sessions' work that would clash, said before it lands

One answer to "would what I am doing get in another session's way?". D'thorga Companion's Sessions page shows it, and sessions hear it from
the commands they run anyway. The design is phobos-companion's `docs/coordinator.md`.

## Read this first

- **It rehearses**: each piece of unfinished work is joined with every other one, in memory, by the rules [`land`](landing.md) joins files by.
  What `land` would stop at later is named now, with the file, the place and both sessions.
- **It only reads**, but for a small note of what a session was told after an edit. It fetches nothing and stops nobody. No AI decides anything: the same work always gives the same answer.
- **With no remote, this PC's own main branch is used** (1.376.0). One with no main branch is only counted;
  `git config init.defaultBranch NAME` says which one is main.
- **It needs only git.** With no claims, no notes and no `config/landing.json`, sessions are told apart by their worktrees' folders.
- **It cannot see** what a session means to do and has not written yet, or two changes that join as text and are wrong together. The gate
  finds the second.

## What it finds

| Kind | It means | What next |
| --- | --- | --- |
| `clash` | Two pieces cannot be joined, or gave different things one number (a version, a test row) | One of the two changes theirs, by the rule below |
| `main` | main changed the same place since the piece was begun. One row for each session's files of a piece | Keep a copy, make the file read as main has it, `land forward` (else `git merge --ff-only`), put the change back holding both; of a landing, then `land resume`. A worktree with commits of its own commits what is unfinished, and merges main |
| `shared` | Two sessions changed one file of one checkout, or one changed it and another holds a claim on it. Nothing but they can tell their lines apart | `land start --rows` or `--own`, or both agree |

A **piece** is what a checkout or a worktree holds that main does not, its own commits too, or a landing that is kept and not done. A landing
and the checkout it came from are one piece of work, told once; a landing that took only some rows of a file speaks for nobody else's. What two
worktrees both hold already is no difference between them, and what one took in of main is not its session's work.

## Who changes theirs

The first of these that settles it:

1. **A landing that has its files already stands**; the other changes. Of two landings, the later one changes.
2. **One whose session is known not to run is not asked** while the other's runs.
3. **Whoever changed the file last** changes it again. Nobody can say it of a file that was taken away. A session that only holds a claim on
   the file is named as that, since nothing shows that it wrote there.
4. Otherwise nobody is named: they agree, by a message.

**Where nobody noted or claimed a file, the one running session that stands in that folder is named** as "works in that folder" (1.376.0). It is a
guess: no rule above goes by it, and that session is told nothing for it. With two sessions there, nobody is named.

## When a session hears of it

- **`land start`, `land resume` and `land look`** say where that landing would clash, with main too, before anybody has waited in the line. They
  go on all the same.
- **`claims mine`**, which a hook runs as a session starts, adds a part for it, and stays silent when there is nothing. It looks in the folder
  the session works in (`CLAUDE_PROJECT_DIR`), wherever the hook itself runs.
- **Right after an edit**, where another session noted the same file in the last two days: `claude-hooks/note-edit.js` asks `clashes at-edit`, and
  the session reads what it is one side of there. **The edit stands.** Each file is said once for each other session, and the kit is asked at
  most every three minutes, some seconds each time. An edit made by a script is not seen, nor another agent program's.
- **Only of its own**: a session hears what it is one side of, five places at most.

## Examples

```text
python -m phobos_modkit clashes show                     the games list's repositories, and those sessions stand in
python -m phobos_modkit clashes show --root . --mine     what this session is one side of, here
python -m phobos_modkit clashes show --by "fuel work"    what another session is one side of
```

It asks git in every worktree: about 3 s for a repository with 20 of them. Work nobody touched for seven days is left out, and counted.

## Reports and options

<!-- generated: options clashes -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `show` | Every place where two sessions' unfinished work would clash, whose it is, and who changes theirs. | reads only |
| `at-edit` | What claude-hooks/note-edit.js asks after an edit: the hook's input on standard input, its answer on standard output. Notes which clashes a session was told of, so each is said once. | writes |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root FOLDER` | `show` | only this repository, by any folder in it (repeatable; default: those on the games list and those sessions work in) |  |
| `--mine` | `show` | only what the session running this is one side of |  |
| `--by SESSION` | `show` | only what this session is one side of, by its name |  |
| `--json` | `show` | print JSON instead of Markdown |  |
| `--no-redact` | `show` | show the home folder instead of ~ |  |

[Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
