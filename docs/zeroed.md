# Zeroed: files a crash left filled with zeros

Finds files a crash or power cut left at their full size with every byte zero, and puts back the ones git tracks. The owner's
choice: a check to run after a crash, by hand or from D'thorga Companion.

## Read this first

- **Since 1.193.0 its check is [power-cut](power-cut.md)'s look** (the owner, 6 Dec 2026: "Yes, have Companion auto-run it after
  a cut"): empty files and PNGs cut short too, not only files wholly of zeros, in power-cut's places, each saying what is wrong and,
  for a file claimed on the claims board, who was writing it. What counts as damage, and where it looks, are in power-cut's guide.
- **Nothing says a file was zeroed until a program trips over it.** A file being written when a PC crashes or loses power can be
  left at its full size with every byte zero: on 23 Nov 2026 two of the kit's version files and a test assembly the kit builds
  were found that way, all written seconds before a crash, and only because the kit's gate failed on them.
- **`check` only reads.** `restore` writes only with `--apply`, and only files git tracks whose last commit holds a whole copy,
  while they are still damaged.
- **Only files written near a power cut Windows recorded in the last three days are opened** (1.212.0, the owner's choice by card
  of 7 Dec 2026): for each cut, from 30 minutes before Windows last noted it was running to when it came back. `--days N` reaches
  further back, `--whole-days` opens every file written in those days, `--all` every file, which is slow. With no cut recorded in
  those days (or no event log to read), every file written in them is opened, as before. Every file git sees as changed is opened
  whatever its time. A crash damages only what it interrupts. Their dates come with the folder listing, so the rest cost almost
  nothing; every folder is still listed (see [Near the cut](#near-the-cut-12120)).
- **`check` also finds a game's Workshop folder that has gone** (1.268.0), as power-cut does: see power-cut's
  [A Workshop folder that has gone](power-cut.md#a-workshop-folder-that-has-gone-12680). Its JSON carries them as `data.workshop`,
  which D'thorga Companion's Home shows. Left out with `--root`, and by `restore` and `status`.
- **Right after a restart it takes about two minutes**, while Windows lists folders it has not cached; a few seconds after that.
- **Some files are all zeros by design** (a placeholder, an empty image). Each found file says where it is, so one can be told
  apart; nothing is changed unless `restore --apply` is asked for, and then only tracked files.
- **Nothing is deleted.** A damaged build is remade by a full rebuild; damage in git's own store is `git fsck`'s to describe.
- **`status` says when to look, at once** (1.138.0; the owner's choice of 27 Nov 2026, "Home notices by itself"). It asks
  Windows' System log for the last unexpected shutdown (Kernel-Power 41, EventLog 6008: about 0.1 s) and reads when a check of
  the usual folders last ran (kept in the kit's cache as `zeroed/last-check.json`; a check with `--root` is not counted). A check
  is `due` when a shutdown is newer than the last check, and `days` reaches back to it (three at least, thirty at most). D'thorga
  Companion's Home asks `status` and runs the check by itself only then, once after each crash or power cut.
- **WebView2's own cache is left out** (1.138.0): the Companion's `EBWebView` folder keeps `BrowserMetrics-spare.pma` filled
  with zeros on purpose, which the first look on 27 Nov 2026 reported as a crash's damage.

## Examples

```text
python -m phobos_modkit zeroed check                       every zero-filled file, newest first, what kind it is and what puts it right
python -m phobos_modkit zeroed check --days 14             the same, for files written in the last 14 days
python -m phobos_modkit zeroed check --root PATH           look only in one folder
python -m phobos_modkit zeroed check --games FILE          the repositories another games list names
python -m phobos_modkit zeroed restore                     which zero-filled files git tracks it would write back
python -m phobos_modkit zeroed restore --apply             write the last commit's copy over each of them
python -m phobos_modkit zeroed status                      when the PC last shut down unexpectedly, and whether a check is due
```

## Reports and options

<!-- generated: options zeroed -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `check` | Every damaged file, what it is and what puts it right. | reads only |
| `restore` | Put damaged files git keeps back as the last commit has them; only with `--apply`. | writes, with `--apply` |
| `status` | When Windows last shut down unexpectedly, and whether a check has looked since. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root PATH` | `check`, `restore` | look only here (again for several). Repeatable. |  |
| `--days N` | `check`, `restore` | open files written in the last N days (default 3) | `3` |
| `--all` | `check`, `restore` | open every file, however old (slow on large folders) |  |
| `--whole-days` | `check`, `restore` | open every file written in those days, not only those written near a power cut |  |
| `--games FILE` | `check`, `restore` | the games list naming the repositories (else the Companion's) |  |
| `--apply` | `restore` | write them back; without it, only say which |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
- Only one of `--days`, `--all` at a time (`check`, `restore`).
<!-- end generated -->

## Near the cut (1.212.0)

**A cut can only damage a file that was being written when the power went**, so `check` and `restore` open only files whose
time falls in a window around each cut Windows recorded (event 6008, as `power-cut --cuts` lists them) since `--days` ago (the
owner's choice by card, 7 Dec 2026). The window runs **from 30 minutes before Windows last noted it was running to when it came
back** (power-cut's own `--before` default, an agent default):

- the cut came after Windows' last note and before it came back, and nothing is written while the PC is off, so the end is safe;
- a file the cut zeroed keeps a time at or before the cut. NTFS usually writes a file's contents within seconds, but the time a
  folder listing shows can lag a file's last write while a program holds it open, and Windows notes it is running only now and
  then, so the margin before is wide. It costs little: opening files is what is slow, and few are written in any half hour.

`data.windows` lists them (UTC). With no cut recorded in those days, or no event log to read (any system but Windows), every file
written in them is opened, as before; `--whole-days` asks for that, `--all` for every file. Files git sees as changed, and files
on the claims board, are opened whatever their time.

**Every folder is still listed.** A folder's own time changes only when an entry in it is added, removed or renamed, never when a
file in it, or anything below it, is written over, so it cannot say that nothing below it is new, and no folder is skipped by it.
Listing is not the slow part: on the owner's PC the 518,000 files of the usual places list in about 8 s; opening the 148,000
written in four days was what took minutes.

Measured on the owner's PC, `check --days 4` (both the 3 Dec and 6 Dec cuts): **778 s before, 18 s after**. The old look found
565 files, every one an empty file a program wrote hours or days away from either cut (decompiled stubs and texture-cache entries in
the kit's cache, one in the build folder, one in a worktree), none near a cut; the new look found none near a cut either, so the findings for the two
cuts are the same.

## Inputs

Without `--root` it looks through every repository on D'thorga Companion's games list (`.git` folders included), the kit's build
folder and the Companion's own data folder.

## Outputs

### What each kind means

| Kind | Where | What puts it right |
| --- | --- | --- |
| tracked | A file git tracks, with a real copy in the last commit | `zeroed restore --apply` (any change since that commit was already lost) |
| committed | A file whose last commit holds the zeros too | An older commit, or a safe copy |
| untracked | In a repository, not in git | A safe copy, or making it again |
| git's own store | Inside `.git` | `git fsck` in that repository |
| built | The kit's build folder | A full rebuild (`--no-incremental` for .NET; a .NET build that thinks it is up to date keeps a damaged file) |
| Companion data | D'thorga Companion's own folder | The Companion's backups, or the safe copies |
