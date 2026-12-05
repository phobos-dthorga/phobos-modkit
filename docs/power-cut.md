# Power cut: which files a cut damaged, and how each comes back

When the PC loses power, Windows keeps each file's size safe but not its contents: a file being written in the last seconds comes
back the right size and full of zero bytes, or empty. This command finds those files, for an agent and the owner after a cut, and
says for each who writes it and how it comes back. Built on 6 Dec 2026, after the seventh cut, from two sessions' scanners that
morning (phobos-rimworld-19's and phobos-rimworld-c8's); the owner chose it by card: "Yes, you build it".

## Read this first

- **Run it right after a cut, before building anything.** A zeroed build output (a DLL in `obj`) is copied on by an incremental
  build, so it must be **deleted, not restored**, and then built again; the report says so beside each one.
- **It reads only and deletes nothing.** Each damaged file comes with how it comes back: a build makes it again, git has the last
  committed copy (`git restore -- PATH`), a safe copy has it (`safe-copies`), the Companion's records copy has it (`records`), or
  nothing has it and the session that was writing it writes it again.
- **The time Windows logs is not the moment of the cut.** Event 6008 holds the last time the system noted it was running; the cut
  came a little after (on 6 Dec 2026 a file was written 18 seconds later). The scan starts 30 minutes before that time
  (`--before`) and reads everything changed since, up to now.
- **Every file git sees as changed is read too, whatever its age**, so work not yet committed is checked even when it was written
  long before the cut.
- **A file claimed on the claims board is one a session was writing**: a claim whose last word is a path (`phobos-rimworld
  docs/development/x.md`) or a file name at a repository's top (`phobos-rimworld AGENTS.md`). It is read whatever its age, and when
  damaged the report names the session that claimed it, **which writes it again**: ask that session first. A bare file name matches
  only at the top, so a claimed `README.md` never names every README below it.
- **D'thorga Companion runs this look by itself once after each cut**, through `zeroed check` (1.193.0): the same judge and
  places, over the days back to the shutdown, without `git fsck` and without the worth-a-look parsing. A whole look by this
  command counts as that check, so the Companion does not look again after one.
- **`git fsck` reads every object of every repository and takes minutes**; `--no-fsck` leaves it out.
- **Windows only, for finding the cut.** Elsewhere, or when the log has no cut, give `--since`; without it the last six hours are read.

## Examples

```text
python -m phobos_modkit power-cut --cuts                       # the cuts Windows recorded, newest first
python -m phobos_modkit power-cut                              # every place, since a little before the last cut, with git fsck
python -m phobos_modkit power-cut --no-fsck                    # the same in about a minute
python -m phobos_modkit power-cut --root ../phobos-rimworld    # one repository, its worktrees and submodules
python -m phobos_modkit power-cut --since "2026-12-06 06:00"   # from a time of your own (local time)
```

## Reports and options

<!-- generated: options power-cut -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

Effect: reads only. Reads only and deletes nothing; exits 1 when a file is damaged or git fsck finds a fault.

| Option | What it does | Default |
| --- | --- | --- |
| `--root VALUE` | a repository to scan, with its worktrees and submodules (repeatable; default: every one on the games list) |  |
| `--since VALUE` | scan files changed since this local time, YYYY-MM-DD HH:MM, instead of a little before the last cut |  |
| `--before N` | minutes before the last cut's time to start from (default 30) | `30` |
| `--cuts` | only list the cuts Windows recorded |  |
| `--no-fsck` | leave out git fsck, which reads every object and takes minutes |  |
| `--no-games` | leave out the games' own places |  |

- It also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Where it looks

| Place | Which | How it comes back, when damaged |
| --- | --- | --- |
| Repositories | Every one on the owner's games list (`games.json`), or each `--root`; with its worktrees (found by their `.git` file) and submodules; ignored build outputs included | A build output: delete it and build again. A tracked file: git's last committed copy. A new file: written again |
| A game's own places | Through the game's adapter, `places()`: for RimWorld the installed mods, the Workshop's copies, saves and settings (`--no-games` leaves them out) | Saves and settings from the safe copies; a mod by installing it again |
| D'thorga Companion's data | Its folder, with the claims board in it; the browser engine's own folder (`EBWebView`) is left out, as it keeps zero-filled files on purpose and rebuilds itself | The Companion's records copy, or deleted so it starts afresh |
| The kit's cache | `modkitCachePath` | Deleted: the tool that made it makes it again |
| Agents' notes | `~/.claude/projects/*/memory` and `~/.claude/plans` | The safe copies' notes list |

## What counts as damage

| Damage | Worth a look (never counted as damage) |
| --- | --- |
| A file of a kind with content (text, pictures, DLLs, archives) that is empty; any file wholly of zero bytes (below 4 KB only for those kinds and git's own files: a game's own data file may be a few zero bytes by design); a file not read as text that starts with 512 zero bytes; a run of 512 zero bytes in a text file; a PNG whose first bytes or end are missing | JSON, JSONL or XML that no longer reads (it may be the file's own format: JSON with comments is left out); a file in use that could not be read |

Empty by design, never flagged: build stamps (`*.Up2Date`, `*.lscache.stamp`, `*.stamp`), lock files (`*.lock`), `.gitkeep`,
`__init__.py`, `py.typed`.

## Failures and exit codes

| Code | When |
| --- | --- |
| 0 | Nothing damaged, and git fsck found nothing (or `--cuts`) |
| 1 | A file is damaged, or git fsck found a fault: the report lists each |
| 2 | The command line was wrong |

## Limits

- **It finds damage of the kinds above**, not a file whose new contents were only partly written in a way that still reads: a JSON
  file cut at a comma is caught, a text file cut at a line end is not.
- **A file written after the cut is read too**, and judged the same; that is cheap, and catches a tool that wrote zeros on.
- **What a next game needs**: a `places()` on its mod-list adapter naming its own folders. Project Zomboid's adapter has none yet, so
  its places are left out until it does.
