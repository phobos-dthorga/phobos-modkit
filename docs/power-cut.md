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
- **A Workshop folder that has gone is found too** (1.268.0): files that are no longer there cannot be opened, so the look also
  counts each game's Workshop mods. See [A Workshop folder that has gone](#a-workshop-folder-that-has-gone-12680).
- **The safe copies are looked through too** (1.336.0): what brings other files back must itself be whole. `safe-copies verify`
  hashes every one.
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

Effect: reads only. Reads only and deletes nothing; exits 1 when a file is damaged, git fsck finds a fault or a Workshop folder is gone.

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
| D'thorga Companion's data | Its folder, with the claims board in it; the browser engine's own folder (`EBWebView`) is left out, as it keeps zero-filled files on purpose and rebuilds itself | The claims board: the next claim taken or released [puts its last good copy back](claims.md#a-damaged-board). The rest: the Companion's records copy, or deleted so it starts afresh |
| The kit's cache | `modkitCachePath` | Deleted: the tool that made it makes it again |
| Agents' notes | `~/.claude/projects/*/memory` and `~/.claude/plans` | The safe copies' notes list |

## A Workshop folder that has gone (1.268.0)

On 15 Dec 2026 a breaker cut at 20:26 led Steam, when it started again at 20:35, to delete all of RimWorld's Workshop folder
(`steamapps\workshop\content\294100`; Steam's `logs\content_log.txt` showed 105,940 files at 19:18, then nothing) and its
record of it (`appworkshop_294100.acf`). The subscriptions survived, as Steam keeps them for the account (`logs\workshop_log.txt`).
This look and `zeroed check` said "nothing damaged": they open files, and those were gone. So both now count, for each game on the
games list that Steam has installed (`workshop_look.py`):

| Found | When |
| --- | --- |
| The folder is gone | No `content/<app id>` folder |
| Far fewer mods | The folder holds at most half of what Steam's record or the last safe copy lists, and at least 5 fewer (both agent defaults) |
| Steam's record is gone | No `appworkshop_<app id>.acf` |

**Only a game that shows it had Workshop mods is reported**: Steam's record lists some, the safe copies on the plain folder (K:)
hold some of the game's Workshop set, or Steam's Workshop log names a subscription for the app. A mod the safe copies marked gone
after the cut still counts, since the next daily run after a cut marks Steam's deletions gone.

How they come back, in the report beside each game:

1. **Steam downloads them again**: start Steam, start the game from Steam once and leave it at its menu until Steam's Downloads page
   is done (seen on 15 Dec 2026).
2. **Or from the safe copies**, when they hold the game's Workshop set: close Steam, then `safe-copies restore-workshop --game G
   --apply` (1.269.0, the owner's answer of 16 Dec 2026; D'thorga Companion's Home has a button for it). It never replaces a file
   that differs from the copy and deletes nothing. With Steam's record gone too, Steam may download again or remove mods it has no
   record of when it starts.

Each game is a row of `game_folders.STEAM_WORKSHOPS` (its game, Steam app ID and the setting naming its Workshop folder), so a next
game needs one row there and a `workshop-mods` set in its safe-copies list. `--root` and `--no-games` leave the Workshop out. The
JSON carries the findings as `data.workshop`, each with `problems`, `recover` and `restore` (the command, or null).

## What counts as damage

| Damage | Worth a look (never counted as damage) |
| --- | --- |
| A file of a kind with content (text, pictures, DLLs, archives) that is empty; any file wholly of zero bytes (below 4 KB only for those kinds and git's own files: a game's own data file may be a few zero bytes by design); a file not read as text that starts with 512 zero bytes; a run of 512 zero bytes in a text file; a file of a kind that is always text (JSON, XML, code, Markdown) holding random bytes (1.333.0); a claims board that does not read as one; a PNG whose first bytes or end are missing | JSON, JSONL or XML that no longer reads (it may be the file's own format: JSON with comments is left out); a file in use that could not be read |

Empty by design, never flagged: build stamps (`*.Up2Date`, `*.lscache.stamp`, `*.stamp`), lock files (`*.lock`), `.gitkeep`,
`__init__.py`, `py.typed`.

## Failures and exit codes

| Code | When |
| --- | --- |
| 0 | Nothing damaged, and git fsck found nothing (or `--cuts`) |
| 1 | A file is damaged, git fsck found a fault, or a Workshop folder has gone: the report lists each |
| 2 | The command line was wrong |

## Limits

- **It finds damage of the kinds above**, not a file whose new contents were only partly written in a way that still reads: a JSON
  file cut at a comma is caught, a text file cut at a line end is not.
- **A file written after the cut is read too**, and judged the same; that is cheap, and catches a tool that wrote zeros on.
- **What a next game needs**: a `places()` on its mod-list adapter naming its own folders. Project Zomboid's adapter has none yet, so
  its places are left out until it does.
