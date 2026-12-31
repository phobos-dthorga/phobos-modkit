# drive-space: what fills a drive

Reads a whole drive and says where its room went: the largest folders and files, opened level by level, what each is in plain words, and what
changed since the last look. For anyone with a full drive, at a command line or on D'thorga Companion's Drive space page.

## Read this first

- **It only reads, and deletes nothing.** Its words say what a thing is and whether it can come back, never that it may go.
- **It shows the names of your own files**, so no report of it is offered to AI programs ([mcp](mcp.md)), and nothing goes online.
- **`look` reads the drive; `open` and `changed` answer from what the last look kept**, at once. `drives` needs no look.
- **Sizes are room on the disk, not length**, and 1 GB is 1,024 MB, as Windows' own windows count.
- **A look takes about 10 seconds for a million files**, on a fast solid-state drive. The owner's three drives took 10 s, 16 s and 106 s (0.96, 1.1
  and 4.4 million files; 31 Dec 2026).

## Examples

```text
python -m phobos_modkit drive-space drives                    how full each drive is
python -m phobos_modkit drive-space look D:                   read D: now
python -m phobos_modkit drive-space look D: --if-older-than 24   only when the kept answer is over a day old
python -m phobos_modkit drive-space open D: --at "Videos\2025"   one folder's level
python -m phobos_modkit drive-space changed D: --days 7       against the newest look at least a week older
```

## Reports and options

<!-- generated: options drive-space -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `drives` | Every drive: its room, what is free, whether it is getting full, and when it was last looked at. | reads only |
| `look` | Read a whole drive now, keep the answer and show its first level. | reads only |
| `open` | One folder's level from the kept answer, largest first. | reads only |
| `changed` | What grew and shrank since the look before. | reads only |

Unless its row says otherwise, each report: Shows the names of your own files and folders, so it is never offered to AI programs.

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `DRIVE` | `look`, `open`, `changed` | the drive, such as D: or /home, or any folder on it |  |
| `--top N` | `look`, `open`, `changed` | rows in each table (default 25) | `25` |
| `--if-older-than HOURS` | `look` | only when the kept answer is older than this; else show that one |  |
| `--at FOLDER` | `open` | the folder, from the drive's top (default: the top itself) |  |
| `--days N` | `changed` | compare with the newest look at least this many days older |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- Names in capitals are given bare, without a flag, in the order shown.
- [Common options](common-options.md) explains `--top`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Inputs

### What is read

Each folder's listing, and nothing inside a file. On Windows one system call gives hundreds of files with the room each takes; on Linux each file
is asked once. Several folders are read at once.

- **A file with several names (hard links) counts once**, at the name that comes first in order.
- **Links and junctions are never followed**, nor a folder where another drive is mounted.
- **Files kept only online** (OneDrive, Synology Drive, Nextcloud) count for what is on this drive. A folder whose listing is online is asked only
  for what is here, so a look never makes a sync program fetch anything.
- **Packed and hollow files** count for the room they take.

### What it recognises: drive-kinds.json

A new thing to recognise is a row in `python/phobos_modkit/drive-kinds.json`. `kinds` holds each kind's `label`, its name for `one` of them, and
what is known of it (`says`). `holds` marks a kind whose contents are told apart in their turn, such as a git repository. Everything under any
other kind counts as part of it, so each byte counts once.

| A folder's row | Fits when |
| --- | --- |
| `name` | it is called this |
| `top` | it is at the top of the drive |
| `under` | the folders above it are these, `*` standing for any one |
| `beside`, `besideEnding` | one of these names, or a name so ending, stands beside it |
| `has`, `hasStart`, `hasEnding` | it holds all of these names, or a name so starting and ending |

The first row that fits wins. Names are written in lower case. `files` tells large files by their `endings`.

## Outputs

- **`drives`**: getting full is under 50 GB or 10% free, whichever is less; nearly full is under 20 GB or 5% (the owner's choice).
- **`look`** and **`open`**: the level, largest first; at the top also the kinds, the largest files, what changed and what could not be read.
- **`changed`**: each change of 100 MB or more, named at the place that explains it.

The JSON's `data` holds `drive` (or `drives`), `takenAt`, `level` (`crumbs`, `items`, `restBytes`, `branchesAt`: where its room
first divides), `kinds`, `largest`, `changed`, `unread`, `gap`,
`gapMatters` and the counts behind the limits.

## Effects

A look is kept in the tool kit's cache (`drive-space/<drive>/`), under 2 MB for most drives, with its time. The newest seven stay, then one a week
for eight weeks. Each belongs to the drive itself, so a changed letter loses nothing. A folder or file under 10 MB is kept only inside its folder's
total. When there is no room to keep one, the answer is shown all the same and says so. `cleanup` never lists these.

## Failures and exit codes

Exit code 1: the drive is not here, was never looked at, or the folder asked for is not among those kept. The message says which. Exit code 2: the
words of the command were wrong. A folder that cannot be read never stops a look: it is listed with the reason.

## Limits

- **What an account may not open stays unknown.** When that is much, the report says so first. On Windows, restore points and Store apps are the
  usual ones.
- A drive on the network is not listed: asking after one that is away can hang.
- A btrfs subvolume counts as a drive of its own, so it is named as one and not read.
- A file system that cannot give a file's room (some memory cards) counts lengths.
- macOS is not looked at yet: it would need its own list of drives and its rows in the table.
